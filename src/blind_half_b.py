# Stage 9: the final sealed test on the 19 Labour Half B questions (rule in docs/PLAN.md, 29 Dec 2026).
#
# Usage:
#   python src/blind_half_b.py check   free: are the labels finished and committed? how many are answered?
#   python src/blind_half_b.py run     the ONE run (19 Gemini calls). Prints progress only, never a score.
#   python src/blind_half_b.py score   free: the numbers, only once every answer has a faithfulness label
#                                      and that labels file is committed
#
# Order: python src/label_blind.py labourb (label, then commit eval/blind/labour_half_b_labels.csv)
#        -> run -> python src/label_faithfulness.py blindb ayush (then commit its file) -> score
#
# Rules it enforces:
# - It refuses to run until every Half B row is labelled and the labels file is committed.
# - It runs only the frozen system: the git tag "final-system" must exist, and nothing in src/ or
#   data/ may differ from it (committed or not). Default pipeline: Labour filter, rrf, default rules,
#   top 10, cache off.
# - Each question is answered once. A stopped run continues with the missing questions only; once
#   all 19 are answered it never calls Gemini again.
# - It never prints a question or an answer, and "run" and "check" never print a score.

import os
import sys

import blind_half_a
import blind_weight_check
import config
import corpus
import label_blind
import metrics

LABELS_PATH = label_blind.HALF_B_LABELS_PATH
ANSWERS_PATH = os.path.join(config.EVAL_DIR, "blind", "answers_half_b.json")
FROZEN_TAG = "final-system"
ACT = "labour"
NAME = "Blind Labour Half B (final test)"
LABELLER = "ayush"
# What the final test is shown next to (plan): Half A's first run and the Labour dev set
HALF_A_FAITHFULNESS = os.path.join(config.EVAL_DIR, "blind", "faithfulness_labels_ayush_half_a.csv")
DEV_ANSWERS = os.path.join(config.EVAL_DIR, "answers_gemini-3.1-flash-lite_top10_rrf_stage3.json")


def faithfulness_path(labeller=LABELLER):
    return os.path.join(config.EVAL_DIR, "blind", "faithfulness_labels_" + labeller + "_half_b.csv")


def label_problems(rows, section_by_key):
    # Problems with the Half B labels (empty = ready). Never includes question text.
    if len(rows) == 0:
        return ["No Half B labels yet: python src/label_blind.py labourb"]
    return blind_weight_check.check_labels(rows, section_by_key, ACT)


def frozen_problems(git_output=None):
    # The system must be exactly the tagged one (git_output can be replaced by tests)
    if git_output is None:
        git_output = blind_half_a.git_output
    if git_output(["tag", "--list", FROZEN_TAG]) == "":
        return ["There is no git tag " + FROZEN_TAG + ": the system is not frozen yet."]
    problems = []
    if git_output(["diff", "--name-only", FROZEN_TAG, "--", "src", "data"]) != "":
        problems.append("src/ or data/ differ from the tag " + FROZEN_TAG + ": the system is not the frozen one.")
    if git_output(["status", "--porcelain", "src", "data"]) != "":
        problems.append("src/ or data/ have uncommitted changes.")
    return problems


def faithfulness_problems(rows, answers, path, git_output=None):
    # What is missing before the scores may be shown (empty = ready)
    import label_faithfulness
    if git_output is None:
        git_output = blind_half_a.git_output
    if len(rows) == 0 or len(answers) != len(rows):
        return ["The run is not complete: " + str(len(answers)) + " of " + str(len(rows)) + " answered."]
    labels = label_faithfulness.load_labels(LABELLER, path)
    problems = []
    for row in rows:
        key = blind_half_a.row_key(row)
        if key not in labels or labels[key]["label"] not in label_faithfulness.LABELS.values():
            problems.append("No faithfulness label for writer " + row["writer"] + " line " + row["line"])
    if len(problems) > 0:
        problems.append("Label them: python src/label_faithfulness.py blindb " + LABELLER)
        return problems
    if git_output(["status", "--porcelain", path]) != "":
        problems.append("Commit " + path + " first, so the labels are fixed before any score is seen.")
    return problems


def faithfulness_lines(name, labels):
    # Counts of each label, harmful, and correct & supported among answered
    import label_faithfulness
    summary = label_faithfulness.label_summary(labels)
    lines = [name + ": " + str(summary["total"]) + " answers labelled"]
    for label in label_faithfulness.LABELS.values():
        lines.append("   " + label.ljust(22) + " " + str(summary["counts"][label]))
    lines.append("   Harmful (unsupported, wrong, faithful but wrong): " + str(len(summary["harmful_ids"]))
                 + " of " + str(summary["total"]) + " " + str(summary["harmful_ids"]))
    if summary["answered"] > 0:
        lines.append("   Correct & supported among answered: " + str(summary["correct"]) + " of " + str(summary["answered"]))
    return lines


def compare_row(name, items):
    # One table row: pile, cited, MRR, wrongly refused, not-in-the-law refused
    scores = []
    for key in items:
        scores.append((key, metrics.score_answer(items[key])))
    summary = metrics.summarize_scores(scores)
    return ("| " + name + " | " + str(len(scores)) + " | " + str(round(summary["in_pile"], 3)) + " | "
            + str(round(summary["cited"], 3)) + " | " + str(round(summary["mrr"], 3)) + " | "
            + str(len(summary["wrong_refusals"])) + " of " + str(summary["answerable"]) + " | "
            + str(summary["no_answer_refused"]) + " of " + str(summary["no_answer_total"]) + " |")


def cost_line(answers):
    inputs = []
    outputs = []
    thinking = []
    for key in answers:
        inputs.append(answers[key]["input_tokens"] or 0)
        outputs.append(answers[key]["output_tokens"] or 0)
        thinking.append(answers[key].get("thinking_tokens") or 0)
    cost = metrics.cost_per_thousand_queries(inputs, outputs, thinking, config.PRICE_PER_MILLION[config.LLM_MODEL_NAME])
    return "Cost per 1,000 questions at the paid price: $" + str(round(cost, 2))


def check_mode(rows, section_by_key):
    problems = label_problems(rows, section_by_key)
    if len(problems) > 0:
        print("Labels not ready:", len(problems), "problem(s) in", len(rows), "rows.")
        for problem in problems:
            print("  ", problem)
    else:
        print("Labels ready:", len(rows), "questions.")
        if blind_half_a.git_output(["status", "--porcelain", LABELS_PATH]) != "":
            print("The labels file is not committed yet: commit it before 'run'.")
    answers = blind_half_a.load_answers(ANSWERS_PATH)
    print("Already answered:", len(answers), "| still to run:", len(blind_half_a.still_to_run(rows, answers)), "(Gemini calls)")
    for problem in frozen_problems():
        print("Not frozen:", problem)


def run_mode(rows, section_by_key):
    problems = label_problems(rows, section_by_key)
    if len(problems) > 0:
        raise SystemExit("Finish the Half B labels first (" + str(len(problems)) + " problem(s)): python src/blind_half_b.py check")
    if blind_half_a.git_output(["status", "--porcelain", LABELS_PATH]) != "":
        raise SystemExit("Commit " + LABELS_PATH + " first, so the labels are fixed before any answer is seen.")
    problems = frozen_problems()
    if len(problems) > 0:
        raise SystemExit(" ".join(problems))
    answers = blind_half_a.load_answers(ANSWERS_PATH)
    todo = blind_half_a.still_to_run(rows, answers)
    if len(todo) == 0:
        print(NAME + " has already been run once (" + str(len(answers)) + " answers). It is never run again.")
        print("Next: python src/label_faithfulness.py blindb " + LABELLER + ", commit that file, then: python src/blind_half_b.py score")
        return
    # Loaded only for a real run, so "check" and "score" never need the models or the key
    import pipeline
    import time_retrieval
    print("The one run of " + NAME + ":", len(todo), "Gemini calls (" + str(len(answers)) + " already answered). Cache off.")
    system = pipeline.load_pipeline(blind_half_a.MODE, config.LLM_MODEL_NAME, use_cache=False, act_filter=ACT,
                                    timeout_waits=config.EVAL_TIMEOUT_WAITS_SECONDS,
                                    timeout_seconds=config.EVAL_GEMINI_TIMEOUT_SECONDS)
    info = blind_half_a.run_info(system, ACT)
    info["question_set"] = "Labour Half B (final sealed test)"
    info["frozen_tag"] = FROZEN_TAG
    info["frozen_commit"] = blind_half_a.git_output(["rev-list", "-n", "1", FROZEN_TAG])
    info["uncommitted_changes"] = blind_half_a.git_output(["status", "--porcelain", "src", "data", LABELS_PATH]) != ""
    system.warm_up(blind_half_a.MODE, config.TOP_K)
    blind_half_a.run_questions(system, todo, answers, ANSWERS_PATH, info, print, time_retrieval.power_state, ACT)
    print("")
    status = blind_half_a.exit_status(rows, answers)
    if status != 0:
        print("The run stopped before every question was answered (exit status 1). Run again later: it continues.")
    else:
        print("All", len(rows), "answered. No scores are shown yet.")
        print("Next: python src/label_faithfulness.py blindb " + LABELLER + ", commit that file, then: python src/blind_half_b.py score")
    sys.exit(status)


def score_mode(rows):
    import label_faithfulness
    answers = blind_half_a.load_answers(ANSWERS_PATH)
    problems = faithfulness_problems(rows, answers, faithfulness_path())
    if len(problems) > 0:
        print("No scores yet:")
        for problem in problems:
            print("  ", problem)
        sys.exit(1)
    for line in blind_half_a.summary_lines(rows, answers, NAME):
        print(line)
    print(cost_line(answers))
    print("")
    print("| Set | Questions | Gold in pile | Cited | MRR | Wrongly refused | Not in the law, refused |")
    print("|---|---|---|---|---|---|---|")
    print(compare_row("Half B (final test)", answers))
    half_a_rows = blind_half_a.load_labels(blind_half_a.LABELS_PATH)
    half_a = blind_half_a.load_answers(blind_half_a.ANSWERS_PATH)
    if len(half_a) == len(half_a_rows):
        print(compare_row("Half A (first run, frozen labels)", half_a))
    dev = blind_half_a.load_answers(DEV_ANSWERS)
    if len(dev) > 0:
        print(compare_row("Labour dev set", dev))
    print("")
    for line in faithfulness_lines("Faithfulness, Half B", label_faithfulness.load_labels(LABELLER, faithfulness_path())):
        print(line)
    if os.path.exists(HALF_A_FAITHFULNESS):
        for line in faithfulness_lines("Faithfulness, Half A (first run)", label_faithfulness.load_labels(LABELLER, HALF_A_FAITHFULNESS)):
            print(line)


def main(arguments):
    usage = "Usage: python src/blind_half_b.py check | run | score"
    if len(arguments) != 1 or arguments[0] not in ["check", "run", "score"]:
        raise SystemExit(usage)
    rows = []
    if os.path.exists(LABELS_PATH):
        rows = blind_half_a.load_labels(LABELS_PATH)
    if arguments[0] == "score":
        score_mode(rows)
        return
    pieces, vectors, section_by_key = corpus.load_act_data(ACT)
    if arguments[0] == "check":
        check_mode(rows, section_by_key)
    else:
        run_mode(rows, section_by_key)


if __name__ == "__main__":
    main(sys.argv[1:])
