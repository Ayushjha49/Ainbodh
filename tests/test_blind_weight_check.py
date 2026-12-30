# Tests for src/blind_weight_check.py: the label check and the rule of 24 Dec. No models, no blind data.

import blind_weight_check as check

SECTIONS = {"17": {}, "27": {}, "106": {}, "107": {}, "Schedule 5": {}, "Preamble": {}}


def row(kind, gold, line="1"):
    return {"writer": "A", "line": line, "question": "q?", "type": kind, "kind": "general", "gold_sections": gold,
            "reference_answer": "Made-up answer.", "notes": ""}


def test_good_labels_have_no_problems():
    rows = [row("single", "27"), row("single", "106|107"), row("multi", "17; Schedule 5"), row("not_in_act", ""),
            row("single", "Preamble")]
    assert check.check_labels(rows, SECTIONS) == []


def test_unfinished_or_wrong_labels_are_reported_without_the_question():
    rows = [row("", "", "1"), row("single", "", "2"), row("not_in_act", "27", "3"), row("single", "999", "4"),
            row("single", "17; 27", "5"), row("multi", "27", "6")]
    problems = check.check_labels(rows, SECTIONS)
    assert len(problems) == 6
    for problem in problems:
        assert "q?" not in problem
    assert "writer A line 4: gold '999'" in problems[3]


def test_rule_of_24_december():
    # Confirmed only if Recall@10 is not lower AND MRR is higher
    assert check.weight_two_confirmed(0.90, 0.70, 0.90, 0.75)
    assert check.weight_two_confirmed(0.90, 0.70, 0.95, 0.71)
    assert not check.weight_two_confirmed(0.90, 0.70, 0.90, 0.70)   # MRR equal
    assert not check.weight_two_confirmed(0.90, 0.70, 0.87, 0.80)   # Recall@10 lower


def test_a_missing_kind_is_a_problem():
    one = row("single", "27")
    one["kind"] = ""
    del_kind = row("single", "27", "2")
    del del_kind["kind"]
    problems = check.check_labels([one, del_kind], SECTIONS)
    assert len(problems) == 2
    assert "writer A line 1: kind is ''" in problems[0]


def test_per_kind_table():
    answerable = [row("single", "27", "1"), row("single", "17", "2"), row("multi", "17; 27", "3")]
    answerable[1]["kind"] = "personal"
    answerable[2]["kind"] = "personal"
    lines = check.per_kind_retrieval_lines(answerable, [(1.0, 1.0), (0.0, 0.0), (0.5, 0.5)])
    assert lines[2] == "| general | 1 | 1.000 | 1.000 |"
    assert lines[3] == "| personal | 2 | 0.250 | 0.250 |"
    assert len(lines) == 4   # kinds with no question are left out


def test_a_missing_reference_answer_is_a_problem_as_in_the_labelling_helper():
    one = row("single", "27")
    one["reference_answer"] = ""
    assert check.check_labels([one], SECTIONS) == ["writer A line 1: no reference answer"]

