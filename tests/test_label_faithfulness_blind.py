# Tests for the blind mode of src/label_faithfulness.py, with MADE-UP answers (never the blind run).

import label_faithfulness as lf

REFUSAL = "The provided sections of the Labour Act do not answer this question."


def pair(key, kind, gold, answer):
    shown = {"id": key, "type": kind, "question": "Made-up question?", "gold_sections": gold,
             "reference_answer": "Made-up reference."}
    item = {"type": kind, "gold": gold, "answer": answer, "retrieved": ["45", "47"]}
    return shown, item


def test_blind_mode_labels_by_hand_and_refusals_by_code_from_the_rechecked_type(tmp_path):
    pairs = [pair("A:1", "single", "45", "Paid maternity leave [Section 45]."),
             pair("B:2", "not_in_act", "", REFUSAL),     # re-checked to not_in_act: a correct refusal
             pair("C:3", "single", "47", REFUSAL)]
    path = str(tmp_path / "labels.csv")
    choices = ["2", "misses the pay rule"]
    labels = lf.blind_mode("tester", pairs=pairs, path=path, ask=lambda prompt: choices.pop(0))
    assert labels["A:1"]["label"] == "Partly correct"
    assert labels["B:2"]["label"] == "Correct refusal"
    assert labels["C:3"]["label"] == "Wrong refusal"
    again = lf.blind_mode("tester", pairs=pairs, path=path, ask=lambda prompt: "q")   # resumes: nothing left
    assert again == labels
