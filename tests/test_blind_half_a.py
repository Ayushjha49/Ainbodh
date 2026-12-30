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


def test_experiment_answers_go_to_their_own_file():
    assert half_a.answers_path_for("labour", None) == half_a.ANSWERS_PATH
    assert half_a.answers_path_for("labour", "partial").endswith("answers_half_a_partial.json")
    assert half_a.answers_path_for("constitution", "partial").endswith("answers_constitution_blind_partial.json")


def test_compare_applies_a1_a2_and_lists_changed_answers():
    rows = rows_with_questions()
    before = {}
    after = {}
    for key, answer, retrieved in [("A:1", REFUSAL, ["45"]), ("B:4", "Overtime [Section 29].", ["29", "31"]),
                                   ("C:2", REFUSAL, ["4"])]:
        before[key] = {"answer": answer, "retrieved": retrieved, "type": "", "gold": "", "act_filter": "labour"}
    for row in rows:
        before[half_a.row_key(row)]["type"] = row["type"]
        before[half_a.row_key(row)]["gold"] = row["gold_sections"]
        after[half_a.row_key(row)] = dict(before[half_a.row_key(row)])
    after["A:1"]["answer"] = "Paid leave [Section 45]. The sections do not cover pay."
    after["B:4"]["answer"] = "Overtime [Section 29] and its limit [Section 31]."
    lines = half_a.compare_lines([("Made-up set", rows, before, after)])
    text = "\n".join(lines)
    assert "| Wrongly refused | 1 ['A:1'] | 0 [] |" in text
    assert "A1 wrong refusals on the answerable practice questions: 1 -> 0 (needs 15 or fewer): PASS" in text
    assert "A2 questions the law does not answer, refused: 1 of 1 (needs all): PASS" in text
    assert "   A:1 (refused -> 45)" in lines
    assert "   B:4 (29 -> 29, 31)" in lines
    assert "Made-up question" not in text and "Paid leave" not in text


def test_compare_fails_a2_when_a_no_answer_question_is_answered():
    rows = rows_with_questions()
    before = {}
    for row in rows:
        before[half_a.row_key(row)] = {"answer": REFUSAL, "retrieved": [], "type": row["type"],
                                       "gold": row["gold_sections"], "act_filter": "labour"}
    after = {}
    for key in before:
        after[key] = dict(before[key])
    after["C:2"]["answer"] = "Yes [Section 4]."
    text = "\n".join(half_a.compare_lines([("Made-up set", rows, before, after)]))
    assert "A2 questions the law does not answer, refused: 0 of 1 (needs all): FAIL" in text


def test_experiment_arguments_are_strict():
    for arguments in [["dry"], ["compare"], ["compare", "constitution", "rules=partial"], ["rescore", "rules=partial"],
                      ["run", "rules=nonsense"], ["run", "labour", "rules=partial"]]:
        try:
            half_a.main(arguments)
            assert False, "should have stopped: " + str(arguments)
        except SystemExit as stop:
            assert "Usage" in str(stop) or "Unknown rule set" in str(stop)


def test_compare_reports_the_fixed_partial2_sentence():
    rows = rows_with_questions()
    before = {}
    after = {}
    for row in rows:
        key = half_a.row_key(row)
        before[key] = {"answer": "Rule [Section 45].", "retrieved": ["45"], "type": row["type"],
                       "gold": row["gold_sections"], "act_filter": "labour"}
        after[key] = dict(before[key])
    before["C:2"]["answer"] = REFUSAL
    after["C:2"]["answer"] = REFUSAL
    after["A:1"]["answer"] = "Rule [Section 45]. The provided sections do not answer the rest of this question."
    text = "\n".join(half_a.compare_lines([("Made-up set", rows, before, after)]))
    assert "   Made-up set: baseline 0 of 2 answered | experiment 1 of 2 answered" in text


def test_top_experiment_has_its_own_file_and_arguments():
    assert half_a.answers_path_for("labour", "top15").endswith("answers_half_a_top15.json")
    assert half_a.answers_path_for("constitution", "top15").endswith("answers_constitution_blind_top15.json")
    assert half_a.is_top_experiment("top15") and not half_a.is_top_experiment("partial2")
    # one change at a time: never rules= and top= together; top must be more than 10
    for arguments in [["run", "rules=partial2", "top=15"], ["dry", "top=10"], ["dry", "top=abc"], ["rescore", "top=15"]]:
        try:
            half_a.main(arguments)
            assert False, "should have stopped: " + str(arguments)
        except SystemExit as stop:
            assert "Usage" in str(stop)


def top_runs():
    # Made-up baseline and 15-section runs for the three made-up rows (A:1 single 45, B:4 multi 29;31, C:2 not_in_act)
    rows = rows_with_questions()
    before = {}
    for row in rows:
        before[half_a.row_key(row)] = {"answer": REFUSAL, "retrieved": ["45"], "type": row["type"],
                                       "gold": row["gold_sections"], "act_filter": "labour", "input_tokens": 1000}
    before["B:4"]["answer"] = "Overtime [Section 29]."
    after = {}
    for key in before:
        after[key] = dict(before[key])
        after[key]["input_tokens"] = 1400
    return rows, before, after


def test_top_rule_a1_counts_net_gain_and_a4_tokens():
    rows, before, after = top_runs()
    after["A:1"]["answer"] = "Paid leave [Section 45]."
    after["B:4"]["answer"] = "Overtime [Section 29] and its limit [Section 31]."
    sets = [("Made-up set", rows, before, after)]
    text = "\n".join(half_a.compare_lines(sets, "top15"))
    assert "Questions citing more gold: 2 ['A:1', 'B:4'] | citing fewer: 0 []" in text
    assert "A1 net gain 2 (needs 3 or more) and wrong refusals 1 -> 0 (needs no rise): FAIL" in text
    assert "Input tokens per question, Made-up set: 1000 -> 1400 (1.4 x)" in text
    assert "A4 input tokens at most 1.6 x the baseline in each law: PASS" in text
    assert "A2 questions the law does not answer, refused: 1 of 1 (needs all): PASS" in text
    assert "fixed sentence" not in text
    # the same gain three times over (three copies of the set) passes A1
    text = "\n".join(half_a.compare_lines(sets * 3, "top15"))
    assert "A1 net gain 6 (needs 3 or more) and wrong refusals 3 -> 0 (needs no rise): PASS" in text


def test_top_rule_a1_fails_when_refusals_rise_and_a4_fails_on_tokens():
    rows, before, after = top_runs()
    after["A:1"]["answer"] = "Paid leave [Section 45]."
    after["B:4"]["answer"] = REFUSAL
    for key in after:
        after[key]["input_tokens"] = 1700
    text = "\n".join(half_a.compare_lines([("Made-up set", rows, before, after)], "top15"))
    assert "citing fewer: 1 ['B:4']" in text
    assert "A1 net gain 0 (needs 3 or more) and wrong refusals 1 -> 1 (needs no rise): FAIL" in text
    assert "A4 input tokens at most 1.6 x the baseline in each law: FAIL" in text


def test_model_experiment_arguments_and_file():
    assert half_a.is_model_experiment("gemini-3.8-flash")
    assert not half_a.is_model_experiment("gemini-3.1-flash-lite") and not half_a.is_model_experiment("top15")
    assert half_a.answers_path_for("labour", "gemini-3.8-flash").endswith("answers_half_a_gemini-3.8-flash.json")
    for arguments in [["run", "model=gemini-3.8-flash", "rules=partial2"], ["dry", "model=gemini-3.8-flash", "top=15"],
                      ["rescore", "model=gemini-3.8-flash"]]:
        try:
            half_a.main(arguments)
            assert False, "should have stopped: " + str(arguments)
        except SystemExit as stop:
            assert "Usage" in str(stop)
    try:
        half_a.main(["dry", "model=some-unpriced-model"])
        assert False
    except SystemExit as stop:
        assert "Unknown model" in str(stop)


def model_runs():
    rows = rows_with_questions()
    before = {}
    for row in rows:
        before[half_a.row_key(row)] = {"answer": REFUSAL, "retrieved": ["45"], "type": row["type"],
                                       "gold": row["gold_sections"], "act_filter": "labour", "input_tokens": 4000,
                                       "output_tokens": 100, "thinking_tokens": None, "retrieve_seconds": 1.0,
                                       "llm_seconds": 2.0}
    before["B:4"]["answer"] = "Overtime [Section 29]."
    after = {}
    for key in before:
        after[key] = dict(before[key])
        after[key]["thinking_tokens"] = 400
        after[key]["llm_seconds"] = 4.0
    return rows, before, after


def test_model_rule_relabels_every_question_either_run_answered_and_checks_cost():
    rows, before, after = model_runs()
    after["A:1"]["answer"] = "Paid leave [Section 45]."
    text = "\n".join(half_a.compare_lines([("Made-up set", rows, before, after)], "gemini-3.8-flash"))
    # A:1 answered now, B:4 answered in both (same citation, still relabelled), C:2 refused in both (not relabelled)
    assert "(2): none worse" in text
    assert "   A:1 (refused -> 45)" in text and "   B:4 (29 -> 29)" in text and "C:2 (" not in text
    assert "A1 wrong refusals on the answerable practice questions: 1 -> 0 (needs 15 or fewer): PASS" in text
    assert "A2 questions the law does not answer, refused: 1 of 1 (needs all): PASS" in text
    # after: 4000 in at $1.50 + 500 out at $7.50 per 1M = $0.00975 per question = $9.75 per 1,000; p50 5 s
    assert "cost per 1,000 questions $9.75 | p50 5.0 s" in text
    assert "A5 cost at most $10 per 1,000 questions and p50 at most 6 s: PASS" in text
    # waits between retries are left out of the latency: 10 s of Gemini time with 8 s of waiting = 2 s + 1 s retrieval
    for key in after:
        after[key]["llm_seconds"] = 10.0
        after[key]["wait_seconds"] = 8.0
    text = "\n".join(half_a.compare_lines([("Made-up set", rows, before, after)], "gemini-3.8-flash"))
    assert "cost per 1,000 questions $9.75 | p50 3.0 s" in text
    for key in after:
        after[key]["thinking_tokens"] = 600
    text = "\n".join(half_a.compare_lines([("Made-up set", rows, before, after)], "gemini-3.8-flash"))
    assert "A5 cost at most $10 per 1,000 questions and p50 at most 6 s: FAIL" in text


def test_low_thinking_variant_is_its_own_experiment_with_the_same_price():
    assert half_a.is_model_experiment("gemini-3.8-flash-low")
    assert half_a.MODEL_EXPERIMENTS["gemini-3.8-flash-low"] == {"model": "gemini-3.8-flash", "thinking_level": "low"}
    assert half_a.MODEL_EXPERIMENTS["gemini-3.8-flash"]["thinking_level"] is None
    assert half_a.answers_path_for("constitution", "gemini-3.8-flash-low").endswith(
        "answers_constitution_blind_gemini-3.8-flash-low.json")
    rows, before, after = model_runs()
    text = "\n".join(half_a.compare_lines([("Made-up set", rows, before, after)], "gemini-3.8-flash-low"))
    assert "cost per 1,000 questions $9.75" in text   # priced as gemini-3.8-flash
    assert "Answers that needed a wait and retry (timeout, 503 or 429), reported only: 0" in text


def test_a_run_that_stops_on_a_failure_exits_with_status_1(tmp_path):
    # Labour gave up at its first question on 28 Dec and "&&" still started the Constitution run
    rows = rows_with_questions()
    path = str(tmp_path / "answers.json")
    script = dict(SCRIPT)
    script["Made-up question 1?"] = "FAIL"
    answers = {}
    half_a.run_questions(FakeSystem(script), half_a.still_to_run(rows, answers), answers, path, {}, lambda text: None)
    assert half_a.exit_status(rows, answers) == 1
    assert half_a.exit_status(rows, {}) == 1   # nothing answered at all is a failure too
    answers = {}
    half_a.run_questions(FakeSystem(SCRIPT), half_a.still_to_run(rows, answers), answers, path, {}, lambda text: None)
    assert half_a.exit_status(rows, answers) == 0


class FakeRunSystem(FakeSystem):
    # What main() needs from a loaded pipeline
    rule_set = "standard"

    class retriever:
        rerank_weight = 1.0

    def warm_up(self, mode, top_k):
        pass


def run_main_with_fakes(monkeypatch, tmp_path, script):
    # main(["run"]) on made-up labels, a fake pipeline and no git, models or Gemini
    import sys
    import types
    labels = str(tmp_path / "labels.csv")
    half_a.label_blind.save_rows(labels, rows_with_questions(), half_a.label_blind.COLUMNS)
    sets = {"labour": {"labels": labels, "answers": str(tmp_path / "answers.json"), "name": "Made-up set"}}
    monkeypatch.setattr(half_a, "SETS", sets)
    monkeypatch.setattr(half_a, "git_output", lambda arguments: "")
    monkeypatch.setattr(half_a.corpus, "load_act_data", lambda act: ([], None, {"45": {}, "29": {}, "31": {}}))
    monkeypatch.setattr(half_a.blind_weight_check, "check_labels", lambda rows, sections, act: [])
    fake_pipeline = types.ModuleType("pipeline")
    fake_pipeline.load_pipeline = lambda *arguments, **options: FakeRunSystem(script)
    fake_timing = types.ModuleType("time_retrieval")
    fake_timing.power_state = lambda: "test"
    monkeypatch.setitem(sys.modules, "pipeline", fake_pipeline)
    monkeypatch.setitem(sys.modules, "time_retrieval", fake_timing)
    try:
        half_a.main(["run"])
    except SystemExit as stop:
        return stop.code
    return "no exit"


def test_main_exits_1_when_the_run_stops_and_0_when_it_finishes(monkeypatch, tmp_path):
    script = dict(SCRIPT)
    script["Made-up question 0?"] = "FAIL"
    assert run_main_with_fakes(monkeypatch, tmp_path, script) == 1
    finished = tmp_path / "finished"
    finished.mkdir()
    assert run_main_with_fakes(monkeypatch, finished, SCRIPT) == 0


def test_careful_runs_on_labour_only_and_relabels_every_answered_question():
    assert half_a.acts_for("careful") == ["labour"]
    assert half_a.acts_for("partial2") == ["labour", "constitution"]
    try:
        half_a.main(["dry", "constitution", "rules=careful"])
        assert False, "should have stopped"
    except SystemExit as stop:
        assert "labour practice set only" in str(stop)
    rows, before, after = model_runs()
    after["B:4"]["answer"] = "Overtime [Section 29], with its limit [Section 31]."
    text = "\n".join(half_a.compare_lines([("Made-up set", rows, before, after)], "careful"))
    # B:4 answered in both runs: relabelled although its outcome changed or not; A:1 and C:2 refused in both: not
    assert "(1): at least 2 more Correct & supported, none worse, none newly harmful." in text
    assert "   B:4 (29 -> 29, 31)" in text and "A:1 (" not in text
    assert "A3 wrong refusals 1 -> 1 (needs 8 or fewer) and gold cited 0.25 -> 0.5 (needs at least 0.351): PASS" in text
    assert "Reported, before: answer words " in text and "Reported, after: answer words " in text
    after["A:1"]["answer"] = REFUSAL
    after["B:4"]["answer"] = REFUSAL
    text = "\n".join(half_a.compare_lines([("Made-up set", rows, before, after)], "careful"))
    assert "gold cited 0.25 -> 0.0 (needs at least 0.351): FAIL" in text


class FakeRewriteSystem(FakeSystem):
    # Records the mode and rewrite each question was searched with
    def answer_question(self, question, mode, top_k, rewrite_query=None):
        self.seen = getattr(self, "seen", [])
        self.seen.append((mode, rewrite_query))
        return FakeSystem.answer_question(self, question, mode, top_k)


def test_rewrite_run_uses_the_saved_rewrite_and_keeps_its_cost(tmp_path):
    rows = rows_with_questions()
    rewrites = {}
    for one in rows:
        rewrites[half_a.row_key(one)] = {"question": one["question"], "rewrite": {"query": "legal words " + one["line"]},
                                         "input_tokens": 190, "output_tokens": 30, "llm_seconds": 2.0, "wait_seconds": 0.5}
    system = FakeRewriteSystem(SCRIPT)
    answers = {}
    half_a.run_questions(system, rows, answers, str(tmp_path / "a.json"), {}, lambda text: None, rewrites=rewrites)
    assert system.seen[0] == ("rewrite", "legal words 1")
    assert answers["A:1"]["rewrite"] == {"query": "legal words 1", "input_tokens": 190, "output_tokens": 30,
                                         "llm_seconds": 2.0, "wait_seconds": 0.5}
    assert half_a.answers_path_for("labour", "rewrite").endswith("answers_half_a_rewrite.json")


def test_rewrite_rule_lines_a0_a1_a2_a4():
    rows, before, after = model_runs()
    for key in after:
        after[key]["thinking_tokens"] = None
        after[key]["wait_seconds"] = 0.0
        after[key]["rewrite"] = {"query": "x", "input_tokens": 200, "output_tokens": 40, "llm_seconds": 1.5, "wait_seconds": 0.5}
    after["A:1"]["answer"] = "Paid leave [Section 45]."
    after["A:1"]["retrieved"] = ["45"]
    after["B:4"]["retrieved"] = ["29", "31"]
    after["B:4"]["answer"] = "Overtime [Section 29] and its limit [Section 31]."
    text = "\n".join(half_a.compare_lines([("Made-up set", rows, before, after)], "rewrite"))
    # piles: A:1 1.0, B:4 1.0 -> 1.0 (Labour needs 0.60)
    assert "A0 Made-up set gold in pile 1.0 (needs at least 0.6): pass" in text
    assert "A1 net gain 2 (needs 3 or more) and wrong refusals 1 -> 0 (needs no rise): FAIL" in text
    assert "A2 questions the law does not answer, refused: 1 of 1 (needs all): PASS" in text
    # per question: (4000 + 200) in, (100 + 40) out -> $0.00105 + $0.00021 = $1.26 per 1,000;
    # time 1 s retrieve + 4 s answer + 1 s rewrite without its wait = 6 s
    assert "A4 with the rewrite call: cost per 1,000 questions $1.26 (needs at most $2) | p50 6.0 s" in text
    assert "(p50 needs at most 6 s; waits left out): PASS" in text
    assert "   A:1 (refused -> 45)" in text


def test_rewrite_needs_its_saved_rewrites(monkeypatch, tmp_path):
    # a made-up rewrites file, never the real practice one
    monkeypatch.setattr(half_a, "PRACTICE_REWRITES", {"labour": str(tmp_path / "none.json")})
    rows = rows_with_questions()
    try:
        half_a.load_practice_rewrites("labour", [dict(rows[0], question="A question with no saved rewrite?")])
        assert False, "should have stopped"
    except SystemExit as stop:
        assert "No saved rewrite" in str(stop)


def test_stronger_model_with_saved_rewrites_is_one_experiment_with_two_changes():
    name = "gemini-3.5-flash-lite-rewrite"
    assert half_a.is_model_experiment(name) and half_a.uses_saved_rewrites(name)
    assert half_a.uses_saved_rewrites("rewrite") and not half_a.uses_saved_rewrites("gemini-3.8-flash")
    assert half_a.MODEL_EXPERIMENTS[name] == {"model": "gemini-3.5-flash-lite", "thinking_level": None, "rewrite": True}
    assert half_a.answers_path_for("labour", name).endswith("answers_half_a_gemini-3.5-flash-lite-rewrite.json")
    # rewrite=saved on top of it is still two experiments at once
    try:
        half_a.main(["dry", "model=" + name, "rewrite=saved"])
        assert False, "should have stopped"
    except SystemExit as stop:
        assert "Usage" in str(stop)


def test_model_with_rewrite_adds_the_saved_rewrite_call_to_cost_and_time():
    rows, before, after = model_runs()
    for key in after:
        after[key]["thinking_tokens"] = None
        after[key]["wait_seconds"] = 0.0
        after[key]["rewrite"] = {"query": "x", "input_tokens": 200, "output_tokens": 40, "llm_seconds": 1.5, "wait_seconds": 0.5}
    text = "\n".join(half_a.compare_lines([("Made-up set", rows, before, after)], "gemini-3.5-flash-lite-rewrite"))
    # answer: 4000 in at $0.30 + 100 out at $2.50 per 1M = $0.00145; rewrite (flash-lite 3.1 prices):
    # 200 in at $0.25 + 40 out at $1.50 = $0.00011 -> $1.56 per 1,000; time 1 + 4 + (1.5 - 0.5) = 6 s
    assert "Saved rewrite call, added to the experiment: cost per 1,000 questions $0.11" in text
    assert "Tokens per question, after: input 4000 | output 100 | thinking 0 | cost per 1,000 questions $1.56 | p50 6.0 s" in text
    assert "A5 cost at most $10 per 1,000 questions and p50 at most 6 s (saved rewrite call included): PASS" in text


def test_r1_reference_lines_check_identical_prompts_and_report_the_model_alone():
    rows, before, after = model_runs()
    for key in before:
        before[key]["prompt_words"] = 2000
        after[key]["prompt_words"] = 2000
    after["A:1"]["answer"] = "Paid leave [Section 45]."
    text = "\n".join(half_a.r1_reference_lines([("Made-up set", rows, before, after)]))
    assert "prompts identical 3 of 3" in text and "wrongly refused 1 -> 0" in text and "citing more gold 1, fewer 0" in text
    assert "A0 sections and prompts identical to the R1 answer run: PASS" in text
    after["B:4"]["retrieved"] = ["29", "31"]
    text = "\n".join(half_a.r1_reference_lines([("Made-up set", rows, before, after)]))
    assert "prompts identical 2 of 3" in text
    assert "A0 sections and prompts identical to the R1 answer run: FAIL" in text


def test_flash_preview_learning_check_has_the_same_two_changes_and_its_own_file():
    name = "gemini-3-flash-preview-rewrite"
    assert half_a.uses_saved_rewrites(name)
    assert half_a.MODEL_EXPERIMENTS[name]["model"] == "gemini-3-flash-preview"
    assert half_a.MODEL_EXPERIMENTS[name]["learning_check_only"] is True
    assert half_a.answers_path_for("constitution", name).endswith("answers_constitution_blind_gemini-3-flash-preview-rewrite.json")
    rows, before, after = model_runs()
    for key in after:
        after[key]["thinking_tokens"] = 0
        after[key]["wait_seconds"] = 0.0
        after[key]["rewrite"] = {"query": "x", "input_tokens": 0, "output_tokens": 0, "llm_seconds": 0.0, "wait_seconds": 0.0}
    text = "\n".join(half_a.compare_lines([("Made-up set", rows, before, after)], name))
    # 4000 in at $0.50 + 100 out at $3.00 per 1M = $0.0023 per question
    assert "cost per 1,000 questions $2.3" in text


def test_combine_rule_lines_need_two_fewer_wrong_refusals_and_all_refused():
    rows, before, after = model_runs()
    for key in after:
        after[key]["answer"] = before[key]["answer"]
    after["A:1"]["answer"] = "Paid leave [Section 45] and its pay [Section 46]."
    text = "\n".join(half_a.compare_lines([("Made-up set", rows, before, after)], "combine"))
    # one wrong refusal fewer is not enough: the gain requirement needs two
    assert "A1 wrong refusals on the answerable practice questions: 1 -> 0 (needs -1 or fewer): FAIL" in text
    assert half_a.COMBINE_FEWER_REFUSALS == 2
    assert "A2 questions the law does not answer, refused: 1 of 1 (needs all): PASS" in text
    assert "(1): none worse" in text and "   A:1 (refused -> 45, 46)" in text
    after["C:2"]["answer"] = "An answer [Section 7]."
    text = "\n".join(half_a.compare_lines([("Made-up set", rows, before, after)], "combine"))
    assert "refused: 0 of 1 (needs all): FAIL" in text
