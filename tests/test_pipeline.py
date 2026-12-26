# pipeline.answer_question with toy data, a fake retriever and a fake LLM.

from pipeline import Pipeline
from prompting import RULES

SECTION_BY_NUMBER = {
    "31": {"section_no": "31", "section_title": "Overtime", "text": "31. Overtime pay is 1.5 times."},
    "40": {"section_no": "40", "section_title": "Weekly leave", "text": "40. One day a week."},
}


class FakeRetriever:
    def __init__(self):
        self.modes_asked = []

    def search(self, question, mode, top_k):
        self.modes_asked.append(mode)
        hits = [
            {"section_no": "31", "piece": None, "score": 0.03},
            {"section_no": "40", "piece": None, "score": 0.02},
        ]
        return {"hits": hits[:top_k], "all_sections": ["31", "40"], "best_dense_score": 0.8,
                "timings": {"search_seconds": 0.01, "rerank_seconds": 0.0}}


class FakeLLM:
    def __init__(self):
        self.prompts = []

    def ask(self, prompt, system_instruction):
        assert system_instruction == RULES
        self.prompts.append(prompt)
        return {"text": "1.5 times [Section 31].", "input_tokens": 50, "output_tokens": 8, "thinking_tokens": 0,
                "llm_seconds": 0.1, "from_cache": False}


def test_dry_run_builds_prompt_without_llm():
    pipe = Pipeline(FakeRetriever(), SECTION_BY_NUMBER, llm=None)
    output = pipe.answer_question("Overtime pay?", "rrf", top_k=2, dry_run=True)
    assert output["answer"] is None
    assert output["retrieved"] == ["31", "40"]
    assert "[Section 40: Weekly leave]" in output["prompt"]
    assert output["prompt_words"] == len(output["prompt"].split())


def test_full_run_passes_prompt_to_llm():
    fake_llm = FakeLLM()
    pipe = Pipeline(FakeRetriever(), SECTION_BY_NUMBER, llm=fake_llm)
    output = pipe.answer_question("Overtime pay?", "rrf", top_k=1)
    assert output["answer"] == "1.5 times [Section 31]."
    assert output["input_tokens"] == 50
    assert fake_llm.prompts[0] == output["prompt"]
    assert "Weekly leave" not in output["prompt"]   # top_k=1


def test_answer_modes_map_to_search_modes():
    retriever = FakeRetriever()
    pipe = Pipeline(retriever, SECTION_BY_NUMBER)
    for mode in ["whole", "unique", "rrf"]:
        pipe.answer_question("q", mode, top_k=2, dry_run=True)
    assert retriever.modes_asked == ["pieces", "dense", "rrf"]


class FakeManyRetriever(FakeRetriever):
    # Records what search_many was asked; the rewrite brings section 40 to the front
    def __init__(self):
        FakeRetriever.__init__(self)
        self.queries_asked = []

    def search_many(self, queries, top_k):
        self.queries_asked.append(queries)
        hits = [
            {"section_no": "40", "piece": None, "score": 0.03},
            {"section_no": "31", "piece": None, "score": 0.02},
        ]
        return {"hits": hits[:top_k], "all_sections": ["40", "31"], "best_dense_score": 0.8,
                "per_query": [], "timings": {"search_seconds": 0.02, "rerank_seconds": 0.0}}


def test_rewrite_mode_searches_with_question_and_rewrite():
    retriever = FakeManyRetriever()
    pipe = Pipeline(retriever, SECTION_BY_NUMBER, llm=None)
    output = pipe.answer_question("Day off?", "rewrite", top_k=2, dry_run=True, rewrite_query="weekly leave")
    assert retriever.queries_asked == [["Day off?", "weekly leave"]]
    assert retriever.modes_asked == []   # the plain search is not used
    assert output["retrieved"] == ["40", "31"]
    assert output["rewrite_query"] == "weekly leave"
    # The prompt shows the person's own question, never the rewrite
    assert "Day off?" in output["prompt"]
    assert "weekly leave" not in output["prompt"]


def test_rewrite_mode_needs_a_rewrite():
    pipe = Pipeline(FakeManyRetriever(), SECTION_BY_NUMBER, llm=None)
    try:
        pipe.answer_question("Day off?", "rewrite", top_k=2, dry_run=True)
        assert False, "should have refused"
    except ValueError as error:
        assert "rewrite" in str(error)


def test_other_modes_ignore_the_rewrite_argument():
    retriever = FakeManyRetriever()
    pipe = Pipeline(retriever, SECTION_BY_NUMBER, llm=None)
    output = pipe.answer_question("Day off?", "rrf", top_k=2, dry_run=True)
    assert retriever.queries_asked == []
    assert output["rewrite_query"] is None


class RewriteThenAnswerLLM:
    def __init__(self):
        self.calls = []

    def ask(self, prompt, system_instruction):
        self.calls.append((prompt, system_instruction))
        if "You rewrite a person's question" in system_instruction:
            return {"text": '{"query": "weekly leave"}', "input_tokens": 20, "output_tokens": 5, "thinking_tokens": 0,
                    "llm_seconds": 0.7, "wait_seconds": 0.0, "from_cache": False}
        return {"text": "One day a week [Section 40].", "input_tokens": 50, "output_tokens": 8, "thinking_tokens": 0,
                "llm_seconds": 1.2, "wait_seconds": 0.0, "from_cache": False}


def test_rewrite_live_rewrites_first_then_answers_and_counts_both_calls():
    import prompting
    retriever = FakeManyRetriever()
    fake_llm = RewriteThenAnswerLLM()
    pipe = Pipeline(retriever, SECTION_BY_NUMBER, llm=fake_llm)
    output = pipe.answer_question("Day off?", "rewrite_live", top_k=2)
    assert fake_llm.calls[0] == (prompting.build_rewrite_prompt("Day off?"), prompting.rewrite_rules_for("labour"))
    assert fake_llm.calls[1][1] == RULES
    assert retriever.queries_asked == [["Day off?", "weekly leave"]]
    assert output["rewrite"]["query"] == "weekly leave"
    # End to end: both calls in the totals, and the rewrite's own numbers kept
    assert round(output["llm_seconds"], 3) == 1.9
    assert output["input_tokens"] == 70
    assert output["rewrite"]["llm_seconds"] == 0.7
    assert output["answer"] == "One day a week [Section 40]."


def test_rewrite_live_has_no_dry_run():
    pipe = Pipeline(FakeManyRetriever(), SECTION_BY_NUMBER, llm=None)
    try:
        pipe.answer_question("Day off?", "rewrite_live", top_k=2, dry_run=True)
        assert False, "should have refused"
    except ValueError as error:
        assert "no dry run" in str(error)


class NoCallsLLM:
    def ask(self, prompt, system_instruction):
        raise AssertionError("the warm-up must never call the LLM")


class FakeRetrieverWithPieces(FakeManyRetriever):
    # Hits carry a piece, so the old "pieces" mode can build its prompt too
    def piece_hits(self):
        hits = []
        for number in ["31", "40"]:
            piece = {"section_no": number, "section_title": SECTION_BY_NUMBER[number]["section_title"],
                     "piece_no": 1, "pieces_in_section": 1, "text": SECTION_BY_NUMBER[number]["text"]}
            hits.append({"key": number, "section_no": number, "piece": piece, "score": 0.1})
        return hits

    def search(self, question, mode, top_k):
        result = FakeManyRetriever.search(self, question, mode, top_k)
        result["hits"] = self.piece_hits()[:top_k]
        return result

    def search_many(self, queries, top_k):
        result = FakeManyRetriever.search_many(self, queries, top_k)
        result["hits"] = self.piece_hits()[:top_k]
        return result


def test_warm_up_works_in_every_mode_without_an_llm_call():
    # eval_answers.py warms up before timing; rewrite_live once crashed here (no dry run)
    from pipeline import ANSWER_MODES
    for mode in ANSWER_MODES:
        retriever = FakeRetrieverWithPieces()
        pipe = Pipeline(retriever, SECTION_BY_NUMBER, llm=NoCallsLLM())
        pipe.warm_up(mode, top_k=2)
        searched = len(retriever.modes_asked) + len(retriever.queries_asked)
        assert searched == 1, mode


def test_warm_up_for_rewrite_live_runs_both_searches():
    retriever = FakeManyRetriever()
    pipe = Pipeline(retriever, SECTION_BY_NUMBER, llm=NoCallsLLM())
    pipe.warm_up("rewrite_live", top_k=2)
    assert retriever.queries_asked == [["warm-up question", "warm-up rewrite"]]


def test_eval_answers_warms_up_through_the_pipeline():
    # The warm-up line itself must not call answer_question with a mode that has no dry run
    import os
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "eval_answers.py")
    with open(path, "r", encoding="utf-8") as f:
        source = f.read()
    assert "system.warm_up(mode, top_k)" in source
    assert '"warm-up question"' not in source
