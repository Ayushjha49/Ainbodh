# Where did the gold sections rank, for the blind Labour Half A questions? (free: retrieval only, no Gemini)
#
# Usage:
#   python src/blind_gold_ranks.py                  the wrongly refused questions of the saved Half A run
#   python src/blind_gold_ranks.py all              every Half A question
#   python src/blind_gold_ranks.py constitution     every answerable blind Constitution question (practice
#                                                   set); uses its saved Gemini run if there is one
# The end of the output counts the questions by how much of their gold reached the 10 sections sent:
# all of it, part of it (multi questions), or none.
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


def gold_sent(gold_text, sent):
    # "all", "part" or "none": how many of the gold groups have a section among the sections sent
    groups = metrics.gold_groups(gold_text)
    found = 0
    for group in groups:
        for section in group:
            if section in sent:
                found = found + 1
                break
    if found == len(groups):
        return "all"
    if found == 0:
        return "none"
    return "part"


def unit_label(section, act):
    # "Section 45", "Article 27", or "Schedule 6" / "Preamble" as they are
    if act == "constitution":
        if section.startswith("Schedule") or section == "Preamble":
            return section
        return "Article " + section
    return "Section " + section


def gold_rank_lines(key, item, fast_sections, rerank_sections, fused_sections, act="labour"):
    # Lines for one question: one per gold section. Numbers only.
    # item without "answer" = the question has no saved Gemini run (outcome unknown)
    lines = []
    if "answer" in item:
        refused = metrics.is_clean_refusal(item["answer"])
        cited = sorted(metrics.cited_units(item["answer"], act))
        outcome = "answered"
        if refused:
            outcome = "REFUSED"
        outcome = outcome + " | sections cited in the answer: " + (", ".join(cited) or "none")
    else:
        outcome = "no Gemini run"
    lines.append(key + " | " + item["type"] + ", " + item["kind"] + " | gold sent: "
                 + gold_sent(item["gold"], item["retrieved"]) + " | " + outcome)
    for group in metrics.gold_groups(item["gold"]):
        for section in group:
            in_saved = "yes" if section in item["retrieved"] else "no"
            lines.append("    " + unit_label(section, act).ljust(12)
                         + " | fast " + show_rank(rank_of(section, fast_sections)).rjust(3)
                         + " | rerank " + show_rank(rank_of(section, rerank_sections)).rjust(3)
                         + " | fused " + show_rank(rank_of(section, fused_sections)).rjust(3)
                         + " | in the 10 sent: " + in_saved)
    return lines


def main(arguments):
    usage = "Usage: python src/blind_gold_ranks.py [all | constitution]"
    if len(arguments) > 1 or (len(arguments) == 1 and arguments[0] not in ["all", "constitution"]):
        raise SystemExit(usage)
    act = "labour"
    if len(arguments) == 1 and arguments[0] == "constitution":
        act = "constitution"
    rows = blind_half_a.load_labels(blind_half_a.SETS[act]["labels"])
    answers = blind_half_a.load_answers(blind_half_a.SETS[act]["answers"])
    if act == "labour" and len(answers) != len(rows):
        raise SystemExit("The Half A run is not complete: " + str(len(answers)) + " of " + str(len(rows)) + " answers.")

    chosen = []
    for row in rows:
        if row["type"].strip() == "not_in_act":
            continue
        key = blind_half_a.row_key(row)
        if key in answers:
            item = answers[key]
        else:
            item = {"type": row["type"].strip(), "kind": row["kind"].strip(),
                    "gold": corpus.gold_text_for_results(row["gold_sections"], act, act)}
        if len(arguments) == 1 or metrics.is_clean_refusal(item["answer"]):
            chosen.append((row, key, item))
    print("Questions shown:", len(chosen))

    import retrieval
    retriever = retrieval.load_retriever(True, act_filter=act)
    all_sections = len(retriever.pieces)
    rebuilt_differs = []
    counts = {"all": [], "part": [], "none": []}
    for row, key, item in chosen:
        fast = retriever.search(row["question"], "dense", top_k=all_sections)["all_sections"]
        rerank = retriever.search(row["question"], "rerank", top_k=all_sections)["all_sections"]
        fused_result = retriever.search(row["question"], "rrf", top_k=config.TOP_K)
        fused = fused_result["all_sections"]
        top_ten = []
        for hit in fused_result["hits"]:
            top_ten.append(hit["key"])
        if "retrieved" in item and top_ten != item["retrieved"]:
            rebuilt_differs.append(key)
        if "retrieved" not in item:
            item = dict(item)
            item["retrieved"] = top_ten
        counts[gold_sent(item["gold"], item["retrieved"])].append(key)
        print("")
        for line in gold_rank_lines(key, item, fast, rerank, fused, act):
            print(line)
    print("")
    for name in ["all", "part", "none"]:
        print("Gold sent: " + name.ljust(4) + " | " + str(len(counts[name])) + " | " + ", ".join(counts[name]))
    if len(rebuilt_differs) == 0:
        print("Check: where a saved run exists, the rebuilt 10 sections equal it for every question shown.")
    else:
        print("WARNING: the rebuilt 10 sections differ from the saved run for:", ", ".join(rebuilt_differs))


if __name__ == "__main__":
    main(sys.argv[1:])
