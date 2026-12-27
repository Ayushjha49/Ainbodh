# Tests for src/blind_half_a.py with MADE-UP rows and a fake pipeline (never the blind questions, never Gemini).

import os

import blind_half_a as half_a
import blind_weight_check

REFUSAL = "The provided sections of the Labour Act do not answer this question."


def row(writer, line, kind, gold, question="Made-up question?"):
    return {"writer": writer, "line": line, "question": question, "type": kind, "kind": "general",
            "gold_sections": gold, "reference_answer": "made up", "notes": ""}


ROWS = [row("A", "1", "single", "45"), row("B", "4", "multi", "29; 31"), row("C", "2", "not_in_act", "")]


class FakeSystem:
    # Answers from a script: {question: (retrieved, answer)}; "FAIL" raises like a quota stop
    def __init__(self, script):
        self.script = script
        self.calls = 0

    def answer_question(self, question, mode, top_k):
        self.calls = self.calls + 1
        if self.script[question] == "FAIL":
            raise RuntimeError("429 quota")
        retrieved, answer = self.script[question]
        return {"retrieved": retrieved, "answer": answer, "prompt_words": 100, "input_tokens": 10,
                "output_tokens": 5, "thinking_tokens": 0, "search_seconds": 0.01, "rerank_seconds": 1.0,
                "retrieve_seconds": 1.01, "llm_seconds": 1.5, "wait_seconds": 0.0, "from_cache": False}


def rows_with_questions():
    rows = []
    for number, one in enumerate(ROWS):
        copy = dict(one)
        copy["question"] = "Made-up question " + str(number) + "?"
        rows.append(copy)
    return rows


SCRIPT = {
    "Made-up question 0?": (["45", "46"], "Yes, paid maternity leave [Section 45]."),
    "Made-up question 1?": (["29", "2"], "Overtime rules [Section 29]."),
    "Made-up question 2?": (["4", "5"], REFUSAL),
}


def test_runs_every_question_once_saves_each_and_scores(tmp_path):
    path = str(tmp_path / "answers.json")
    rows = rows_with_questions()
    answers = {}
    printed = []
    system = FakeSystem(SCRIPT)
    half_a.run_questions(system, half_a.still_to_run(rows, answers), answers, path, {"git_commit": "x"},
                         printed.append)
    assert system.calls == 3
    saved = half_a.load_answers(path)
    assert sorted(saved) == ["A:1", "B:4", "C:2"]
    assert saved["B:4"]["gold"] == "29; 31"
    assert half_a.still_to_run(rows, saved) == []
    lines = "\n".join(half_a.summary_lines(rows, saved))
    assert "3 of 3 answered | answerable: 2 | not answered by the Act: 1" in lines
    assert "Gold in pile: 0.75 | cited: 0.75" in lines
    assert "Not in the Act, refused: 1 of 1" in lines
    assert "Needs a human look (answer without every gold cited, or answers a no-answer question): B:4" in lines
    assert not os.path.exists(path + ".tmp")


def test_a_stop_part_way_keeps_the_answers_and_the_next_run_does_only_the_rest(tmp_path):
    path = str(tmp_path / "answers.json")
    rows = rows_with_questions()
    script = dict(SCRIPT)
    script["Made-up question 1?"] = "FAIL"
    answers = {}
    printed = []
    half_a.run_questions(FakeSystem(script), half_a.still_to_run(rows, answers), answers, path, {}, printed.append)
    assert sorted(half_a.load_answers(path)) == ["A:1"]
    assert "Stopped at writer B line 4" in "\n".join(printed)

    answers = half_a.load_answers(path)
    todo = half_a.still_to_run(rows, answers)
    assert [half_a.row_key(one) for one in todo] == ["B:4", "C:2"]
    second = FakeSystem(SCRIPT)
    half_a.run_questions(second, todo, answers, path, {}, printed.append)
    assert second.calls == 2   # question A:1 is never asked again


def test_summary_and_messages_never_show_a_question_or_an_answer(tmp_path):
    path = str(tmp_path / "answers.json")
    rows = rows_with_questions()
    answers = {}
    printed = []
    half_a.run_questions(FakeSystem(SCRIPT), rows, answers, path, {}, printed.append)
    everything = "\n".join(printed + half_a.summary_lines(rows, answers))
    for one in rows:
        assert one["question"] not in everything
    assert "maternity" not in everything
    assert REFUSAL not in everything


def test_labels_changed_after_the_run_are_reported(tmp_path):
    path = str(tmp_path / "answers.json")
    rows = rows_with_questions()
    answers = {}
    half_a.run_questions(FakeSystem(SCRIPT), rows, answers, path, {}, lambda text: None)
    assert half_a.labels_changed_since_run(rows, answers) == []
    rows[0]["gold_sections"] = "45|47"
    assert half_a.labels_changed_since_run(rows, answers) == ["A:1"]


def test_labour_label_check_uses_labour_sections():
    sections = {"29": {}, "31": {}, "45": {}}
    rows = [row("A", "1", "single", "45"), row("A", "2", "single", "999"), row("A", "3", "multi", "29; 31")]
    problems = blind_weight_check.check_labels(rows, sections, "labour")
    assert problems == ["writer A line 2: gold '999' is not a Labour Act section"]


def test_usage_is_strict():
    for arguments in [[], ["go"], ["run", "now"]]:
        try:
            half_a.main(arguments)
            assert False, "should have stopped"
        except SystemExit as stop:
            assert "Usage" in str(stop)


def test_runner_reads_half_a_only():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(here, "src", "blind_half_a.py"), "r", encoding="utf-8") as f:
        source = f.read()
    assert "labour_half_a_labels.csv" in source
    assert "labour_split" not in source
    assert "writer" + "A.txt" not in source


def test_per_kind_table_and_kind_changes(tmp_path):
    path = str(tmp_path / "answers.json")
    rows = rows_with_questions()
    rows[1]["kind"] = "personal"
    rows[2]["kind"] = "opinion"
    answers = {}
    half_a.run_questions(FakeSystem(SCRIPT), rows, answers, path, {}, lambda text: None)
    assert answers["B:4"]["kind"] == "personal"
    lines = half_a.per_kind_lines(rows, answers)
    assert "| general | 1 | 1 | 1.0 | 1.0 | 0 | 0 of 0 |" in lines
    assert "| personal | 1 | 1 | 0.5 | 0.5 | 0 | 0 of 0 |" in lines
    assert "| opinion | 1 | 0 | - | - | 0 | 1 of 1 |" in lines
    assert "Per question kind:" in half_a.summary_lines(rows, answers)
    rows[0]["kind"] = "practical"
    assert half_a.labels_changed_since_run(rows, answers) == ["A:1"]


def test_rescore_side_by_side_and_change_list(tmp_path):
    path = str(tmp_path / "answers.json")
    frozen = rows_with_questions()
    answers = {}
    half_a.run_questions(FakeSystem(SCRIPT), frozen, answers, path, {}, lambda text: None)
    rechecked = []
    for one in frozen:
        rechecked.append(dict(one))
    rechecked[1]["gold_sections"] = "29"          # B:4 multi 29; 31 -> single 29
    rechecked[1]["type"] = "single"
    lines = half_a.side_by_side_lines(frozen, rechecked, answers)
    assert "| Gold in pile | 0.75 | 1.0 |" in lines
    assert "| Gold cited | 0.75 | 1.0 |" in lines
    assert "| Needs a human look | ['B:4'] | [] |" in lines
    assert half_a.change_lines(frozen, rechecked) == ["   B:4: type multi -> single | gold 29; 31 -> 29"]
    # the saved answers are not changed by re-scoring
    assert half_a.load_answers(path)["B:4"]["gold"] == "29; 31"


def test_constitution_set_saves_constitution_keys_and_rescore_stays_labour_only(tmp_path):
    path = str(tmp_path / "answers.json")
    rows = [row("A", "6", "multi", "17; Schedule 5", question="Made-up question 0?")]
    script = {"Made-up question 0?": (["17", "Schedule 5"], "Yes [Article 17].")}
    answers = {}
    half_a.run_questions(FakeSystem(script), rows, answers, path, {}, lambda text: None, act="constitution")
    assert answers["A:6"]["act_filter"] == "constitution"
    assert answers["A:6"]["gold"] == "17; Schedule 5"
    lines = half_a.summary_lines(rows, answers, "Blind Constitution (practice set)")
    assert lines[0].startswith("Blind Constitution (practice set): 1 of 1 answered")
    assert "Gold in pile: 1.0 | cited: 0.5" in lines[1]
    for arguments in [["rescore", "constitution"], ["run", "labour"]]:
        try:
            half_a.main(arguments)
            assert False, "should have stopped"
        except SystemExit as stop:
            assert "Usage" in str(stop)
