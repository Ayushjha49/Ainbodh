# Where did the gold sections rank, for the blind Labour Half A questions? (free: retrieval only, no Gemini)
#
# Usage:
#   python src/blind_gold_ranks.py          the wrongly refused questions of the saved Half A run
#   python src/blind_gold_ranks.py all      every Half A question
#
# For each gold section it prints three ranks (each section counted once):
#   fast    = rank in the fast search over all pieces
#   rerank  = rank in the reranker's order of the 50 candidate pieces ("-" = not a candidate)
#   fused   = rank after RRF of the two lists; 1-10 means it was among the 10 sections sent
# and whether it was in the 10 sections of the saved run. This separates a search miss
# (gold never reached the 10) from a refusal with the gold present.
#
# Analysis only, after the one run: it never changes the system, never calls Gemini,
# and prints only writer, line, section numbers and ranks: never a question or an answer.
# Half B is never read.

import sys

import blind_half_a
import config
import corpus
import metrics


def rank_of(section, ranked):
    # 1-based rank of a section in a list, or None if it is not there
    for i in range(len(ranked)):
        if ranked[i] == section:
            return i + 1
    return None


def show_rank(rank):
    if rank is None:
        return "-"
    return str(rank)


def gold_rank_lines(key, item, fast_sections, rerank_sections, fused_sections):
    # Lines for one question: one per gold section. Numbers only.
    lines = []
    refused = metrics.is_clean_refusal(item["answer"])
    cited = sorted(metrics.cited_units(item["answer"], "labour"))
    outcome = "answered"
    if refused:
        outcome = "REFUSED"
    lines.append(key + " | " + item["type"] + ", " + item["kind"] + " | " + outcome
                 + " | sections cited in the answer: " + (", ".join(cited) or "none"))
    for group in metrics.gold_groups(item["gold"]):
        for section in group:
            in_saved = "yes" if section in item["retrieved"] else "no"
            lines.append("    Section " + section.ljust(4)
                         + " | fast " + show_rank(rank_of(section, fast_sections)).rjust(3)
                         + " | rerank " + show_rank(rank_of(section, rerank_sections)).rjust(3)
                         + " | fused " + show_rank(rank_of(section, fused_sections)).rjust(3)
                         + " | in the 10 sent: " + in_saved)
    return lines


def main(arguments):
    if len(arguments) > 1 or (len(arguments) == 1 and arguments[0] != "all"):
        raise SystemExit("Usage: python src/blind_gold_ranks.py [all]")
    rows = blind_half_a.load_labels(blind_half_a.LABELS_PATH)
    answers = blind_half_a.load_answers(blind_half_a.ANSWERS_PATH)
    if len(answers) != len(rows):
        raise SystemExit("The Half A run is not complete: " + str(len(answers)) + " of " + str(len(rows)) + " answers.")

    chosen = []
    for row in rows:
        key = blind_half_a.row_key(row)
        item = answers[key]
        if item["type"] == "not_in_act":
            continue
        if len(arguments) == 1 or metrics.is_clean_refusal(item["answer"]):
            chosen.append((row, key, item))
    print("Questions shown:", len(chosen))

    import retrieval
    retriever = retrieval.load_retriever(True, act_filter="labour")
    all_sections = len(retriever.pieces)
    rebuilt_differs = []
    for row, key, item in chosen:
        fast = retriever.search(row["question"], "dense", top_k=all_sections)["all_sections"]
        rerank = retriever.search(row["question"], "rerank", top_k=all_sections)["all_sections"]
        fused_result = retriever.search(row["question"], "rrf", top_k=config.TOP_K)
        fused = fused_result["all_sections"]
        top_ten = []
        for hit in fused_result["hits"]:
            top_ten.append(hit["key"])
        if top_ten != item["retrieved"]:
            rebuilt_differs.append(key)
        print("")
        for line in gold_rank_lines(key, item, fast, rerank, fused):
            print(line)
    print("")
    if len(rebuilt_differs) == 0:
        print("Check: the rebuilt 10 sections equal the saved run for every question shown.")
    else:
        print("WARNING: the rebuilt 10 sections differ from the saved run for:", ", ".join(rebuilt_differs))


if __name__ == "__main__":
    main(sys.argv[1:])
