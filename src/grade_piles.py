# Stage 4.2: measure the retry trigger before building the agent loop.
#
# Usage:
#   python src/grade_piles.py <results name> act=labour|constitution
#       Runs the grader (prompting.GRADER_RULES) once on every saved pile of that run: one Gemini
#       call per question, cached. Saves eval/grades_<results name>.json and resumes where it stopped.
#   python src/grade_piles.py report <results name> act=labour|constitution
#       Free. Scores two triggers for "not enough" (the pile lacks a gold section):
#         grader  : the grader says enough = false
#         refusal : the saved answer is a clean refusal or a mixed answer (costs nothing)
#       and shows what each does on the questions the law does not answer.
#
# The grader sees exactly the prompt the answer saw (rebuilt from the saved pile and checked
# against the saved prompt length). It never sees the gold.

import datetime
import json
import os
import subprocess
import sys
import time

import agent
import config
import corpus
import llm
import metrics
import prompting

TARGETS = {"labour": ["83", "94", "120"], "constitution": ["7", "13"]}


def results_and_paths(results_name):
    results_path = os.path.join(config.EVAL_DIR, results_name + ".json")
    with open(results_path, "r", encoding="utf-8") as f:
        results = json.load(f)
    grades_path = os.path.join(config.EVAL_DIR, "grades_" + results_name + ".json")
    return results, grades_path


def filter_of(results):
    filters = []
    for qid in results:
        act_filter = results[qid].get("act_filter", "labour")
        if act_filter not in filters:
            filters.append(act_filter)
    if len(filters) != 1:
        raise SystemExit("Expected one Act filter in the run, found: " + ", ".join(filters))
    return filters[0]


def grade_run(results_name, act_id):
    results, grades_path = results_and_paths(results_name)
    act_filter = filter_of(results)
    pieces, vectors, section_by_key = corpus.load_act_data(act_filter)
    questions = corpus.load_golden_set(act_id)
    grades = {}
    if os.path.exists(grades_path):
        with open(grades_path, "r", encoding="utf-8") as f:
            grades = json.load(f)
    gemini = llm.GeminiLLM(config.LLM_MODEL_NAME, timeout_waits=config.EVAL_TIMEOUT_WAITS_SECONDS,
                           timeout_seconds=config.EVAL_GEMINI_TIMEOUT_SECONDS)
    rules = prompting.grader_rules_for(act_filter)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                            cwd=config.PROJECT_DIR).stdout.strip()
    print("Grading", results_name, "| filter:", act_filter, "| already done:", len(grades), "of", len(questions))

    for row in questions:
        qid = row["id"]
        if qid in grades or qid not in results:
            continue
        saved = results[qid]
        prompt = agent.grade_prompt(saved["question"], saved["retrieved"], section_by_key, act_filter)
        if len(prompt.split()) != saved["prompt_words"]:
            raise SystemExit("Question " + qid + ": the rebuilt prompt differs from the saved one ("
                             + str(len(prompt.split())) + " vs " + str(saved["prompt_words"]) + " words)")
        try:
            reply = gemini.ask(prompt, rules)
        except Exception as error:
            print("")
            print("Stopped at question", qid, "because the LLM call failed:")
            print(error)
            print("Run the same command again later, and it will continue from here.")
            break
        grade = agent.parse_grade(reply["text"])
        grades[qid] = {
            "grade": grade,
            "reply": reply["text"],
            "input_tokens": reply["input_tokens"],
            "output_tokens": reply["output_tokens"],
            "llm_seconds": round(reply["llm_seconds"], 3),
            "wait_seconds": round(reply["wait_seconds"], 3),
            "from_cache": reply["from_cache"],
            "git_commit": commit,
            "date": datetime.date.today().isoformat(),
        }
        with open(grades_path, "w", encoding="utf-8") as f:
            json.dump(grades, f, ensure_ascii=False, indent=2)
        print("graded question", qid, "| enough:", grade["enough"])
        if not reply["from_cache"]:
            time.sleep(config.PAUSE_BETWEEN_QUESTIONS_SECONDS)
    print("Saved", len(grades), "grades to", os.path.basename(grades_path))


def show_scores(name, scores, flagged_count, total):
    precision = "-" if scores["precision"] is None else "%.2f" % scores["precision"]
    recall = "-" if scores["recall"] is None else "%.2f" % scores["recall"]
    print("| " + name + " | " + str(flagged_count) + " of " + str(total) + " | " + precision + " | " + recall
          + " | " + str(scores["true_positive"]) + " | " + str(scores["false_positive"]) + " | "
          + str(scores["false_negative"]) + " |")


def report(results_name, act_id):
    results, grades_path = results_and_paths(results_name)
    act_filter = filter_of(results)
    with open(grades_path, "r", encoding="utf-8") as f:
        grades = json.load(f)
    questions = corpus.load_golden_set(act_id)

    truth = {}
    grader_flag = {}
    refusal_flag = {}
    no_answer_grader = []
    no_answer_refusal = []
    no_answer_total = 0
    unreadable = []
    for row in questions:
        qid = row["id"]
        if qid not in results or qid not in grades:
            continue
        item = dict(results[qid])
        item["gold"] = corpus.gold_text_for_results(row["gold_sections"], act_id, act_filter)
        item["type"] = row["type"]
        says_not_enough = not grades[qid]["grade"]["enough"]
        refused = metrics.is_clean_refusal(item["answer"]) or metrics.is_mixed(item["answer"])
        if not grades[qid]["grade"]["readable"]:
            unreadable.append(qid)
        if row["type"] == "not_in_act":
            no_answer_total = no_answer_total + 1
            if says_not_enough:
                no_answer_grader.append(qid)
            if refused:
                no_answer_refusal.append(qid)
            continue
        truth[qid] = metrics.score_answer(item)["pile"] < 1.0
        grader_flag[qid] = says_not_enough
        refusal_flag[qid] = refused

    missing = []
    for qid in truth:
        if truth[qid]:
            missing.append(qid)
    print("Run:", results_name, "| filter:", act_filter, "| answerable:", len(truth),
          "| pile lacks a gold section:", len(missing), missing)
    print("")
    print("Answerable questions: does the signal flag the piles that lack a gold section?")
    print("| Signal | Flagged | Precision | Recall | Right flags | Wrong flags | Missed |")
    print("|---|---|---|---|---|---|---|")
    grader_scores = metrics.flag_scores(truth, grader_flag)
    refusal_scores = metrics.flag_scores(truth, refusal_flag)
    show_scores("Grader", grader_scores, sum(1 for q in grader_flag if grader_flag[q]), len(truth))
    show_scores("Refusal", refusal_scores, sum(1 for q in refusal_flag if refusal_flag[q]), len(truth))
    print("")
    print("Questions the law does not answer (a flag here means a retry, extra calls and a risk of a new false answer):")
    print("   grader says not enough:", len(no_answer_grader), "of", no_answer_total)
    print("   answer refused:        ", len(no_answer_refusal), "of", no_answer_total)
    print("")
    print("Targets:")
    for qid in TARGETS.get(act_id, []):
        if qid in truth:
            grade = grades[qid]["grade"]
            print("  ", qid.ljust(4), "| lacks gold:", truth[qid], "| grader flags:", grader_flag[qid],
                  "| refusal flags:", refusal_flag[qid], "| missing:", grade["missing"], "| terms:", grade["legal_terms"])
    grader_only = [q for q in truth if truth[q] and grader_flag[q] and not refusal_flag[q]]
    refusal_only = [q for q in truth if truth[q] and refusal_flag[q] and not grader_flag[q]]
    wrong_grader_flags = [q for q in truth if grader_flag[q] and not truth[q]]
    print("")
    print("Caught only by the grader:", grader_only, "| only by the refusal:", refusal_only)
    print("Grader flags on piles that DO have the gold:", wrong_grader_flags)
    print("Unreadable grader replies (counted as enough):", len(unreadable), unreadable)
    real = [grades[q] for q in grades if not grades[q]["from_cache"]]
    if len(real) > 0:
        tokens_in = sum(g["input_tokens"] or 0 for g in real) / len(real)
        tokens_out = sum(g["output_tokens"] or 0 for g in real) / len(real)
        print("Grader cost per question: %.0f input + %.0f output tokens (%d real calls)" % (tokens_in, tokens_out, len(real)))


def main():
    act_id = "labour"
    words = []
    for argument in sys.argv[1:]:
        if argument.startswith("act="):
            act_id = argument.split("=", 1)[1]
        elif "=" not in argument:
            words.append(argument)
    if act_id not in config.ACTS:
        raise SystemExit("Unknown act: " + act_id)
    if len(words) == 2 and words[0] == "report":
        report(words[1], act_id)
    elif len(words) == 1:
        grade_run(words[0], act_id)
    else:
        print("Usage: python src/grade_piles.py <results name> act=labour|constitution")
        print("       python src/grade_piles.py report <results name> act=labour|constitution")


if __name__ == "__main__":
    main()
