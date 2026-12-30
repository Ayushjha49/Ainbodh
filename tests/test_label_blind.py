# Tests for src/label_blind.py with a MADE-UP sample file (never the blind questions).
# The law text comes from the real clean files in data/clean/.

import csv
import os

import label_blind

COLUMNS = label_blind.COLUMNS


def make_file(tmp_path, rows):
    path = str(tmp_path / "labels.csv")
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        for row in rows:
            full = {"type": "", "kind": "", "gold_sections": "", "reference_answer": "", "notes": ""}
            full.update(row)
            writer.writerow(full)
    return path


def read_file(path):
    with open(path, "r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def drive(path, commands):
    # Runs the helper with scripted commands; returns everything it printed
    printed = []
    answers = list(commands)

    def ask(prompt):
        return answers.pop(0)

    label_blind.run(path, ask=ask, say=lambda text="": printed.append(str(text)))
    return "\n".join(printed)


SAMPLE = [
    {"writer": "A", "line": "6", "question": "Made-up question one, about information?"},
    {"writer": "A", "line": "9", "question": "Made-up question two?"},
    {"writer": "B", "line": "13", "question": "Made-up question three?"},
]


def test_labels_one_question_and_saves_commas_and_quotes(tmp_path):
    path = make_file(tmp_path, SAMPLE)
    out = drive(path, ["type single", "gold 27", 'answer Yes, every citizen may "demand and receive" information.',
                       "note made, up", "next", "quit"])
    rows = read_file(path)
    assert rows[0]["type"] == "single"
    assert rows[0]["gold_sections"] == "27"
    assert rows[0]["reference_answer"] == 'Yes, every citizen may "demand and receive" information.'
    assert rows[0]["notes"] == "made, up"
    assert rows[0]["question"] == SAMPLE[0]["question"]   # never changed
    assert "writer A line 9" in out   # moved on to the next one
    assert not os.path.exists(path + ".tmp")


def test_gold_that_does_not_exist_is_not_saved(tmp_path):
    path = make_file(tmp_path, SAMPLE)
    out = drive(path, ["gold 27; 999", "gold Schedule 12", "quit"])
    assert "Not saved: not in the Constitution: 999" in out
    assert "Not saved: not in the Constitution: Schedule 12" in out
    assert read_file(path)[0]["gold_sections"] == ""


def test_dev_set_gold_formats_are_accepted(tmp_path):
    path = make_file(tmp_path, SAMPLE)
    drive(path, ["gold 101; 131", "gold 106|107", "gold Schedule 5; Preamble", "quit"])
    assert read_file(path)[0]["gold_sections"] == "Schedule 5; Preamble"


def test_resume_skips_finished_questions_and_back_goes_to_them(tmp_path):
    done = dict(SAMPLE[0])
    done.update({"type": "not_in_act", "kind": "opinion", "gold_sections": "", "reference_answer": "The Constitution does not say."})
    path = make_file(tmp_path, [done, SAMPLE[1], SAMPLE[2]])
    out = drive(path, ["back", "quit"])
    assert "1 of 3 finished" in out
    first_shown = out.index("writer A line 9")
    assert out.index("writer A line 6") > first_shown   # reached only through "back"


def test_unclear_lines_say_to_check_the_labour_act(tmp_path):
    path = make_file(tmp_path, [SAMPLE[1]])
    out = drive(path, ["quit"])
    assert "check the Labour Act too" in out


def test_show_search_and_labour_read_the_clean_law(tmp_path):
    path = make_file(tmp_path, SAMPLE)
    out = drive(path, ["show 27", "show schedule 5", "show Preamble", "show 999", "search information",
                       "labour 31", "labour 999", "quit"])
    assert "Article 27: Right to Information" in out
    assert "Schedule 5" in out
    assert "Preamble" in out
    assert "No Article, Schedule or Preamble '999'" in out
    assert "Article 27: Right to Information | ..." in out
    assert "Section 31:" in out
    assert "No Labour Act Section '999'" in out


def test_next_says_when_a_question_is_not_finished(tmp_path):
    path = make_file(tmp_path, SAMPLE)
    out = drive(path, ["type multi", "next", "quit"])
    assert "not finished yet" in out


def test_helper_never_uses_gemini_or_the_search_system():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(here, "src", "label_blind.py"), "r", encoding="utf-8") as f:
        source = f.read()
    for forbidden in ["import llm", "import retrieval", "import pipeline", "import agent", "genai"]:
        assert forbidden not in source


def test_not_in_act_with_an_empty_gold_finishes_the_question(tmp_path):
    path = make_file(tmp_path, SAMPLE)
    out = drive(path, ["gold 27", "type not_in_act", "kind opinion", "gold", "answer The Constitution does not say.", "next", "quit"])
    row = read_file(path)[0]
    assert row["gold_sections"] == ""
    assert "gold saved: (empty)" in out
    assert label_blind.is_finished(row)
    assert "not finished yet" not in out


def test_lsearch_finds_labour_sections_and_search_stays_on_the_constitution(tmp_path):
    path = make_file(tmp_path, SAMPLE)
    out = drive(path, ["lsearch maternity", "lsearch MATERNITY", "lsearch zzqx", "lsearch", "search maternity", "search labour", "quit"])
    assert "5 Labour Act section(s) contain 'maternity':" in out
    assert "Section 45: Maternity leave | ..." in out
    assert "Section 46: Birth registration certificate to be submitted | ..." in out
    assert "5 Labour Act section(s) contain 'MATERNITY':" in out   # any case
    assert "0 Labour Act section(s) contain 'zzqx':" in out
    assert "Give a word, e.g. lsearch maternity" in out
    # plain "search" still looks only in the Constitution ("maternity" is not in it)
    assert "0 unit(s) contain 'maternity':" in out
    search_part = out.split("unit(s) contain 'labour':")[1]
    assert "Article 34: Right to Labour | ..." in search_part
    assert "Section " not in search_part
    assert read_file(path)[0]["type"] == ""   # searching never changes the file


def drive_labour(path, commands):
    printed = []
    answers = list(commands)

    def ask(prompt):
        return answers.pop(0)

    label_blind.run(path, ask=ask, say=lambda text="": printed.append(str(text)), act_id="labour")
    return "\n".join(printed)


def test_labour_mode_checks_gold_against_the_labour_act(tmp_path):
    path = make_file(tmp_path, SAMPLE)
    out = drive_labour(path, ["gold 999", "gold Schedule 5", "gold 45; 47", "type multi", "kind personal",
                              "answer Paid maternity leave, paid from the Social Security Fund.", "next", "quit"])
    assert "Blind labels for the Labour Act:" in out
    assert "Not saved: not in the Labour Act: 999" in out
    assert "Not saved: not in the Labour Act: Schedule 5" in out
    row = read_file(path)[0]
    assert row["gold_sections"] == "45; 47"
    assert label_blind.is_finished(row)


def test_labour_mode_show_and_search_use_the_labour_act_and_the_constitution_stays_reachable(tmp_path):
    path = make_file(tmp_path, SAMPLE)
    out = drive_labour(path, ["show 45", "show 999", "search maternity", "article 27", "csearch information",
                              "labour 31", "quit"])
    assert "Section 45: Maternity leave" in out
    assert "No Labour Act Section '999'" in out
    assert "5 Labour Act section(s) contain 'maternity':" in out
    assert "Article 27: Right to Information" in out
    assert "Article 27: Right to Information | ..." in out
    assert "Section 31:" in out


def test_labour_mode_has_no_constitution_unclear_note(tmp_path):
    path = make_file(tmp_path, [SAMPLE[1]])   # writer A line 9 is unclear only for the Constitution file
    out = drive_labour(path, ["quit"])
    assert "check the Labour Act too" not in out


def test_constitution_mode_article_and_csearch_still_work(tmp_path):
    path = make_file(tmp_path, SAMPLE)
    out = drive(path, ["article 27", "csearch information", "show 45", "quit"])
    assert "Article 27: Right to Information" in out
    assert "Article 45:" in out   # "show" is the Constitution here


def test_kind_is_checked_saved_and_needed_to_finish(tmp_path):
    path = make_file(tmp_path, SAMPLE)
    out = drive(path, ["kind weird", "type single", "gold 27", "answer Yes.", "next", "back", "kind personal", "next", "quit"])
    assert "Kind must be one of: general, personal, opinion, foreign, practical, other" in out
    assert "it needs a type, a kind, a gold" in out   # without a kind it was not finished
    row = read_file(path)[0]
    assert row["kind"] == "personal"
    assert label_blind.is_finished(row)


def test_a_file_without_the_kind_column_gets_it_on_the_first_save(tmp_path):
    path = str(tmp_path / "old.csv")
    old_columns = ["writer", "line", "question", "type", "gold_sections", "reference_answer", "notes"]
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=old_columns)
        writer.writeheader()
        writer.writerow({"writer": "A", "line": "6", "question": "Made-up, with a comma?", "type": "single",
                         "gold_sections": "27", "reference_answer": 'Yes, "quoted".', "notes": ""})
    drive(path, ["kind general", "quit"])
    with open(path, "r", encoding="utf-8", newline="") as f:
        assert f.readline().strip() == "writer,line,question,type,kind,gold_sections,reference_answer,notes"
    row = read_file(path)[0]
    assert row["kind"] == "general"
    assert row["question"] == "Made-up, with a comma?"
    assert row["reference_answer"] == 'Yes, "quoted".'


def drive_kinds(path, commands):
    printed = []
    answers = list(commands)

    def ask(prompt):
        return answers.pop(0)

    label_blind.run(path, ask=ask, say=lambda text="": printed.append(str(text)), kinds_only=True)
    return "\n".join(printed)


def test_kind_only_pass_changes_only_the_kind_and_skips_rows_that_have_one(tmp_path):
    finished = []
    for number, one in enumerate(SAMPLE):
        row = dict(one)
        row.update({"type": "single", "gold_sections": "27", "reference_answer": "Answer " + str(number) + ", as written.",
                    "notes": "note " + str(number)})
        finished.append(row)
    finished[0]["kind"] = "general"   # already has a kind: skipped
    path = make_file(tmp_path, finished)
    before = read_file(path)
    out = drive_kinds(path, ["type multi", "gold 20", "answer changed", "note changed", "kind foreign", "next",
                             "kind opinion", "next"])
    assert out.count("Locked in the kind-only pass") == 4
    assert "writer A line 6" not in out   # the row with a kind was skipped
    assert "All questions are finished." in out
    after = read_file(path)
    assert [row["kind"] for row in after] == ["general", "foreign", "opinion"]
    for old, new in zip(before, after):
        for column in ["writer", "line", "question", "type", "gold_sections", "reference_answer", "notes"]:
            assert old[column] == new[column]


def drive_recheck(recheck_path, frozen_path, commands):
    printed = []
    answers = list(commands)

    def ask(prompt):
        return answers.pop(0)

    label_blind.run(recheck_path, ask=ask, say=lambda text="": printed.append(str(text)), act_id="labour",
                    frozen_path=frozen_path)
    return "\n".join(printed)


def frozen_labour_file(tmp_path):
    rows = []
    for number, one in enumerate(SAMPLE):
        row = dict(one)
        row.update({"type": "multi", "kind": "personal", "gold_sections": "45; 47",
                    "reference_answer": "Answer " + str(number), "notes": ""})
        rows.append(row)
    return make_file(tmp_path, rows)


def test_recheck_keeps_or_changes_with_a_reason_and_never_writes_the_frozen_file(tmp_path):
    frozen = frozen_labour_file(tmp_path)
    with open(frozen, "r", encoding="utf-8") as f:
        frozen_before = f.read()
    recheck = str(tmp_path / "rechecked.csv")
    out = drive_recheck(recheck, frozen, [
        "keep", "next",                                     # row 1: kept
        "kind general", "answer new", "gold 45", "keep",    # row 2: locked fields, then a change
        "why 47 is about pay, the question is only about leave", "next",
        "type not_in_act", "gold", "why the Act does not cover it", "next"])
    assert "frozen: type multi | gold 45; 47" in out
    assert out.count("Locked in the re-check") == 2
    assert "Type or gold differs from the frozen label" in out
    assert "All questions are finished." in out
    rows = read_file(recheck)
    assert [row["recheck"] for row in rows] == ["kept", "changed: 47 is about pay, the question is only about leave",
                                                "changed: the Act does not cover it"]
    assert rows[1]["gold_sections"] == "45"
    assert rows[1]["kind"] == "personal"
    assert rows[2]["type"] == "not_in_act"
    with open(frozen, "r", encoding="utf-8") as f:
        assert f.read() == frozen_before
    assert label_blind.recheck_problems(label_blind.load_rows(recheck), label_blind.load_rows(frozen)) == []


def test_recheck_problems_find_unfinished_and_inconsistent_rows(tmp_path):
    frozen = label_blind.load_rows(frozen_labour_file(tmp_path))
    rows = []
    for one in frozen:
        copy = dict(one)
        copy["recheck"] = ""
        rows.append(copy)
    rows[0]["recheck"] = "kept"
    rows[0]["gold_sections"] = "45"           # kept, but changed
    rows[1]["recheck"] = "changed: no reason to change"   # changed, but same
    rows[2]["kind"] = "general"               # locked column changed, and not re-checked
    problems = label_blind.recheck_problems(rows, frozen)
    assert "writer A line 6: marked kept, but type or gold differs from the frozen label" in problems
    assert "writer A line 9: marked changed, but type and gold equal the frozen label" in problems
    assert "writer B line 13: kind differs from the frozen label (it is locked)" in problems
    assert "writer B line 13: not re-checked yet" in problems


def test_helper_and_runner_check_use_the_same_finished_rule_and_reopen_a_bad_row(tmp_path):
    # A "single" question whose gold has two groups: the old helper called it finished, the runner's check did not
    import blind_weight_check
    rows = [{"writer": "A", "line": "4", "question": "Made-up question?", "type": "single", "kind": "general",
             "gold_sections": "45; 47", "reference_answer": "Made-up answer."},
            {"writer": "B", "line": "2", "question": "Made-up question two?", "type": "single", "kind": "general",
             "gold_sections": "45", "reference_answer": "Made-up answer."}]
    path = make_file(tmp_path, rows)
    sections, by_key = label_blind.load_law("labour")
    for row in read_file(path):
        assert label_blind.is_finished(row, by_key, "labour") == (blind_weight_check.check_labels([row], by_key, "labour") == [])
    assert blind_weight_check.check_labels(read_file(path), by_key, "labour") == ["writer A line 4: single but the gold has 2 groups"]
    # the helper opens that row instead of saying everything is finished, and says why
    out = drive_labour(path, ["type multi", "next", "quit"])
    assert "1 of 2 finished" in out
    assert "Not finished: single but the gold has 2 groups" in out
    assert "All questions are finished" in out
    assert blind_weight_check.check_labels(read_file(path), by_key, "labour") == []


def test_go_jumps_to_a_row_by_writer_and_line(tmp_path):
    path = make_file(tmp_path, SAMPLE)
    out = drive(path, ["go B 13", "kind general", "go a:9", "kind opinion", "go Z 1", "quit"])
    rows = read_file(path)
    assert rows[2]["kind"] == "general" and rows[1]["kind"] == "opinion" and rows[0]["kind"] == ""
    assert "No question with that writer and line" in out
    assert label_blind.find_row(rows, "B 13") == 2 and label_blind.find_row(rows, "B") is None
