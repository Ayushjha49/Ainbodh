# Retrieval timing without Gemini: the normal search ("rrf") against the rewrite search
# ("rewrite": question + saved rewrite, two searches fused). Free: no Gemini client is made.
#
# Usage:
#   python src/time_retrieval.py act=labour|constitution
#
# Both modes run in the same session and alternate per question (normal, then rewrite), so
# both see the same machine state. The power state is printed at the start and the end:
# timings taken on battery or in Low Power Mode are not comparable (log Step 38).

import json
import subprocess
import sys

import corpus
import metrics
import pipeline
import rewrite_queries


def power_state():
    # macOS only: "AC Power" or "Battery Power", and whether Low Power Mode is on
    try:
        battery = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True).stdout
        settings = subprocess.run(["pmset", "-g"], capture_output=True, text=True).stdout
    except OSError:
        return "unknown (pmset not found)"
    source = "unknown"
    if "AC Power" in battery:
        source = "plugged in"
    elif "Battery Power" in battery:
        source = "on battery"
    low_power = "unknown"
    for line in settings.splitlines():
        if "lowpowermode" in line:
            low_power = "on" if line.strip().endswith("1") else "off"
    return source + ", Low Power Mode " + low_power


def main():
    act_id = None
    for argument in sys.argv[1:]:
        if argument.startswith("act="):
            act_id = argument.split("=", 1)[1]
    if act_id not in ["labour", "constitution"]:
        raise SystemExit("Usage: python src/time_retrieval.py act=labour|constitution")

    print("Power at start:", power_state())
    system = pipeline.load_pipeline("rewrite", dry_run=True, act_filter=act_id)
    with open(rewrite_queries.rewrites_path(act_id), "r", encoding="utf-8") as f:
        rewrites = json.load(f)

    # Warm-up: the first searches are slow while the models load. Not timed.
    system.answer_question("warm-up question", "rrf", dry_run=True)
    system.answer_question("warm-up question", "rewrite", dry_run=True, rewrite_query="warm-up rewrite")

    times = {}
    for mode in ["rrf", "rewrite"]:
        times[mode] = {"fast search": [], "reranker": [], "retrieval": []}
    questions = corpus.load_golden_set(act_id)
    for row in questions:
        for mode in ["rrf", "rewrite"]:
            rewrite_query = None
            if mode == "rewrite":
                rewrite_query = rewrites[row["id"]]["rewrite"]["query"]
            output = system.answer_question(row["question"], mode, dry_run=True, rewrite_query=rewrite_query)
            times[mode]["fast search"].append(output["search_seconds"])
            times[mode]["reranker"].append(output["rerank_seconds"])
            times[mode]["retrieval"].append(output["retrieve_seconds"])

    print("Power at end:  ", power_state())
    print("")
    print("Retrieval only,", act_id, "|", len(questions), "questions | seconds, p50 / p95")
    print("| Mode | Fast search | Reranker | Retrieval |")
    print("|---|---|---|---|")
    for mode in ["rrf", "rewrite"]:
        cells = []
        for part in ["fast search", "reranker", "retrieval"]:
            values = times[mode][part]
            cells.append("%.2f / %.2f" % (metrics.percentile(values, 50), metrics.percentile(values, 95)))
        print("| " + mode + " | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
