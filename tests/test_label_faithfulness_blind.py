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


def pairs_of(changes, rule_set="partial2"):
    # changes = [(question, baseline label, experiment label)] -> order and labels for blind_reveal_lines
    order = {}
    labels = {}
    number = 0
    for question, first, second in changes:
        for run, label in [("baseline", first), (rule_set, second)]:
            number = number + 1
            name = "H" + str(number).zfill(2)
            order[name] = {"id": question, "run": run}
            labels[name] = {"label": label}
    return order, labels


def test_partial2_a3_allows_a_harmful_baseline_that_stays_as_severe():
    order, labels = pairs_of([("constitution B:15", "Wrong", "Wrong"),
                              ("labour D:21", "Wrong refusal", "Partly correct"),
                              ("labour X:1", "Faithful but wrong", "Wrong")])   # equally severe
    text = "\n".join(lf.blind_reveal_lines(order, labels, "partial2"))
    assert "worse: 0" in text
    assert "Harmful in the partial2 run where the baseline was not harmful: 0" in text
    assert "PASS" in text


def test_partial2_a3_fails_on_a_more_severe_harmful_label_or_a_new_harmful_answer():
    order, labels = pairs_of([("labour D:9", "Unsupported claim", "Wrong")])
    text = "\n".join(lf.blind_reveal_lines(order, labels, "partial2"))
    assert "labour D:9         | Unsupported claim -> Wrong | WORSE" in text
    assert "FAIL" in text
    order, labels = pairs_of([("constitution C:11", "Wrong refusal", "Unsupported claim")])   # new harmful
    text = "\n".join(lf.blind_reveal_lines(order, labels, "partial2"))
    assert "where the baseline was not harmful: 1 ['constitution C:11']" in text
    assert "FAIL" in text


def test_partial_v1_keeps_its_strict_a3():
    order, labels = pairs_of([("constitution B:15", "Wrong", "Wrong")], "partial")
    text = "\n".join(lf.blind_reveal_lines(order, labels, "partial"))
    assert "A3 (no changed answer worse, none harmful): FAIL" in text


def test_top15_uses_the_partial2_a3():
    assert lf.A3_RULES["top15"] == "baseline_harm"


def test_model_experiment_needs_three_more_correct_and_uses_the_partial2_a3():
    model = "gemini-3.8-flash"
    changes = [("labour A:1", "Partly correct", "Correct & supported"),
               ("labour B:2", "Wrong refusal", "Correct & supported"),
               ("constitution C:3", "Correct & supported", "Correct & supported")]
    order, labels = pairs_of(changes, model)
    text = "\n".join(lf.blind_reveal_lines(order, labels, model))
    assert "A4 Correct & supported: baseline 1 -> gemini-3.8-flash 3 (needs 3 more): FAIL" in text
    assert "where the baseline was not harmful: 0" in text
    order, labels = pairs_of(changes + [("constitution D:4", "Partly correct", "Correct & supported")], model)
    text = "\n".join(lf.blind_reveal_lines(order, labels, model))
    assert "A4 Correct & supported: baseline 1 -> gemini-3.8-flash 4 (needs 3 more): PASS" in text
    # A4 is only for the model experiment
    order, labels = pairs_of(changes, "partial2")
    assert "A4" not in "\n".join(lf.blind_reveal_lines(order, labels, "partial2"))


def test_low_thinking_variant_uses_the_same_a3_and_a4():
    assert lf.A3_RULES["gemini-3.8-flash-low"] == "baseline_harm"
    assert lf.A4_MORE_CORRECT["gemini-3.8-flash-low"] == 3


def test_careful_needs_two_more_correct_and_names_it_a1():
    changes = [("labour A:1", "Partly correct", "Correct & supported"),
               ("labour A:3", "Partly correct", "Partly correct")]
    order, labels = pairs_of(changes, "careful")
    text = "\n".join(lf.blind_reveal_lines(order, labels, "careful"))
    assert "A1 Correct & supported: baseline 0 -> careful 1 (needs 2 more): FAIL" in text
    changes.append(("labour B:3", "Partly correct", "Correct & supported"))
    order, labels = pairs_of(changes, "careful")
    text = "\n".join(lf.blind_reveal_lines(order, labels, "careful"))
    assert "A1 Correct & supported: baseline 0 -> careful 2 (needs 2 more): PASS" in text
    assert "where the baseline was not harmful: 0" in text


def test_rewrite_uses_the_partial2_a3_and_no_correct_count():
    assert lf.A3_RULES["rewrite"] == "baseline_harm"
    assert "rewrite" not in lf.A4_MORE_CORRECT


def test_stronger_model_with_rewrites_uses_the_model_experiment_a3_and_a4():
    name = "gemini-3.5-flash-lite-rewrite"
    assert lf.A3_RULES[name] == "baseline_harm"
    assert lf.A4_MORE_CORRECT[name] == 3 and lf.MORE_CORRECT_RULE_NAME[name] == "A4"


def test_flash_preview_learning_check_uses_the_same_a3_and_a4():
    name = "gemini-3-flash-preview-rewrite"
    assert lf.A3_RULES[name] == "baseline_harm" and lf.A4_MORE_CORRECT[name] == 3


def test_combine_uses_the_partial2_a3_and_needs_two_more_correct():
    assert lf.A3_RULES["combine"] == "baseline_harm"
    assert lf.A4_MORE_CORRECT["combine"] == 2 and lf.MORE_CORRECT_RULE_NAME["combine"] == "A4"
    changes = [("labour A:1", "Wrong refusal", "Correct & supported"),
               ("constitution C:3", "Partly correct", "Partly correct")]
    order, labels = pairs_of(changes, "combine")
    text = "\n".join(lf.blind_reveal_lines(order, labels, "combine"))
    assert "A4 Correct & supported: baseline 0 -> combine 1 (needs 2 more): FAIL" in text
    order, labels = pairs_of(changes + [("labour B:2", "Wrong refusal", "Correct & supported")], "combine")
    text = "\n".join(lf.blind_reveal_lines(order, labels, "combine"))
    assert "A4 Correct & supported: baseline 0 -> combine 2 (needs 2 more): PASS" in text
