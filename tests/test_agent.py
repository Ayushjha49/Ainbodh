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


# ---------- The agent loop (Stage 4.5) ----------

from pipeline import Pipeline

REFUSAL = "The provided sections of the Labour Act do not answer this question.\n\nThis is information, not legal advice."
ANSWER = "Forced labour is prohibited [Section 4].\n\nThis is information, not legal advice."


class LoopRetriever:
    # Plain search finds 31 only; any search with a rewrite also finds 4
    def __init__(self):
        self.searches = []

    def search(self, question, mode, top_k):
        self.searches.append([question])
        return {"hits": [{"key": "31", "section_no": "31", "piece": None, "score": 0.1}], "all_sections": ["31"],
                "best_dense_score": 0.5, "timings": {"search_seconds": 0.01, "rerank_seconds": 0.5}}

    def search_many(self, queries, top_k):
        self.searches.append(list(queries))
        hits = [{"key": "4", "section_no": "4", "piece": None, "score": 0.2},
                {"key": "31", "section_no": "31", "piece": None, "score": 0.1}]
        return {"hits": hits, "all_sections": ["4", "31"], "best_dense_score": 0.5, "per_query": [],
                "timings": {"search_seconds": 0.02, "rerank_seconds": 1.0}}


class ScriptedLLM:
    # Answers from a list (one per answer call) and rewrites from another list
    def __init__(self, answers, rewrites):
        self.answers = list(answers)
        self.rewrites = list(rewrites)
        self.calls = []

    def ask(self, prompt, system_instruction):
        self.calls.append((prompt, system_instruction))
        if "You rewrite a person's question" in system_instruction:
            text = self.rewrites.pop(0)
        else:
            text = self.answers.pop(0)
        return {"text": text, "input_tokens": 100, "output_tokens": 10, "thinking_tokens": 0,
                "llm_seconds": 1.0, "wait_seconds": 0.0, "from_cache": False}


def make_agent_pipe(answers, rewrites):
    llm = ScriptedLLM(answers, rewrites)
    retriever = LoopRetriever()
    return Pipeline(retriever, SECTIONS, llm=llm), llm, retriever


def test_agent_answered_at_once_costs_one_call():
    pipe, llm, retriever = make_agent_pipe([ANSWER], [])
    result = agent.run_agent(pipe, "Can he force me to work?")
    assert result["llm_calls"] == 1
    assert result["retries"] == 0
    assert result["stopped_because"] == "answered"
    assert retriever.searches == [["Can he force me to work?"]]
    assert result["answer"] == ANSWER


def test_agent_retries_once_with_the_question_only_rewrite():
    pipe, llm, retriever = make_agent_pipe([REFUSAL, ANSWER], ['{"query": "forced labour"}'])
    result = agent.run_agent(pipe, "Can he force me to work?")
    assert result["llm_calls"] == 3
    assert result["stopped_because"] == "answered"
    # The first rewrite is exactly the 4.3 / 4.4 prompt, so its call can come from the cache
    rewrite_prompt, rewrite_rules = llm.calls[1]
    assert rewrite_prompt == prompting.build_rewrite_prompt("Can he force me to work?")
    assert rewrite_rules == prompting.rewrite_rules_for("labour")
    assert retriever.searches[1] == ["Can he force me to work?", "forced labour"]
    assert result["first_retrieved"] == ["31"]
    assert result["retrieved"] == ["4", "31"]
    # Totals cover every call: 3 calls x 100 input tokens, 3 x 1 s; two searches
    assert result["input_tokens"] == 300
    assert result["llm_seconds"] == 3.0
    assert round(result["rerank_seconds"], 3) == 1.5
    assert [step["step"] for step in result["trace"]] == ["answer", "rewrite", "answer"]


def test_agent_second_rewrite_sees_the_question_and_earlier_rewrite_only():
    pipe, llm, retriever = make_agent_pipe([REFUSAL, REFUSAL, REFUSAL],
                                           ['{"query": "forced labour"}', '{"query": "bonded labour"}'])
    result = agent.run_agent(pipe, "Can he force me to work?")
    assert result["llm_calls"] == 5
    assert result["retries"] == 2
    assert result["stopped_because"] == "max retries"
    second_prompt, second_rules = llm.calls[3]
    assert second_rules == prompting.rewrite_again_rules_for("labour")
    assert second_prompt == "QUESTION: Can he force me to work?\n\nEARLIER REWRITE:\n- forced labour"
    assert "SECTIONS" not in second_prompt
    assert retriever.searches[2] == ["Can he force me to work?", "forced labour", "bonded labour"]


def test_agent_stops_when_a_rewrite_brings_nothing_new():
    for bad_reply in ['{"query": "forced labour"}', "not json", '{"query": "Can he force me to work?"}']:
        pipe, llm, retriever = make_agent_pipe([REFUSAL, REFUSAL], ['{"query": "forced labour"}', bad_reply])
        result = agent.run_agent(pipe, "Can he force me to work?")
        assert result["stopped_because"] == "no new query"
        assert result["llm_calls"] == 4   # answer, rewrite, answer, rewrite (no third answer)
        assert result["answer"] == REFUSAL


def test_agent_retries_after_a_mixed_answer():
    mixed = "Section 2 defines employer [Section 2].\n\nThe provided sections of the Labour Act do not answer this question."
    pipe, llm, retriever = make_agent_pipe([mixed, ANSWER], ['{"query": "main employer"}'])
    result = agent.run_agent(pipe, "Who is my employer?")
    assert result["retries"] == 1
    assert result["answer"] == ANSWER


def test_second_rewrite_rules_keep_the_safety_rules():
    rules = prompting.rewrite_again_rules_for("constitution")
    assert "LAW_NAME" not in rules
    assert "You do NOT answer the question." in rules
    assert "Use different legal words than before." in rules
    assert "Do not give section or article numbers." in rules
    assert "do not say what the answer is" in rules


def test_build_subset_has_twenty_questions_and_every_target():
    assert len(agent.BUILD_IDS["labour"]) + len(agent.BUILD_IDS["constitution"]) == 20
    for qid in ["83", "94", "120"]:
        assert qid in agent.BUILD_IDS["labour"]
    for qid in ["7", "13", "35", "45", "50", "59"]:
        assert qid in agent.BUILD_IDS["constitution"]
