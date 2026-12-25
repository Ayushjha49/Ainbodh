# Tests for src/agent.py (Stage 4). No models, no Gemini.

import agent
import metrics
import prompting


SECTIONS = {
    "31": {"section_no": "31", "section_title": "Overtime", "text": "31. Overtime text."},
    "4": {"section_no": "4", "section_title": "Forced labour prohibited", "text": "4. Forced labour text."},
}


def test_grader_sees_exactly_the_answer_prompt():
    prompt = agent.grade_prompt("q?", ["31", "4"], SECTIONS, "labour")
    same = prompting.build_prompt_whole("q?", [{"key": "31"}, {"key": "4"}], SECTIONS, "labour")
    assert prompt == same


def test_grader_rules_name_the_law_and_never_answer():
    rules = prompting.grader_rules_for("constitution")
    assert "the Constitution of Nepal" in rules
    assert "LAW_NAME" not in rules
    assert "You do NOT answer the question." in rules
    assert "Labour Act of Nepal" in prompting.grader_rules_for("labour")


def test_parse_grade_plain_and_fenced_json():
    plain = agent.parse_grade('{"enough": false, "missing": "a rule on forced work", "legal_terms": ["forced labour", " bonded labour "]}')
    assert plain == {"enough": False, "missing": "a rule on forced work", "legal_terms": ["forced labour", "bonded labour"],
                     "readable": True}
    fenced = agent.parse_grade('```json\n{"enough": true, "missing": "", "legal_terms": []}\n```')
    assert fenced["enough"] is True
    assert fenced["readable"] is True


def test_unreadable_grade_counts_as_enough_and_is_marked():
    for text in [None, "", "I think the texts are enough.", '{"enough": "yes"}', '{"enough": tru']:
        grade = agent.parse_grade(text)
        assert grade["enough"] is True
        assert grade["readable"] is False


def test_flag_scores_by_hand():
    # 4 answerable questions. Truth: piles 1 and 2 lack the gold. The signal flags 1 and 3.
    # Right flags 1 (q1), wrong flags 1 (q3), missed 1 (q2) -> precision 1/2, recall 1/2
    truth = {"1": True, "2": True, "3": False, "4": False}
    flagged = {"1": True, "2": False, "3": True, "4": False}
    scores = metrics.flag_scores(truth, flagged)
    assert scores["true_positive"] == 1
    assert scores["false_positive"] == 1
    assert scores["false_negative"] == 1
    assert scores["precision"] == 0.5
    assert scores["recall"] == 0.5
    # Nothing flagged: precision cannot be computed
    assert metrics.flag_scores({"1": True}, {"1": False})["precision"] is None


# ---------- The rewrite (Stage 4.3) ----------

def test_rewrite_rules_name_the_law_and_never_answer():
    rules = prompting.rewrite_rules_for("labour")
    assert "the Labour Act of Nepal" in rules
    assert "LAW_NAME" not in rules
    assert "You do NOT answer the question." in rules
    assert "Do not give section or article numbers." in rules
    assert "the Constitution of Nepal" in prompting.rewrite_rules_for("constitution")


def test_rewrite_sees_only_the_question():
    assert prompting.build_rewrite_prompt("Can my boss keep my passport?") == "QUESTION: Can my boss keep my passport?"


def test_parse_rewrite_plain_and_fenced_json():
    assert agent.parse_rewrite('{"query": " Is forced labour allowed? "}') == {"query": "Is forced labour allowed?",
                                                                               "readable": True}
    fenced = agent.parse_rewrite('```json\n{"query": "right to information"}\n```')
    assert fenced == {"query": "right to information", "readable": True}


def test_unreadable_rewrite_gives_no_second_query():
    for text in [None, "", "Here is the rewrite: forced labour", '{"query": 5}', '{"query": "  "}', '{"query": "x"']:
        assert agent.parse_rewrite(text) == {"query": "", "readable": False}


def test_rewrite_that_names_a_number_is_counted():
    import rewrite_queries
    assert rewrite_queries.names_a_number("What does Section 4 say about forced labour?")
    assert rewrite_queries.names_a_number("articles 27 and 35")
    assert not rewrite_queries.names_a_number("Is forced labour prohibited for 3 months of work?")
