# Tests for src/practice_retrieval.py with MADE-UP rows, a fake retriever and a fake LLM
# (never the practice questions, never Gemini).

import practice_retrieval as pr


def row(writer, line, kind, gold, question):
    return {"writer": writer, "line": line, "question": question, "type": kind, "kind": "general",
            "gold_sections": gold, "reference_answer": "made up", "notes": ""}


class FakeLLM:
    def __init__(self, fail_on=None):
        self.fail_on = fail_on
        self.calls = 0

    def ask(self, prompt, rules):
        self.calls = self.calls + 1
        if self.fail_on is not None and self.fail_on in prompt:
            raise RuntimeError("503 UNAVAILABLE")
        return {"text": '{"query": "legal words"}', "input_tokens": 190, "output_tokens": 30,
                "llm_seconds": 1.5, "wait_seconds": 0.0}


def test_rewrites_are_saved_one_by_one_and_a_failure_stops_the_run(tmp_path):
    rows = [row("A", "1", "single", "45", "Made-up one?"), row("B", "2", "single", "29", "Made-up two?")]
    path = str(tmp_path / "rewrites.json")
    rewrites = {}
    printed = []
    assert pr.make_rewrites(rows, rewrites, path, FakeLLM(fail_on="two"), "rules", "abc", printed.append) is False
    assert list(pr.load_json(path)) == ["A:1"]
    assert pr.load_json(path)["A:1"]["rewrite"] == {"query": "legal words", "readable": True}
    # resumes with the missing one only
    llm = FakeLLM()
    assert pr.make_rewrites(rows, rewrites, path, llm, "rules", "abc", printed.append) is True
    assert llm.calls == 1 and len(pr.load_json(path)) == 2
    # never prints a question or a rewrite
    text = "\n".join(printed)
    assert "Made-up" not in text and "legal words" not in text


class FakeRetriever:
    # The question alone ranks ["9", "45"...]; with the rewrite, "29" comes in at the top
    def search_many(self, queries):
        before = ["9", "45", "1", "2", "3", "4", "5", "6", "7", "8", "29"]
        after = list(before)
        if len(queries) > 1 and queries[1] != "":
            after = ["29"] + before[:10]
        return {"per_query": [{"top_sections": before}], "all_sections": after}


def test_pile_before_and_after_and_new_sections_for_not_in_law_questions():
    items = [("A:1", "q", "rewrite", [["29"]]), ("B:2", "q", "rewrite", [["45"]]), ("C:3", "q", "", [["29"]]),
             ("D:4", "q", "rewrite", None)]
    piles, new_sections = pr.pile_before_after(FakeRetriever(), items)
    assert piles == {"A:1": (0.0, 1.0), "B:2": (1.0, 1.0), "C:3": (0.0, 0.0)}
    assert new_sections == {"D:4": ["29"]}
    assert pr.average_pair(piles) == (1 / 3, 2 / 3)


def test_rules_r11_and_r12():
    practice = {"labour": (0.5, 0.6), "constitution": (0.736, 0.80)}
    dev = {"labour": (0.97, 0.95), "constitution": (0.95, 0.96)}
    text = "\n".join(pr.rule_lines(practice, dev))
    assert "R1.1 labour practice pile 0.5 -> 0.6 (needs at least 0.6): pass" in text
    assert "R1.2 labour dev pile 0.97 -> 0.95 (may drop at most 0.02): pass" in text
    assert "R1 Stage 1: PASS" in text
    practice["constitution"] = (0.736, 0.79)
    dev["labour"] = (0.97, 0.94)
    text = "\n".join(pr.rule_lines(practice, dev))
    assert "R1.1 constitution practice pile 0.736 -> 0.79 (needs at least 0.8): fail" in text
    assert "R1.2 labour dev pile 0.97 -> 0.94 (may drop at most 0.02): fail" in text
    assert "R1 Stage 1: FAIL (stop: no answer run)" in text


def test_cost_and_latency_of_the_rewrite_call():
    records = [{"input_tokens": 200, "output_tokens": 40, "llm_seconds": 3.0, "wait_seconds": 2.0},
               {"input_tokens": 200, "output_tokens": 40, "llm_seconds": 2.0, "wait_seconds": 0.0}]
    line = pr.cost_and_latency_lines(records)[0]
    # 200 x $0.25 + 40 x $1.50 per 1M = $0.00011 per question = $0.11 per 1,000
    assert "input 200 | output 40 tokens | adds $0.11 per 1,000 questions | p50 1.0 s, p95 2.0 s" in line


def test_usage_is_strict():
    for arguments in [[], ["check"], ["rewrite", "labour"], ["check", "doc2query"]]:
        try:
            pr.main(arguments)
            assert False, "should have stopped"
        except SystemExit as stop:
            assert "Usage" in str(stop)
