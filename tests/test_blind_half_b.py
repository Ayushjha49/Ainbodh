import csv
import os

import blind_half_a
import blind_half_b
import label_blind
import label_faithfulness as lf

REFUSAL = "The provided sections of the Labour Act do not answer this question."


def write_split(path):
    rows = [{"writer": "A", "line": "1", "half": "A", "question": "Made-up half A question?"},
            {"writer": "A", "line": "2", "half": "B", "question": "Made-up half B question one?"},
            {"writer": "C", "line": "7", "half": "B", "question": "Made-up half B question two?"}]
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["writer", "line", "half", "question"])
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def test_half_b_file_takes_only_half_b_rows_with_empty_labels_and_is_made_once(tmp_path):
    split = str(tmp_path / "split.csv")
    labels = str(tmp_path / "labels.csv")
    write_split(split)
    assert label_blind.make_half_b_file(split, labels) == 2
    rows = label_blind.load_rows(labels)
    assert [(row["writer"], row["line"]) for row in rows] == [("A", "2"), ("C", "7")]
    for row in rows:
        assert row["type"] == "" and row["gold_sections"] == "" and row["reference_answer"] == "" and row["kind"] == ""
    # a second call never overwrites the labels
    rows[0]["type"] = "single"
    label_blind.save_rows(labels, rows)
    assert label_blind.make_half_b_file(split, labels) == 0
    assert label_blind.load_rows(labels)[0]["type"] == "single"


def fake_git(answers):
    # answers: {first argument(s) joined: output}
    def git_output(arguments):
        return answers.get(" ".join(arguments[:2]), "")
    return git_output


def test_run_needs_the_frozen_tag_and_no_change_in_src_or_data():
    assert "no git tag" in blind_half_b.frozen_problems(fake_git({}))[0].lower()
    tagged = {"tag --list": "final-system"}
    assert blind_half_b.frozen_problems(fake_git(tagged)) == []
    changed = dict(tagged)
    changed["diff --name-only"] = "src/retrieval.py"
    assert "differ from the tag" in blind_half_b.frozen_problems(fake_git(changed))[0]
    dirty = dict(tagged)
    dirty["status --porcelain"] = " M data/x.json"
    assert "uncommitted" in blind_half_b.frozen_problems(fake_git(dirty))[0]


def rows_and_answers():
    rows = [{"writer": "A", "line": "2", "question": "Made-up?", "type": "single", "kind": "general",
             "gold_sections": "45", "reference_answer": "x", "notes": ""},
            {"writer": "C", "line": "7", "question": "Made-up 2?", "type": "single", "kind": "general",
             "gold_sections": "29", "reference_answer": "y", "notes": ""}]
    answers = {}
    for row in rows:
        answers[blind_half_a.row_key(row)] = {"answer": REFUSAL, "type": "single", "gold": row["gold_sections"],
                                              "kind": "general", "retrieved": ["45"], "act_filter": "labour"}
    return rows, answers


def test_scores_wait_for_a_complete_committed_faithfulness_file(tmp_path):
    rows, answers = rows_and_answers()
    path = str(tmp_path / "faith.csv")
    clean = fake_git({})
    assert "not complete" in blind_half_b.faithfulness_problems(rows, {}, path, clean)[0]
    lf.save_labels("ayush", {"A:2": {"id": "A:2", "type": "single", "label": "Wrong refusal", "note": ""}}, ["A:2", "C:7"], path)
    problems = blind_half_b.faithfulness_problems(rows, answers, path, clean)
    assert "No faithfulness label for writer C line 7" in problems
    lf.save_labels("ayush", {"A:2": {"id": "A:2", "type": "single", "label": "Wrong refusal", "note": ""},
                             "C:7": {"id": "C:7", "type": "single", "label": "Wrong refusal", "note": ""}}, ["A:2", "C:7"], path)
    uncommitted = fake_git({"status --porcelain": "?? " + path})
    assert "Commit" in blind_half_b.faithfulness_problems(rows, answers, path, uncommitted)[0]
    assert blind_half_b.faithfulness_problems(rows, answers, path, clean) == []


def test_score_shows_no_number_before_the_labels_are_ready(monkeypatch, tmp_path, capsys):
    rows, answers = rows_and_answers()
    answers_path = str(tmp_path / "answers.json")
    blind_half_a.save_answers(answers_path, answers)
    monkeypatch.setattr(blind_half_b, "ANSWERS_PATH", answers_path)
    monkeypatch.setattr(blind_half_b, "faithfulness_path", lambda labeller="ayush": str(tmp_path / "none.csv"))
    try:
        blind_half_b.score_mode(rows)
        assert False, "should have stopped"
    except SystemExit as stop:
        assert stop.code == 1
    out = capsys.readouterr().out
    assert "No scores yet" in out
    assert "Gold in pile" not in out and "cited" not in out and "Made-up" not in out


def test_half_b_labelling_order_is_shuffled_fixed_and_complete_and_shows_no_summary(tmp_path, capsys):
    rows, answers = rows_and_answers()
    first = [row["id"] for row, item in lf.half_b_items(rows, answers)]
    second = [row["id"] for row, item in lf.half_b_items(rows, answers)]
    assert first == second and sorted(first) == ["A:2", "C:7"]
    path = str(tmp_path / "faith.csv")
    # both answers are clean refusals, so both are labelled by code; no counts are printed
    lf.blind_mode("ayush", lf.half_b_items(rows, answers), path, ask=lambda prompt: "q", show_summary=False)
    out = capsys.readouterr().out
    assert "All labelled. Commit the file" in out
    assert "Harmful (unsupported" not in out


def test_run_refuses_unfinished_labels(monkeypatch, tmp_path):
    rows, answers = rows_and_answers()
    rows[1]["gold_sections"] = ""
    try:
        blind_half_b.run_mode(rows, {})
        assert False, "should have stopped"
    except SystemExit as stop:
        assert "Finish the Half B labels first" in str(stop)
