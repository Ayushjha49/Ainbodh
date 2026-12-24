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
