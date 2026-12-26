# Tests for retrieval.py on toy data. No models are downloaded:
# a fake embedding model and a fake reranker stand in for the real ones.

import numpy as np

from retrieval import fuse_hit_lists, rrf_fuse, sections_in_order, Retriever


def test_rrf_worked_example_from_the_log():
    # Section B: rank 5 in list 1, rank 1 in list 2 -> 1/65 + 1/61 = 0.0318
    # Section A: rank 1 in list 1, rank 20 in list 2 -> 1/61 + 1/80 = 0.0289
    list_1 = ["A", "x2", "x3", "x4", "B"]
    list_2 = ["B"] + ["y" + str(i) for i in range(2, 20)] + ["A"]
    fused = dict(rrf_fuse([list_1, list_2]))
    assert round(fused["B"], 4) == 0.0318
    assert round(fused["A"], 4) == 0.0289
    assert rrf_fuse([list_1, list_2])[0][0] == "B"


def test_rrf_missing_from_one_list_gets_nothing_from_it():
    # Check question 1: A is rank 1 but only in list 1 -> 1/61 = 0.0164
    # B is rank 8 and rank 6 -> 1/68 + 1/66 = 0.0299, so B wins
    list_1 = ["A", "c", "d", "e", "f", "g", "h", "B"]
    list_2 = ["c", "d", "e", "f", "g", "B"]
    fused = dict(rrf_fuse([list_1, list_2]))
    assert round(fused["A"], 4) == 0.0164
    assert round(fused["B"], 4) == 0.0299


def test_rrf_tie_keeps_first_seen_order():
    # X: rank 1 and rank 2. Y: rank 2 and rank 1. Same score -> X (seen first) stays first
    fused = rrf_fuse([["X", "Y"], ["Y", "X"]])
    assert fused[0][1] == fused[1][1]
    assert fused[0][0] == "X"


def test_rrf_weight_counts_the_second_list_more():
    # Weight 2 on list 2. A: rank 1 and rank 10 -> 1/61 + 2/70 = 0.0450
    # B: rank 10 and rank 1 -> 1/70 + 2/61 = 0.0471, so B now wins (with weight 1 they tie)
    list_1 = ["A"] + ["x" + str(i) for i in range(2, 10)] + ["B"]
    list_2 = ["B"] + ["y" + str(i) for i in range(2, 10)] + ["A"]
    fused = dict(rrf_fuse([list_1, list_2], weights=[1.0, 2.0]))
    assert round(fused["A"], 4) == 0.0450
    assert round(fused["B"], 4) == 0.0471
    assert rrf_fuse([list_1, list_2], weights=[1.0, 2.0])[0][0] == "B"
    assert rrf_fuse([list_1, list_2])[0][0] == "A"


def test_rerank_weight_is_one_for_every_filter():
    # Constitution 2 failed its blind check (log Step 45)
    import config
    assert config.RERANK_WEIGHT["labour"] == 1.0
    assert config.RERANK_WEIGHT["all"] == 1.0
    assert config.RERANK_WEIGHT["constitution"] == 1.0
    assert sorted(config.RERANK_WEIGHT) == sorted(config.ACT_FILTERS)


def test_sections_in_order_keeps_each_section_once():
    pieces = [{"section_no": "5"}, {"section_no": "7"}, {"section_no": "5"}, {"section_no": "9"}]
    assert sections_in_order([2, 0, 1, 3], pieces) == ["5", "7", "9"]


# ---------- A tiny fake corpus ----------
# 5 pieces from 3 sections. Fake vectors are 2-dimensional.
PIECES = [
    {"section_no": "1", "text_for_embedding": "one-a"},
    {"section_no": "1", "text_for_embedding": "one-b"},
    {"section_no": "2", "text_for_embedding": "two-a"},
    {"section_no": "3", "text_for_embedding": "three-a"},
    {"section_no": "3", "text_for_embedding": "three-b"},
]
VECTORS = np.array([[0.9, 0.0], [0.8, 0.0], [0.7, 0.0], [0.6, 0.0], [0.5, 0.0]])


class FakeEmbedModel:
    def encode(self, text, normalize_embeddings=True):
        return np.array([1.0, 0.0])   # fast scores = 0.9, 0.8, 0.7, 0.6, 0.5


class FakeReranker:
    # Likes section 3 best, then section 2, then section 1
    def predict(self, pairs):
        liking = {"three-b": 5.0, "three-a": 4.0, "two-a": 3.0, "one-b": 2.0, "one-a": 1.0}
        scores = []
        for question, text in pairs:
            scores.append(liking[text])
        return np.array(scores)


def make_retriever():
    return Retriever(PIECES, VECTORS, FakeEmbedModel(), FakeReranker())


def test_pieces_mode_allows_repeats():
    result = make_retriever().search("q", "pieces", top_k=3)
    sections = [hit["section_no"] for hit in result["hits"]]
    assert sections == ["1", "1", "2"]
    assert result["best_dense_score"] == 0.9


def test_dense_mode_one_per_section():
    result = make_retriever().search("q", "dense", top_k=3)
    assert [hit["section_no"] for hit in result["hits"]] == ["1", "2", "3"]
    # The best piece of section 3 is "three-a" (0.6 beats 0.5)
    assert result["hits"][2]["piece"]["text_for_embedding"] == "three-a"


def test_rerank_mode_uses_reranker_order():
    result = make_retriever().search("q", "rerank", top_k=3)
    assert [hit["section_no"] for hit in result["hits"]] == ["3", "2", "1"]


def test_rrf_mode_by_hand():
    # Fast list: 1, 2, 3.  Reranker list: 3, 2, 1.
    # Section 1: 1/61 + 1/63.  Section 2: 1/62 + 1/62.  Section 3: 1/63 + 1/61.
    # 1 and 3 tie (0.032267), 2 is a hair lower (0.032258). On the tie, 1 was seen first.
    result = make_retriever().search("q", "rrf", top_k=3)
    assert result["all_sections"] == ["1", "3", "2"]
    # The piece sent for each section is its best FAST-search piece
    assert result["hits"][1]["piece"]["text_for_embedding"] == "three-a"


# ---------- Several queries (Stage 4.3) ----------

def test_search_returns_the_reranker_candidate_sections():
    result = make_retriever().search("q", "rrf", top_k=2)
    assert result["candidate_sections"] == ["1", "2", "3"]


def hit(key):
    return {"key": key, "section_no": key, "piece": {"section_no": key, "from": "list"}, "score": 0.0}


def test_fuse_hit_lists_by_hand():
    # Question ranks A, B, C; rewrite ranks C, D.
    # A: 1/61 = 0.0164 | B: 1/62 = 0.0161 | C: 1/63 + 1/61 = 0.0323 | D: 1/62 = 0.0161
    # B and D tie; B was seen first, so B stays in front
    hits, all_sections = fuse_hit_lists([[hit("A"), hit("B"), hit("C")], [hit("C"), hit("D")]], top_k=2)
    assert all_sections == ["C", "A", "B", "D"]
    assert [h["key"] for h in hits] == ["C", "A"]
    assert round(hits[0]["score"], 4) == 0.0323


def test_fuse_hit_lists_keeps_the_first_lists_piece():
    first = {"key": "C", "section_no": "C", "piece": {"from": "question"}, "score": 0.0}
    second = {"key": "C", "section_no": "C", "piece": {"from": "rewrite"}, "score": 0.0}
    hits, all_sections = fuse_hit_lists([[first], [second]])
    assert hits[0]["piece"] == {"from": "question"}


class TwoWayEmbedModel:
    # "question" looks along the first axis, "rewrite" along the second
    def encode(self, text, normalize_embeddings=True):
        if text.endswith("rewrite"):
            return np.array([0.0, 1.0])
        return np.array([1.0, 0.0])


def make_two_way_retriever():
    # The question finds section 1 first; the rewrite finds section 3 first.
    vectors = np.array([[0.9, 0.1], [0.8, 0.1], [0.5, 0.5], [0.1, 0.9], [0.1, 0.8]])
    return Retriever(PIECES, vectors, TwoWayEmbedModel(), FakeReranker())


def test_search_many_with_one_query_equals_the_plain_search():
    retriever = make_two_way_retriever()
    plain = retriever.search("question", "rrf", top_k=3)
    many = retriever.search_many(["question"], top_k=3)
    assert [h["key"] for h in many["hits"]] == [h["key"] for h in plain["hits"]]
    assert many["all_sections"] == plain["all_sections"]


def test_search_many_fuses_and_skips_empty_and_repeated_queries():
    retriever = make_two_way_retriever()
    result = retriever.search_many(["question", "", "question", "rewrite"], top_k=3)
    queries = [one["query"] for one in result["per_query"]]
    assert queries == ["question", "rewrite"]
    question_only = retriever.search("question", "rrf", top_k=3)["all_sections"]
    rewrite_only = retriever.search("rewrite", "rrf", top_k=3)["all_sections"]
    expected = [section for section, score in rrf_fuse([question_only, rewrite_only])]
    assert result["all_sections"] == expected
