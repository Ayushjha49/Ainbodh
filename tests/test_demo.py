# Tests for the web demo logic: no Gradio, no models, no API key.

import config
import demo

SECTIONS = {
    "19": {"section_title": "Part-time employment", "text": "19. Part-time employment: (1) ..."},
    "35": {"section_title": "Payment of remuneration", "text": "35. Payment of remuneration: ..."},
}
HITS = [{"section_no": "19"}, {"section_no": "35"}]
REFUSAL = ("The provided sections of the Labour Act do not answer this question.\n\n"
           "The nearest section is about part-time work [Section 19].\n\n"
           "This is information, not legal advice.")


class FakeSystem:
    def __init__(self, answer_text=None, error=None):
        self.section_by_number = SECTIONS
        self.answer_text = answer_text
        self.error = error
        self.calls = 0

    def answer_question(self, question, mode, top_k):
        self.calls = self.calls + 1
        if self.error is not None:
            raise self.error
        return {"answer": self.answer_text, "hits": HITS, "retrieve_seconds": 3.04, "llm_seconds": 2.96}


def test_daily_limit_blocks_after_limit_and_resets_next_day():
    limit = demo.DailyLimit(2)
    assert limit.try_use("2026-12-23") is True
    assert limit.try_use("2026-12-23") is True
    assert limit.try_use("2026-12-23") is False
    assert limit.try_use("2026-12-24") is True


def test_empty_and_too_long_questions_are_refused():
    assert demo.check_question("   ") == "Please type a question."
    assert demo.check_question("x" * (config.DEMO_MAX_QUESTION_CHARS + 1)) is not None
    assert demo.check_question("Can I be paid late?") is None


def test_rejected_question_does_not_call_the_model_or_use_the_limit():
    system = FakeSystem("unused")
    limit = demo.DailyLimit(1)
    demo.answer("", system, limit, "2026-12-23")
    assert system.calls == 0
    assert limit.count == 0


def test_answer_bolds_cited_section_and_shows_its_text():
    system = FakeSystem("No, not without consent [Section 19].")
    answer_text, sections = demo.answer("Can I be moved to part-time?", system, demo.DailyLimit(5), "2026-12-23")
    assert answer_text == "No, not without consent [Section 19]."
    assert "**Section 19: Part-time employment (cited)**" in sections
    assert "- Section 35: Payment of remuneration" in sections
    assert "19. Part-time employment: (1) ..." in sections
    assert "35. Payment of remuneration" not in sections
    assert "search 3.0 s, Gemini 3.0 s" in sections


def test_refusal_pointer_is_not_shown_as_cited():
    system = FakeSystem(REFUSAL)
    answer_text, sections = demo.answer("Is there a creche?", system, demo.DailyLimit(5), "2026-12-23")
    assert answer_text == REFUSAL
    assert "(cited)" not in sections
    assert "19. Part-time employment: (1) ..." not in sections


def test_daily_limit_reached_does_not_call_the_model():
    system = FakeSystem("unused")
    limit = demo.DailyLimit(0)
    answer_text, sections = demo.answer("Can I be paid late?", system, limit, "2026-12-23")
    assert "limit" in answer_text
    assert system.calls == 0


def test_rate_limit_error_gives_a_friendly_message():
    error = Exception("429 RESOURCE_EXHAUSTED: quota exceeded, GenerateRequestsPerMinutePerProjectPerModel-FreeTier")
    answer_text, sections = demo.answer("Can I be paid late?", FakeSystem(error=error), demo.DailyLimit(5), "2026-12-23")
    assert answer_text == "Too many questions right now. Please try again in a minute."
    assert sections == ""


def test_other_error_gives_a_general_message():
    answer_text, sections = demo.answer("Can I be paid late?", FakeSystem(error=ValueError("boom")),
                                        demo.DailyLimit(5), "2026-12-23")
    assert answer_text == "Something went wrong while asking the model. Please try again later."
