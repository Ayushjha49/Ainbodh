# Tests for the "All" gold (gold_all column), per-Act reranker candidates and latency without waits.
# Toy data only, no models.

import numpy as np

import corpus
import metrics
from retrieval import pick_candidates


# ---------- The "All" gold ----------

def test_empty_gold_all_uses_the_strict_gold():
    row = {"gold_sections": "29;31", "gold_all": ""}
    assert corpus.gold_groups_all(row, "labour") == [["labour:29"], ["labour:31"]]


def test_gold_all_alternatives_and_groups():
    row = {"gold_sections": "34;17", "gold_all": "constitution:34|labour:8;constitution:17"}
    assert corpus.gold_groups_all(row, "constitution") == [["constitution:34", "labour:8"], ["constitution:17"]]


def test_not_in_act_row_answered_by_the_other_act():
    row = {"gold_sections": "", "gold_all": "labour:31"}
    assert corpus.gold_groups_all(row, "constitution") == [["labour:31"]]
    row = {"gold_sections": "", "gold_all": ""}
    assert corpus.gold_groups_all(row, "constitution") == []


def test_old_rows_without_the_column():
    row = {"gold_sections": "5"}
    assert corpus.gold_groups_all(row, "labour") == [["labour:5"]]


def test_any_key_of_a_group_counts():
    groups = [["constitution:39", "labour:5"]]
    assert metrics.group_recall_at_k(groups, ["labour:12", "labour:5"], 10) == 1.0
    assert metrics.group_reciprocal_rank(groups, ["labour:12", "labour:5"]) == 0.5
    assert metrics.group_recall_at_k(groups, ["labour:12"], 10) == 0.0


def test_group_recall_for_two_groups():
    groups = [["constitution:34", "labour:8"], ["constitution:17"]]
    assert metrics.group_recall_at_k(groups, ["labour:8", "constitution:20"], 10) == 0.5


def test_score_answer_groups():
    item = {"answer": "Yes [Labour Act, Section 7].", "act_filter": "all",
            "retrieved": ["labour:7", "constitution:18"]}
    score = metrics.score_answer_groups(item, [["labour:7", "constitution:18"]])
    assert score["cited"] == 1.0 and score["pile"] == 1.0 and score["refused"] is False
    refusal = {"answer": "The provided sections of the Labour Act and the Constitution do not answer this question.",
               "act_filter": "all", "retrieved": []}
    assert metrics.score_answer_groups(refusal, [])["type"] == "not_in_act"
    assert metrics.score_answer_groups(refusal, [])["refused"] is True


# ---------- Per-Act reranker candidates ----------

def toy_pieces():
    # Fast-search order below: 4 Labour pieces first, then 2 Constitution pieces
    acts = ["labour", "labour", "labour", "labour", "constitution", "constitution"]
    pieces = []
    for act_id in acts:
        pieces.append({"act_id": act_id})
    return pieces


def test_without_per_act_one_act_can_fill_every_place():
    order = np.array([0, 1, 2, 3, 4, 5])
    assert list(pick_candidates(order, toy_pieces(), 3)) == [0, 1, 2]


def test_per_act_takes_the_top_of_each_act():
    order = np.array([0, 1, 2, 3, 4, 5])
    assert list(pick_candidates(order, toy_pieces(), 3, per_act=2)) == [0, 1, 4, 5]


def test_per_act_with_one_act_is_the_same_list():
    pieces = []
    for i in range(80):
        pieces.append({"act_id": "labour"})
    order = np.arange(80)[::-1]
    assert list(pick_candidates(order, pieces, 50, per_act=50)) == list(order[:50])


# ---------- Latency without retry waits ----------

def test_recorded_waits_are_subtracted():
    assert metrics.gemini_seconds_without_waits({"llm_seconds": 65.0, "wait_seconds": 60.0}) == 5.0


def test_old_runs_skip_calls_that_may_hide_a_wait():
    assert metrics.gemini_seconds_without_waits({"llm_seconds": 4.0}) == 4.0
    assert metrics.gemini_seconds_without_waits({"llm_seconds": 1261.0}) is None


def test_latency_counts_skipped_answers():
    items = [
        {"search_seconds": 0.1, "rerank_seconds": 2.0, "retrieve_seconds": 2.1, "llm_seconds": 3.0,
         "input_tokens": 100, "output_tokens": 10},
        {"search_seconds": 0.1, "rerank_seconds": 2.0, "retrieve_seconds": 2.1, "llm_seconds": 900.0,
         "input_tokens": 100, "output_tokens": 10},
    ]
    usage = metrics.latency_and_tokens(items)
    assert usage["skipped_for_waits"] == 1
    assert usage["seconds"]["total"]["p95"] == 5.1


def test_strict_gold_alternatives_become_one_group_under_all():
    row = {"gold_sections": "106|107", "gold_all": ""}
    assert corpus.gold_groups_all(row, "labour") == [["labour:106", "labour:107"]]
    assert corpus.gold_text_for_results("106|107", "labour", "labour") == "106|107"
    assert corpus.gold_text_for_results("29; 31", "labour", "all") == "labour:29; labour:31"
