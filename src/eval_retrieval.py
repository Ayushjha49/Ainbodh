# Retrieval-only evaluation: Recall@10, MRR and a recall curve. Free (no Gemini).
#
# Usage:
#   python src/eval_retrieval.py                  fast search only
#   python src/eval_retrieval.py rerank [model]   fast search top 50, re-sorted by the reranker
#   python src/eval_retrieval.py rrf [model]      RRF of fast search + reranker
# The reranker is config.RERANKER_NAME unless a model name is given.
# Options (any order, after the others):
#   act=constitution   which golden set (default labour)
#   filter=all         which Acts are searched: labour | constitution | all (default: the same as act)
#   per_act=50         reranker candidates: the top 50 pieces of EACH Act (default: top 50 in total)
#   upto=100           only golden rows with id <= 100 (the Labour set before Stage 3 grew it;
#                      upto=60 for the Constitution), to compare with older numbers
# With filter=all it also prints a second score with the "All" gold (gold_all column):
# a section of EITHER Act that answers the question counts as found.

import sys

import config
import corpus
import metrics
import retrieval

recall_k = 10
curve_ks = [10, 15, 20, 30]   # extra Recall@k values, counted over the full ranking

# Split the command line into plain words and key=value options
words = []
options = {}
for argument in sys.argv[1:]:
    if "=" in argument:
        key, value = argument.split("=", 1)
        options[key] = value
    else:
        words.append(argument)

mode = "dense"
if len(words) > 0 and words[0] == "rerank":
    mode = "rerank"
if len(words) > 0 and words[0] == "rrf":
    mode = "rrf"
reranker_name = config.RERANKER_NAME
if len(words) > 1:
    reranker_name = words[1]
act_id = options.get("act", "labour")
act_filter = options.get("filter", act_id)
if act_id not in config.ACTS or act_filter not in config.ACT_FILTERS:
    raise SystemExit("Unknown act or filter. Acts: " + ", ".join(config.ACTS) + " | filters: " + ", ".join(config.ACT_FILTERS))

# ---------- Load everything ----------
use_reranker = mode in ["rerank", "rrf"]
per_act = None
if "per_act" in options:
    per_act = int(options["per_act"])
retriever = retrieval.load_retriever(use_reranker, reranker_name, act_filter=act_filter, candidates_per_act=per_act)
questions = corpus.load_golden_set(act_id)
if "upto" in options:
    kept = []
    for row in questions:
        if int(row["id"]) <= int(options["upto"]):
            kept.append(row)
    questions = kept
print("Golden set:", act_id, "| searched in:", act_filter, "| reranker candidates per Act:", per_act)

if mode == "rrf":
    print("Loaded", len(questions), "questions | RRF of fast search + reranker:", reranker_name)
elif mode == "rerank":
    print("Loaded", len(questions), "questions | reranker:", reranker_name)
else:
    print("Loaded", len(questions), "questions | reranker: none")
print("")

# Warm-up: the first search is slow while the models load into memory. Not timed.
retriever.search("warm-up question", mode, top_k=recall_k)

# ---------- Mark every question ----------
answerable = []        # questions that have gold sections
no_answer_scores = []  # best scores of the not_in_act questions
search_times = []      # seconds per question: embedding + dot product
rerank_times = []      # seconds per question: reranker (0 without one)
all_gold = []          # filter=all only: {"id", "recall", "rr"} with the "All" gold groups
all_gold_no_answer = 0 # filter=all only: questions no Act answers

print("id | type       | recall@" + str(recall_k) + " | 1/rank | where the gold sections were | best score")
print("-" * 80)

for row in questions:
    result = retriever.search(row["question"], mode, top_k=recall_k)
    search_times.append(result["timings"]["search_seconds"])
    rerank_times.append(result["timings"]["rerank_seconds"])
    retrieved = []
    for hit in result["hits"]:
        retrieved.append(hit["key"])
    all_sections_ranked = result["all_sections"]
    best_score = result["best_dense_score"]

    if act_filter == "all":
        groups = corpus.gold_groups_all(row, act_id)
        if len(groups) == 0:
            all_gold_no_answer = all_gold_no_answer + 1
        else:
            all_gold.append({
                "id": row["id"],
                "recall": metrics.group_recall_at_k(groups, retrieved, recall_k),
                "rr": metrics.group_reciprocal_rank(groups, retrieved),
            })

    # Questions whose answer is not in the Act: we only note the best score
    if row["type"] == "not_in_act":
        no_answer_scores.append(best_score)
        print(row["id"].ljust(2), "|", row["type"].ljust(10), "|    -     |   -    | (no gold section) |", round(best_score, 3))
        continue

    gold_list = corpus.gold_keys(row["gold_sections"], act_id, act_filter)
    gold_groups = corpus.gold_key_groups(row["gold_sections"], act_id, act_filter)

    where_text = ""
    for gold in gold_list:
        if gold in retrieved:
            where_text = where_text + gold + "@rank" + str(retrieved.index(gold) + 1) + " "
        else:
            where_text = where_text + gold + "@miss "

    # Groups, so alternatives ("106|107") count once; without alternatives this is plain recall
    recall = metrics.group_recall_at_k(gold_groups, retrieved, recall_k)
    reciprocal_rank = metrics.group_reciprocal_rank(gold_groups, retrieved)

    recall_at = {}
    for k in curve_ks:
        recall_at[k] = metrics.group_recall_at_k(gold_groups, all_sections_ranked, k)

    answerable.append({
        "type": row["type"],
        "recall": recall,
        "rr": reciprocal_rank,
        "best_score": best_score,
        "recall_at": recall_at,
    })

    print(
        row["id"].ljust(2), "|", row["type"].ljust(10), "|",
        str(round(recall, 2)).ljust(8), "|",
        str(round(reciprocal_rank, 2)).ljust(6), "|",
        where_text.strip(), "|", round(best_score, 3)
    )

# ---------- Summary ----------
print("")
print("=" * 80)
print("SUMMARY (only questions that have gold sections)")

all_recalls = []
all_rrs = []
for a in answerable:
    all_recalls.append(a["recall"])
    all_rrs.append(a["rr"])

print("All answerable questions:", len(answerable))
print("   Recall@" + str(recall_k) + " :", round(metrics.average(all_recalls), 3))
print("   MRR      :", round(metrics.average(all_rrs), 3))

for type_name in ["single", "multi"]:
    recalls = []
    rrs = []
    for a in answerable:
        if a["type"] == type_name:
            recalls.append(a["recall"])
            rrs.append(a["rr"])
    if len(recalls) > 0:
        print("Type", type_name + ":", len(recalls), "questions")
        print("   Recall@" + str(recall_k) + " :", round(metrics.average(recalls), 3))
        print("   MRR      :", round(metrics.average(rrs), 3))

print("")
print("Recall curve (all answerable questions, each section counted once):")
for k in curve_ks:
    values = []
    for a in answerable:
        values.append(a["recall_at"][k])
    print("   Recall@" + str(k).ljust(3), ":", round(metrics.average(values), 3))

best_answerable = []
for a in answerable:
    best_answerable.append(a["best_score"])
print("")
print("Best similarity score, answerable questions :", round(metrics.average(best_answerable), 3), "(average)")
if len(no_answer_scores) > 0:
    print("Best similarity score, not_in_act questions :", round(metrics.average(no_answer_scores), 3), "(average)")

print("")
print("Latency per question (seconds, " + str(len(search_times)) + " questions, this machine):")
print("   fast search p50:", round(metrics.percentile(search_times, 50), 4), "| p95:", round(metrics.percentile(search_times, 95), 4))
if mode in ["rerank", "rrf"]:
    print("   reranker    p50:", round(metrics.percentile(rerank_times, 50), 4), "| p95:", round(metrics.percentile(rerank_times, 95), 4))

if act_filter == "all":
    print("")
    print("WITH THE 'ALL' GOLD (a section of either Act that answers counts):")
    recalls = []
    rrs = []
    misses = []
    for a in all_gold:
        recalls.append(a["recall"])
        rrs.append(a["rr"])
        if a["recall"] < 1:
            misses.append(a["id"])
    print("   Answerable questions:", len(all_gold), "| answered by no Act:", all_gold_no_answer)
    print("   Recall@" + str(recall_k) + " :", round(metrics.average(recalls), 3))
    print("   MRR      :", round(metrics.average(rrs), 3))
    print("   Not fully found:", misses)
