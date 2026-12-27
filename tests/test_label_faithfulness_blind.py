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


def blind_row(writer, line, kind, gold):
    return {"writer": writer, "line": line, "question": "Made-up question?", "type": kind, "kind": "general",
            "gold_sections": gold, "reference_answer": "Made-up reference.", "notes": ""}


def answer(text, kind, gold, act):
    return {"answer": text, "type": kind, "gold": gold, "act_filter": act, "retrieved": ["45", "47", "20"]}


def test_blind_pairs_relabel_only_changed_answers_and_applies_a3(tmp_path):
    labour_rows = [blind_row("A", "1", "single", "45"), blind_row("B", "2", "single", "47")]
    constitution_rows = [blind_row("A", "6", "single", "20")]
    sources = {
        "labour": (labour_rows,
                   {"A:1": answer(REFUSAL, "single", "45", "labour"), "B:2": answer("Pay [Section 47].", "single", "47", "labour")},
                   {"A:1": answer("Leave [Section 45].", "single", "45", "labour"), "B:2": answer("Pay [Section 47].", "single", "47", "labour")}),
        "constitution": (constitution_rows,
                         {"A:6": answer("Arrest [Article 20].", "single", "20", "constitution")},
                         {"A:6": answer("Arrest [Article 20] and [Article 22].", "single", "20", "constitution")}),
    }
    paths = (str(tmp_path / "order.json"), str(tmp_path / "labels.csv"))
    order = lf.make_blind_pairs_order(sources, "partial")
    assert sorted(set(item["id"] for item in order.values())) == ["constitution A:6", "labour A:1"]   # B:2 did not change
    assert len(order) == 4
    # Label every shown answer "2" (partly correct); the baseline refusal of A:1 is labelled by code
    labels = lf.blind_pairs_mode("tester", "partial", sources=sources, paths=paths, ask=lambda prompt: "2")
    assert len(labels) == 4
    lines = lf.blind_reveal_lines(order, labels, "partial")
    text = "\n".join(lines)
    assert "labour A:1         | Wrong refusal -> Partly correct | better" in text
    assert "constitution A:6   | Partly correct -> Partly correct | same" in text
    assert "A3 (no changed answer worse, none harmful): PASS" in text


def test_blind_reveal_fails_a3_on_a_harmful_or_worse_answer():
    order = {"H01": {"id": "labour A:1", "run": "baseline"}, "H02": {"id": "labour A:1", "run": "partial"},
             "H03": {"id": "labour B:2", "run": "baseline"}, "H04": {"id": "labour B:2", "run": "partial"}}
    labels = {"H01": {"label": "Wrong refusal"}, "H02": {"label": "Wrong"},
              "H03": {"label": "Correct & supported"}, "H04": {"label": "Partly correct"}}
    text = "\n".join(lf.blind_reveal_lines(order, labels, "partial"))
    assert "worse: 2" in text
    assert "A3 (no changed answer worse, none harmful): FAIL" in text
