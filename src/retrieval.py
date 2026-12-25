# Finding the right sections for a question.
#
# Search modes:
#   "pieces" : fast search, top k pieces (a section can appear more than once)
#   "dense"  : fast search, one piece per section, top k sections
#   "rerank" : fast search top 50 pieces, re-sorted by the reranker, top k sections
#   "rrf"    : fast search and reranker lists fused with RRF, top k sections
#
# Every mode returns the same shape:
#   {"hits": [{"key", "section_no", "piece", "score"}, ...],   the top k
#                                                      (key = "42", or "labour:42" when searching several Acts)
#    "all_sections": [...],                             the full section ranking (for the recall curve)
#    "best_dense_score": float,                        best fast-search score (any mode)
#    "candidate_sections": [...],                      sections of the 50 pieces the reranker read
#    "timings": {"search_seconds", "rerank_seconds"}}  embedding + dot product, and reranker

import time

import numpy as np

import config
import corpus

SEARCH_MODES = ["pieces", "dense", "rerank", "rrf"]


def load_embed_model():
    # Imported here, not at the top of the file, so the tests of the small
    # functions below do not have to load the heavy sentence_transformers library.
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(config.EMBED_MODEL_NAME)


def load_reranker(name=config.RERANKER_NAME):
    from sentence_transformers import CrossEncoder
    return CrossEncoder(name)


def piece_key(piece):
    # The section id used in search: "42", or "labour:42" when several Acts are searched.
    # Pieces made by hand in the tests have no "key", so the plain number is used.
    if "key" in piece:
        return piece["key"]
    return piece["section_no"]


def sections_in_order(positions, pieces):
    # Walk down a list of piece positions and keep each section once, in order
    sections = []
    for position in positions:
        section = piece_key(pieces[position])
        if section not in sections:
            sections.append(section)
    return sections


def rrf_fuse(ranked_lists, constant=config.RRF_CONSTANT, weights=None):
    # Each section gets weight / (constant + rank) from every list it appears in (weight 1 by default).
    # Returns [(section, score), ...], highest score first.
    # On a tie, the section seen first (first list first) stays in front.
    if weights is None:
        weights = [1.0] * len(ranked_lists)
    fused_score = {}
    for list_index in range(len(ranked_lists)):
        ranked = ranked_lists[list_index]
        weight = weights[list_index]
        for rank_index in range(len(ranked)):
            section = ranked[rank_index]
            if section not in fused_score:
                fused_score[section] = 0.0
            fused_score[section] = fused_score[section] + weight / (constant + rank_index + 1)

    fused_sections = sorted(fused_score, key=fused_score.get, reverse=True)
    result = []
    for section in fused_sections:
        result.append((section, fused_score[section]))
    return result


def pick_candidates(order, pieces, total, per_act=None):
    # The pieces the reranker will read, in fast-search order.
    # per_act None: the first `total` pieces, whatever Act they come from.
    # per_act N:    the first N pieces of EACH Act, so one Act cannot fill every place
    #               (under "All", Labour pieces pushed Article 39 from rank 1 to 56).
    # With only one Act and N = total, both ways give the same list.
    if per_act is None:
        return order[:total]
    taken_per_act = {}
    candidates = []
    for position in order:
        act_id = pieces[position].get("act_id", "")
        if taken_per_act.get(act_id, 0) < per_act:
            candidates.append(position)
            taken_per_act[act_id] = taken_per_act.get(act_id, 0) + 1
    return np.array(candidates, dtype=int)


class Retriever:
    def __init__(self, pieces, vectors, embed_model, reranker=None, candidates_per_act=None, rerank_weight=1.0):
        self.pieces = pieces
        self.rerank_weight = rerank_weight   # how much the reranker's list counts in RRF
        self.vectors = vectors
        self.embed_model = embed_model
        self.reranker = reranker
        self.candidates_per_act = candidates_per_act   # None = config.RERANK_CANDIDATES in total

    def dense_scores(self, question):
        question_vector = self.embed_model.encode(config.QUERY_INSTRUCTION + question, normalize_embeddings=True)
        return self.vectors @ question_vector

    def rerank(self, question, candidate_positions):
        # The reranker reads the question and each piece together.
        # Returns the piece positions sorted by its score (best first), and those scores.
        pairs = []
        for position in candidate_positions:
            pairs.append([question, self.pieces[position]["text_for_embedding"]])
        rerank_scores = self.reranker.predict(pairs)
        order = np.argsort(rerank_scores)[::-1]
        positions = []
        scores = []
        for index in order:
            positions.append(candidate_positions[index])
            scores.append(float(rerank_scores[index]))
        return positions, scores

    def one_hit_per_section(self, positions, scores, top_k):
        # Go down the positions and keep the first (best) piece of each section
        hits = []
        sections_seen = []
        for i in range(len(positions)):
            piece = self.pieces[positions[i]]
            if piece_key(piece) in sections_seen:
                continue
            sections_seen.append(piece_key(piece))
            hits.append({"key": piece_key(piece), "section_no": piece["section_no"], "piece": piece, "score": scores[i]})
            if len(hits) == top_k:
                break
        return hits

    def search(self, question, mode, top_k=config.TOP_K):
        if mode not in SEARCH_MODES:
            raise ValueError("Unknown search mode: " + mode)
        if mode in ["rerank", "rrf"] and self.reranker is None:
            raise ValueError("Mode " + mode + " needs a reranker")

        start = time.time()
        scores = self.dense_scores(question)
        order = np.argsort(scores)[::-1]
        search_seconds = time.time() - start
        best_dense_score = float(scores[order[0]])
        rerank_seconds = 0.0

        if mode == "pieces":
            hits = []
            for position in order[:top_k]:
                piece = self.pieces[position]
                hits.append({"key": piece_key(piece), "section_no": piece["section_no"], "piece": piece,
                             "score": float(scores[position])})
            all_sections = sections_in_order(order, self.pieces)

        elif mode == "dense":
            depth_positions = order[:config.SEARCH_DEPTH]
            depth_scores = []
            for position in depth_positions:
                depth_scores.append(float(scores[position]))
            hits = self.one_hit_per_section(depth_positions, depth_scores, top_k)
            all_sections = sections_in_order(order, self.pieces)

        elif mode == "rerank":
            candidates = pick_candidates(order, self.pieces, config.RERANK_CANDIDATES, self.candidates_per_act)
            start = time.time()
            reranked_positions, rerank_scores = self.rerank(question, candidates)
            rerank_seconds = time.time() - start
            hits = self.one_hit_per_section(reranked_positions, rerank_scores, top_k)
            # Only the reranked pieces have a reranker order
            all_sections = sections_in_order(reranked_positions, self.pieces)

        else:  # rrf
            # List 1: fast search over ALL pieces, each section once.
            # Also remember each section's best piece, to return later.
            fast_sections = []
            piece_for_section = {}
            for position in order:
                section = piece_key(self.pieces[position])
                if section not in fast_sections:
                    fast_sections.append(section)
                    piece_for_section[section] = self.pieces[position]

            # List 2: reranker order of the candidate pieces (top 50), each section once
            candidates = pick_candidates(order, self.pieces, config.RERANK_CANDIDATES, self.candidates_per_act)
            start = time.time()
            reranked_positions, rerank_scores = self.rerank(question, candidates)
            rerank_seconds = time.time() - start
            rerank_sections = sections_in_order(reranked_positions, self.pieces)

            fused = rrf_fuse([fast_sections, rerank_sections], weights=[1.0, self.rerank_weight])
            hits = []
            for section, fused_score in fused[:top_k]:
                piece = piece_for_section[section]
                hits.append({"key": section, "section_no": piece["section_no"], "piece": piece, "score": fused_score})
            all_sections = []
            for section, fused_score in fused:
                all_sections.append(section)

        # The sections the reranker read (rerank, rrf), or the same depth of fast search (other modes).
        # Used by the Stage 4.3 check: did a rewrite bring the gold into the candidates at all?
        if mode in ["rerank", "rrf"]:
            candidate_sections = sections_in_order(candidates, self.pieces)
        else:
            candidate_sections = sections_in_order(order[:config.RERANK_CANDIDATES], self.pieces)

        timings = {"search_seconds": search_seconds, "rerank_seconds": rerank_seconds}
        return {"hits": hits, "all_sections": all_sections, "best_dense_score": best_dense_score,
                "candidate_sections": candidate_sections, "timings": timings}

    def search_many(self, queries, top_k=config.TOP_K):
        # Stage 4: search with several queries (the question, then its rewrites) and fuse.
        # Each query runs the normal RRF search; their full section rankings are fused with RRF
        # again (k = 60, equal weights). See fuse_hit_lists.
        # Empty queries and repeats are skipped, so a failed rewrite gives the plain search.
        used_queries = []
        for query in queries:
            if query.strip() != "" and query not in used_queries:
                used_queries.append(query)
        results = []
        for query in used_queries:
            # top_k = every section, so each section in the fused top k has its best piece
            results.append(self.search(query, "rrf", top_k=len(self.pieces)))
        hit_lists = []
        for result in results:
            hit_lists.append(result["hits"])
        hits, all_sections = fuse_hit_lists(hit_lists, top_k)
        per_query = []
        search_seconds = 0.0
        rerank_seconds = 0.0
        for i in range(len(results)):
            per_query.append({
                "query": used_queries[i],
                "candidate_sections": results[i]["candidate_sections"],
                "top_sections": results[i]["all_sections"][:top_k],
            })
            search_seconds = search_seconds + results[i]["timings"]["search_seconds"]
            rerank_seconds = rerank_seconds + results[i]["timings"]["rerank_seconds"]
        return {"hits": hits, "all_sections": all_sections, "per_query": per_query,
                "best_dense_score": results[0]["best_dense_score"],
                "timings": {"search_seconds": search_seconds, "rerank_seconds": rerank_seconds}}


def fuse_hit_lists(hit_lists, top_k=config.TOP_K):
    # Several ranked hit lists (one per query) -> one ranking, by RRF with equal weights.
    # A section the first query ranks high keeps a good place even if a rewrite drifts.
    # Each section keeps the piece from the first list that has it.
    # Returns (top k hits with the fused score, the full fused section ranking).
    ranked_lists = []
    piece_for_section = {}
    section_no_for = {}
    for hit_list in hit_lists:
        ranked = []
        for hit in hit_list:
            ranked.append(hit["key"])
            if hit["key"] not in piece_for_section:
                piece_for_section[hit["key"]] = hit["piece"]
                section_no_for[hit["key"]] = hit["section_no"]
        ranked_lists.append(ranked)
    fused = rrf_fuse(ranked_lists)
    hits = []
    for section, fused_score in fused[:top_k]:
        hits.append({"key": section, "section_no": section_no_for[section],
                     "piece": piece_for_section[section], "score": fused_score})
    all_sections = []
    for section, fused_score in fused:
        all_sections.append(section)
    return hits, all_sections


def load_retriever(use_reranker, reranker_name=config.RERANKER_NAME, act_filter="labour",
                   embed_model=None, reranker=None, candidates_per_act=None):
    # Loads data and models once. Used by the eval scripts and the app.
    # Models already loaded can be passed in, so several Act filters can share them.
    pieces, vectors, section_by_key = corpus.load_act_data(act_filter)
    if embed_model is None:
        embed_model = load_embed_model()
    if use_reranker and reranker is None:
        reranker = load_reranker(reranker_name)
    if not use_reranker:
        reranker = None
    # Per-Act candidates only matter when several Acts are searched
    if len(config.ACT_FILTERS[act_filter]) == 1:
        candidates_per_act = None
    return Retriever(pieces, vectors, embed_model, reranker, candidates_per_act,
                     rerank_weight=config.RERANK_WEIGHT[act_filter])
