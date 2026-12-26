# Stage 4.8: confirm the Constitution's reranker weight on the BLIND questions (retrieval only, free).
#
# Usage:
#   python src/blind_weight_check.py
#
# Reads eval/blind/constitution_labels.csv (labelled by hand, by reading the law) and searches each
# answerable question under the Constitution filter twice: reranker weight 1 and weight 2.
# Rule fixed on 24 Dec 2026, before any blind result: weight 2 is confirmed only if its Recall@10
# is NOT LOWER and its MRR is HIGHER than with weight 1; otherwise the weight goes back to 1.
#
# Stays blind: it never prints a question, only writer, line and numbers. It refuses to run until
# every row has a type and a kind (and answerable rows a gold), so it cannot run while labelling.
# The weight decision was made on 27 Dec (weight 1, log Step 45); a later run only adds the table
# per question kind, and decides nothing.

import os
import sys

import config
import corpus
import label_blind
import metrics
import retrieval

LABELS_PATH = os.path.join(config.EVAL_DIR, "blind", "constitution_labels.csv")
TYPES = ["single", "multi", "not_in_act"]


def check_labels(rows, section_by_key, act_id="constitution"):
    # Returns a list of problems (empty = ready). Never includes question text.
    # Also used by blind_half_a.py for the Labour Act (act_id="labour").
    problems = []
    for row in rows:
        where = "writer " + row["writer"] + " line " + row["line"]
        kind = row["type"].strip()
        gold = row["gold_sections"].strip()
        question_kind = row.get("kind", "").strip()
        if question_kind not in label_blind.KINDS:
            problems.append(where + ": kind is '" + question_kind + "', not one of " + ", ".join(label_blind.KINDS))
        if kind not in TYPES:
            problems.append(where + ": type is '" + kind + "', not one of " + ", ".join(TYPES))
            continue
        if kind == "not_in_act" and gold != "":
            problems.append(where + ": not_in_act but has a gold")
        if kind != "not_in_act":
            if gold == "":
                problems.append(where + ": " + kind + " but no gold")
                continue
            for group in corpus.gold_key_groups(gold, act_id, act_id):
                for key in group:
                    if key not in section_by_key:
                        if act_id == "labour":
                            problems.append(where + ": gold '" + key + "' is not a Labour Act section")
                        else:
                            problems.append(where + ": gold '" + key + "' is not an Article, Schedule or the Preamble")
            groups = corpus.gold_key_groups(gold, act_id, act_id)
            if kind == "single" and len(groups) != 1:
                problems.append(where + ": single but the gold has " + str(len(groups)) + " groups")
            if kind == "multi" and len(groups) < 2:
                problems.append(where + ": multi but the gold has only one group")
    return problems


def per_kind_retrieval_lines(answerable, per_row):
    # A table of Recall@10 and MRR per question kind. per_row[i] = (recall, 1/rank) of answerable[i].
    lines = ["| Kind | Answerable | Recall@10 | MRR |", "|---|---|---|---|"]
    for kind in label_blind.KINDS:
        recalls = []
        rrs = []
        for i in range(len(answerable)):
            if answerable[i]["kind"].strip() == kind:
                recalls.append(per_row[i][0])
                rrs.append(per_row[i][1])
        if len(recalls) > 0:
            lines.append("| %s | %d | %.3f | %.3f |" % (kind, len(recalls), metrics.average(recalls), metrics.average(rrs)))
    return lines


def weight_two_confirmed(recall_one, mrr_one, recall_two, mrr_two):
    # The rule of 24 Dec 2026: Recall@10 not lower AND MRR higher
    return recall_two >= recall_one and mrr_two > mrr_one


def main():
    rows = label_blind.load_rows(LABELS_PATH)
    pieces, vectors, section_by_key = corpus.load_act_data("constitution")
    problems = check_labels(rows, section_by_key)
    if len(problems) > 0:
        print("Not ready:", len(problems), "problem(s) in", len(rows), "rows. Finish the labels first.")
        for problem in problems:
            print("  ", problem)
        sys.exit(1)

    answerable = [row for row in rows if row["type"].strip() != "not_in_act"]
    print("Blind Constitution questions:", len(rows), "| answerable:", len(answerable),
          "| not answered by the Constitution:", len(rows) - len(answerable))
    retriever = retrieval.load_retriever(True, act_filter="constitution")
    retriever.search("warm-up question", "rrf")

    scores = {}
    for weight in [1.0, 2.0]:
        retriever.rerank_weight = weight
        recalls = []
        rrs = []
        for row in answerable:
            groups = corpus.gold_key_groups(row["gold_sections"].strip(), "constitution", "constitution")
            top = []
            for hit in retriever.search(row["question"], "rrf", top_k=config.TOP_K)["hits"]:
                top.append(hit["key"])
            recalls.append(metrics.group_recall_at_k(groups, top, config.TOP_K))
            rrs.append(metrics.group_reciprocal_rank(groups, top))
        scores[weight] = {"recall": metrics.average(recalls), "mrr": metrics.average(rrs), "per_row": list(zip(recalls, rrs))}

    print("")
    print("| Reranker weight | Recall@10 | MRR |")
    print("|---|---|---|")
    for weight in [1.0, 2.0]:
        print("| %d | %.3f | %.3f |" % (weight, scores[weight]["recall"], scores[weight]["mrr"]))
    print("")
    print("Questions that differ (writer line: recall, 1/rank with weight 1 -> weight 2):")
    for i in range(len(answerable)):
        one = scores[1.0]["per_row"][i]
        two = scores[2.0]["per_row"][i]
        if one != two:
            print("   %s %s: %.2f, %.2f -> %.2f, %.2f" % (answerable[i]["writer"], answerable[i]["line"],
                                                      one[0], one[1], two[0], two[1]))
    print("")
    print("Per question kind, weight 1 (the weight in use):")
    for line in per_kind_retrieval_lines(answerable, scores[1.0]["per_row"]):
        print(line)
    confirmed = weight_two_confirmed(scores[1.0]["recall"], scores[1.0]["mrr"],
                                     scores[2.0]["recall"], scores[2.0]["mrr"])
    print("")
    if confirmed:
        print("Rule of 24 Dec: weight 2 CONFIRMED (Recall@10 not lower and MRR higher).")
    else:
        print("Rule of 24 Dec: weight 2 NOT confirmed: the Constitution weight goes back to 1.")


if __name__ == "__main__":
    main()
