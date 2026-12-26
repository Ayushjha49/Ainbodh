# Tests for the hidden relabel in label_faithfulness.py: no answers or models needed.

import csv

import config
import label_faithfulness as labelling


def write_labels(folder, labeller, labels):
    with open(folder / ("faithfulness_labels_" + labeller + ".csv"), "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "type", "label", "note"])
        writer.writeheader()
        for qid in labels:
            writer.writerow({"id": qid, "type": "single", "label": labels[qid], "note": ""})


def test_hidden_order_has_both_runs_of_every_changed_question_only(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "EVAL_DIR", str(tmp_path))
    write_labels(tmp_path, "before", {"1": "Partly correct", "2": "Partly correct", "3": "Correct & supported"})
    write_labels(tmp_path, "after", {"1": "Partly correct", "2": "Correct & supported", "3": "Partly correct"})
    questions = [{"id": "1"}, {"id": "2"}, {"id": "3"}]
    order = labelling.make_hidden_order(questions, "run_before", "run_after", "before", "after")
    # Questions 2 and 3 changed: 4 answers, each question once per run
    assert sorted(order) == ["H01", "H02", "H03", "H04"]
    pairs = []
    for name in order:
        pairs.append((order[name]["id"], order[name]["run"]))
    assert sorted(pairs) == [("2", "run_after"), ("2", "run_before"), ("3", "run_after"), ("3", "run_before")]
    # Names say nothing about the run, and the order is the same every time (fixed seed)
    again = labelling.make_hidden_order(questions, "run_before", "run_after", "before", "after")
    assert order == again


def test_pairs_order_has_both_runs_of_the_given_ids_only():
    questions = [{"id": "1"}, {"id": "2"}, {"id": "3"}]
    order = labelling.make_pairs_order(questions, "base", "new", ["3", "1"])
    pairs = sorted((order[name]["id"], order[name]["run"]) for name in order)
    assert pairs == [("1", "base"), ("1", "new"), ("3", "base"), ("3", "new")]
    assert order == labelling.make_pairs_order(questions, "base", "new", ["3", "1"])


def test_pairs_order_refuses_unknown_ids():
    try:
        labelling.make_pairs_order([{"id": "1"}], "base", "new", ["1", "99"])
        assert False, "should have refused"
    except SystemExit as error:
        assert "99" in str(error)


def test_reveal_says_which_answers_got_worse(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(config, "EVAL_DIR", str(tmp_path))
    order = labelling.make_pairs_order([{"id": "1"}, {"id": "2"}, {"id": "3"}], "base", "new", ["1", "2", "3"])
    with open(labelling.hidden_order_path("tester"), "w", encoding="utf-8") as f:
        import json
        json.dump(order, f)
    # 1: correct -> partly (worse) | 2: wrong refusal -> correct (better) | 3: partly -> partly (same)
    wanted = {("1", "base"): "Correct & supported", ("1", "new"): "Partly correct",
              ("2", "base"): "Wrong refusal", ("2", "new"): "Correct & supported",
              ("3", "base"): "Partly correct", ("3", "new"): "Partly correct"}
    labels = {}
    for name in order:
        labels[name] = wanted[(order[name]["id"], order[name]["run"])]
    write_labels(tmp_path, "tester", labels)
    labelling.reveal_mode("tester")
    printed = capsys.readouterr().out
    assert "Better: ['2'] | worse: ['1']" in printed
    assert "Hidden label = open label" not in printed


def test_label_rank_puts_harmful_below_a_wrong_refusal():
    rank = labelling.LABEL_RANK
    assert rank["Correct & supported"] > rank["Partly correct"] > rank["Wrong refusal"] > rank["Wrong"]
    for label in labelling.LABELS.values():
        assert label in rank
