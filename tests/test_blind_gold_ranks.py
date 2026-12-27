# Tests for src/blind_gold_ranks.py with a MADE-UP saved answer (never the blind questions).

import blind_gold_ranks as ranks

REFUSAL = ("The provided sections of the Labour Act do not answer this question.\n\n"
           "The nearest sections discuss leave [Section 43].")


def test_ranks_and_outcome_are_numbers_only():
    item = {"question": "Made-up question?", "answer": REFUSAL, "type": "multi", "kind": "personal",
            "gold": "45; 47|48", "retrieved": ["43", "45", "2"]}
    lines = ranks.gold_rank_lines("B:2", item, ["43", "2", "45", "47"], ["45", "43"], ["43", "45", "2", "47"])
    assert lines[0] == "B:2 | multi, personal | gold sent: part | REFUSED | sections cited in the answer: 43"
    assert lines[1] == "    Section 45   | fast   3 | rerank   1 | fused   2 | in the 10 sent: yes"
    assert lines[2] == "    Section 47   | fast   4 | rerank   - | fused   4 | in the 10 sent: no"
    assert lines[3] == "    Section 48   | fast   - | rerank   - | fused   - | in the 10 sent: no"
    assert "Made-up" not in "\n".join(lines)
    assert "nearest" not in "\n".join(lines)


def test_rank_of():
    assert ranks.rank_of("5", ["3", "5"]) == 2
    assert ranks.rank_of("9", ["3", "5"]) is None


def test_gold_sent_all_part_none_with_alternatives():
    assert ranks.gold_sent("45; 47|48", ["45", "48"]) == "all"
    assert ranks.gold_sent("45; 47|48", ["45"]) == "part"
    assert ranks.gold_sent("45; 47|48", ["2"]) == "none"


def test_a_question_without_a_gemini_run_shows_no_outcome():
    item = {"type": "single", "kind": "opinion", "gold": "27", "retrieved": ["27"]}
    lines = ranks.gold_rank_lines("A:6", item, ["27"], ["27"], ["27"], "constitution")
    assert lines[0] == "A:6 | single, opinion | gold sent: all | no Gemini run"
    assert lines[1] == "    Article 27   | fast   1 | rerank   1 | fused   1 | in the 10 sent: yes"
