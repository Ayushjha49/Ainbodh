# Stage 4.8: the ONE run of the system on the blind Labour Half A questions (19 Gemini calls).
#
# Usage:
#   python src/blind_half_a.py check   free: only checks that the labels are finished (no models, no Gemini)
#   python src/blind_half_a.py run     the one real run
#   python src/blind_half_a.py rescore free: the saved answers scored again with the RE-CHECKED labels
#                                      (eval/blind/labour_half_a_labels_rechecked.csv), next to the
#                                      frozen labels. The frozen numbers stay the headline.
#
# Rules it enforces:
# - It refuses to run until every row of eval/blind/labour_half_a_labels.csv is labelled
#   (same checks as the Constitution weight check), and until that file is committed,
#   so the labels are fixed in git before any answer is seen.
# - Half A is run once. The answers go to eval/blind/answers_half_a.json, saved after each one.
#   If the run stops part way (quota, timeout), "run" again finishes only the missing questions.
#   Once all 19 are answered it never calls Gemini again: it only prints the saved summary.
# - It uses the current default pipeline: Labour filter, rrf, default rules, top 10, cache off.
# - It prints only writer, line and numbers, never a question or an answer.
# Half B is never read here.
#
# The same run for the 37 blind Constitution questions (a practice set since 27 Dec 2026, log Step 50):
#   python src/blind_half_a.py check constitution | run constitution
# Constitution filter, its default rules, answers in eval/blind/answers_constitution_blind.json.

import datetime
import json
import os
import subprocess
import sys

import blind_weight_check
import config
import corpus
import label_blind
import metrics

LABELS_PATH = os.path.join(config.EVAL_DIR, "blind", "labour_half_a_labels.csv")
ANSWERS_PATH = os.path.join(config.EVAL_DIR, "blind", "answers_half_a.json")
ACT = "labour"
MODE = "rrf"
# The question sets this script can run: labels file, answers file, the law, a name for the output
SETS = {
    "labour": {"labels": LABELS_PATH, "answers": ANSWERS_PATH, "name": "Blind Labour Half A"},
    "constitution": {"labels": os.path.join(config.EVAL_DIR, "blind", "constitution_labels.csv"),
                     "answers": os.path.join(config.EVAL_DIR, "blind", "answers_constitution_blind.json"),
                     "name": "Blind Constitution (practice set)"},
}


def row_key(row):
    # "A:13" = writer A, line 13
    return row["writer"] + ":" + row["line"]


def load_labels(path):
    return label_blind.load_rows(path)


def load_answers(path):
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_answers(path, answers):
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as f:
        json.dump(answers, f, indent=2, ensure_ascii=False)
    os.replace(temporary, path)


def still_to_run(rows, answers):
    todo = []
    for row in rows:
        if row_key(row) not in answers:
            todo.append(row)
    return todo


def labels_changed_since_run(rows, answers, act=ACT):
    # Keys whose type or gold in the labels file differs from what was saved with the answer
    changed = []
    for row in rows:
        key = row_key(row)
        if key not in answers:
            continue
        gold = corpus.gold_text_for_results(row["gold_sections"], act, act)
        if (answers[key]["type"] != row["type"].strip() or answers[key]["gold"] != gold
                or answers[key].get("kind", "") != row["kind"].strip()):
            changed.append(key)
    return changed


def git_output(arguments):
    return subprocess.run(["git"] + arguments, capture_output=True, text=True, cwd=config.PROJECT_DIR).stdout.strip()


def run_info(system, act=ACT):
    changes = git_output(["status", "--porcelain", "src", "data", SETS[act]["labels"]])
    return {
        "git_commit": git_output(["rev-parse", "--short", "HEAD"]),
        "uncommitted_changes": changes != "",
        "model": config.LLM_MODEL_NAME,
        "mode": MODE,
        "top_k": config.TOP_K,
        "rules": system.rule_set,
        "rerank_weight": system.retriever.rerank_weight,
        "act_filter": act,
        "use_cache": False,
        "date": datetime.date.today().isoformat(),
    }


def run_questions(system, todo, answers, path, run, say, power_state=None, act=ACT):
    # Answers each row in todo, saving after each one. Stops at the first failure.
    # Returns how many were answered in this call.
    answered = 0
    for row in todo:
        key = row_key(row)
        try:
            output = system.answer_question(row["question"], MODE, config.TOP_K)
        except Exception as error:
            say("")
            say("Stopped at writer " + row["writer"] + " line " + row["line"] + " because the LLM call failed:")
            say(str(error))
            say("Run 'python src/blind_half_a.py run' again later: it continues with the missing questions only.")
            break
        item = {
            "writer": row["writer"],
            "line": row["line"],
            "question": row["question"],
            "type": row["type"].strip(),
            "kind": row["kind"].strip(),
            "gold": corpus.gold_text_for_results(row["gold_sections"], act, act),
            "act_filter": act,
            "retrieved": output["retrieved"],
            "answer": output["answer"],
            "prompt_words": output["prompt_words"],
            "input_tokens": output["input_tokens"],
            "output_tokens": output["output_tokens"],
            "thinking_tokens": output["thinking_tokens"],
            "search_seconds": round(output["search_seconds"], 3),
            "rerank_seconds": round(output["rerank_seconds"], 3),
            "retrieve_seconds": round(output["retrieve_seconds"], 3),
            "llm_seconds": round(output["llm_seconds"], 3),
            "wait_seconds": round(output["wait_seconds"], 3),
            "from_cache": output["from_cache"],
            "run": run,
        }
        if power_state is not None:
            item["power"] = power_state()
        answers[key] = item
        save_answers(path, answers)
        answered = answered + 1
        say("answered " + str(len(answers)) + " | writer " + row["writer"] + " line " + row["line"])
    return answered


def per_kind_lines(rows, answers):
    # A table per question kind, from the saved answers. Numbers only.
    lines = ["| Kind | Questions | Answerable | Gold in pile | Cited | Wrongly refused | Not in the Act, refused |",
             "|---|---|---|---|---|---|---|"]
    for kind in label_blind.KINDS:
        scores = []
        for row in rows:
            key = row_key(row)
            if key in answers and answers[key].get("kind", "") == kind:
                scores.append((key, metrics.score_answer(answers[key])))
        if len(scores) == 0:
            continue
        summary = metrics.summarize_scores(scores)
        pile = "-"
        cited = "-"
        if summary["answerable"] > 0:
            pile = str(round(summary["in_pile"], 3))
            cited = str(round(summary["cited"], 3))
        lines.append("| " + kind + " | " + str(len(scores)) + " | " + str(summary["answerable"]) + " | " + pile
                     + " | " + cited + " | " + str(len(summary["wrong_refusals"]))
                     + " | " + str(summary["no_answer_refused"]) + " of " + str(summary["no_answer_total"]) + " |")
    return lines


def summary_lines(rows, answers, name="Blind Labour Half A"):
    # Numbers only: never a question or an answer
    scores = []
    review = []
    for row in rows:
        key = row_key(row)
        if key not in answers:
            continue
        scores.append((key, metrics.score_answer(answers[key])))
        if metrics.needs_review(answers[key]):
            review.append(key)
    summary = metrics.summarize_scores(scores)
    lines = []
    lines.append(name + ": " + str(len(scores)) + " of " + str(len(rows)) + " answered"
                 + " | answerable: " + str(summary["answerable"])
                 + " | not answered by the Act: " + str(summary["no_answer_total"]))
    if summary["answerable"] > 0:
        lines.append("Gold in pile: " + str(round(summary["in_pile"], 3))
                     + " | cited: " + str(round(summary["cited"], 3))
                     + " | MRR: " + str(round(summary["mrr"], 3)))
    lines.append("Wrongly refused: " + (", ".join(summary["wrong_refusals"]) or "none"))
    lines.append("Not in the Act, refused: " + str(summary["no_answer_refused"]) + " of " + str(summary["no_answer_total"])
                 + (" | answered anyway: " + ", ".join(summary["no_answer_answered"]) if summary["no_answer_answered"] else ""))
    lines.append("Needs a human look (answer without every gold cited, or answers a no-answer question): "
                 + (", ".join(review) or "none"))
    lines.append("")
    lines.append("Per question kind:")
    for line in per_kind_lines(rows, answers):
        lines.append(line)
    items = []
    for key, score in scores:
        if not answers[key]["from_cache"]:
            items.append(answers[key])
    if len(items) > 0:
        speed = metrics.latency_and_tokens(items)
        total = speed["seconds"]["total"]
        lines.append("Latency without retry waits: p50 " + str(total["p50"]) + " s | p95 " + str(total["p95"]) + " s"
                     + " (" + str(speed["skipped_for_waits"]) + " skipped for waits)")
    return lines


def with_labels(rows, answers):
    # A copy of the saved answers, with type, kind and gold taken from these label rows
    copied = {}
    for row in rows:
        key = row_key(row)
        item = dict(answers[key])
        item["type"] = row["type"].strip()
        item["kind"] = row["kind"].strip()
        item["gold"] = corpus.gold_text_for_results(row["gold_sections"], ACT, ACT)
        copied[key] = item
    return copied


def side_by_side_lines(rows_frozen, rows_rechecked, answers):
    # Frozen vs re-checked scores of the same saved answers. Numbers, writer and line only.
    columns = []
    for rows in [rows_frozen, rows_rechecked]:
        labelled = with_labels(rows, answers)
        scores = []
        review = []
        for row in rows:
            key = row_key(row)
            scores.append((key, metrics.score_answer(labelled[key])))
            if metrics.needs_review(labelled[key]):
                review.append(key)
        summary = metrics.summarize_scores(scores)
        summary["review"] = review
        columns.append(summary)

    def number(value):
        return str(round(value, 3))

    lines = ["| Half A (same 19 answers) | Frozen labels (headline) | Re-checked labels |", "|---|---|---|"]
    lines.append("| Answerable | " + str(columns[0]["answerable"]) + " | " + str(columns[1]["answerable"]) + " |")
    for name, label in [("in_pile", "Gold in pile"), ("cited", "Gold cited"), ("mrr", "MRR")]:
        lines.append("| " + label + " | " + number(columns[0][name]) + " | " + number(columns[1][name]) + " |")
    lines.append("| Wrongly refused | " + str(len(columns[0]["wrong_refusals"])) + " " + str(columns[0]["wrong_refusals"])
                 + " | " + str(len(columns[1]["wrong_refusals"])) + " " + str(columns[1]["wrong_refusals"]) + " |")
    lines.append("| Not in the Act, refused | " + str(columns[0]["no_answer_refused"]) + " of " + str(columns[0]["no_answer_total"])
                 + " | " + str(columns[1]["no_answer_refused"]) + " of " + str(columns[1]["no_answer_total"]) + " |")
    lines.append("| Needs a human look | " + str(columns[0]["review"]) + " | " + str(columns[1]["review"]) + " |")
    return lines


def change_lines(rows_frozen, rows_rechecked):
    # What changed, per question: type and gold only (the reason text is not printed)
    lines = []
    for frozen_row, row in zip(rows_frozen, rows_rechecked):
        parts = []
        if row["type"].strip() != frozen_row["type"].strip():
            parts.append("type " + frozen_row["type"] + " -> " + row["type"])
        if row["gold_sections"].strip() != frozen_row["gold_sections"].strip():
            parts.append("gold " + (frozen_row["gold_sections"] or "(none)") + " -> " + (row["gold_sections"] or "(none)"))
        if len(parts) > 0:
            lines.append("   " + row_key(row) + ": " + " | ".join(parts))
    return lines


def rescore(section_by_key):
    if not os.path.exists(label_blind.RECHECK_PATH):
        raise SystemExit("No re-checked labels yet: run python src/label_blind.py recheck")
    rows_frozen = load_labels(LABELS_PATH)
    rows_rechecked = load_labels(label_blind.RECHECK_PATH)
    problems = label_blind.recheck_problems(rows_rechecked, rows_frozen)
    problems = problems + blind_weight_check.check_labels(rows_rechecked, section_by_key, ACT)
    if len(problems) > 0:
        print("Re-check not finished:", len(problems), "problem(s).")
        for problem in problems:
            print("  ", problem)
        sys.exit(1)
    answers = load_answers(ANSWERS_PATH)
    if len(answers) != len(rows_frozen):
        raise SystemExit("The Half A run is not complete.")
    changes = change_lines(rows_frozen, rows_rechecked)
    print("Labels changed in the re-check:", len(changes), "of", len(rows_frozen))
    for line in changes:
        print(line)
    print("")
    for line in side_by_side_lines(rows_frozen, rows_rechecked, answers):
        print(line)
    print("")
    print("Per question kind, re-checked labels:")
    for line in per_kind_lines(rows_rechecked, with_labels(rows_rechecked, answers)):
        print(line)


def main(arguments):
    usage = "Usage: python src/blind_half_a.py check | run | rescore   (or: check constitution | run constitution)"
    if len(arguments) not in [1, 2] or arguments[0] not in ["check", "run", "rescore"]:
        raise SystemExit(usage)
    act = ACT
    if len(arguments) == 2:
        if arguments[1] != "constitution" or arguments[0] == "rescore":
            raise SystemExit(usage)
        act = "constitution"
    labels_path = SETS[act]["labels"]
    answers_path = SETS[act]["answers"]
    rows = load_labels(labels_path)
    pieces, vectors, section_by_key = corpus.load_act_data(act)
    if arguments[0] == "rescore":
        rescore(section_by_key)
        return
    problems = blind_weight_check.check_labels(rows, section_by_key, act)
    if len(problems) > 0:
        print("Not ready:", len(problems), "problem(s) in", len(rows), "rows. Finish the labels first.")
        for problem in problems:
            print("  ", problem)
        sys.exit(1)
    answerable = 0
    for row in rows:
        if row["type"].strip() != "not_in_act":
            answerable = answerable + 1
    print("Labels ready:", len(rows), "questions |", answerable, "answerable |", len(rows) - answerable, "not in the Act")
    kind_counts = []
    for kind in label_blind.KINDS:
        count = 0
        for row in rows:
            if row["kind"].strip() == kind:
                count = count + 1
        kind_counts.append(kind + " " + str(count))
    print("Kinds:", ", ".join(kind_counts))

    answers = load_answers(answers_path)
    changed = labels_changed_since_run(rows, answers, act)
    if len(changed) > 0:
        print("WARNING: labels changed after these answers were saved:", ", ".join(changed))
        print("The summary below uses the labels saved with the answers.")
    todo = still_to_run(rows, answers)

    if arguments[0] == "check":
        if git_output(["status", "--porcelain", labels_path]) != "":
            print("The labels file has uncommitted changes: commit it before 'run'.")
        print("Already answered:", len(answers), "| still to run:", len(todo), "(Gemini calls)")
        return

    if len(todo) == 0:
        print(SETS[act]["name"] + " has already been run once (" + str(len(answers)) + " answers in " + answers_path + ").")
        print("It is never run again. Saved results:")
        for line in summary_lines(rows, answers, SETS[act]["name"]):
            print(line)
        return
    if git_output(["status", "--porcelain", labels_path]) != "":
        raise SystemExit("Commit " + labels_path + " first, so the labels are fixed before any answer is seen.")

    # Loaded only for a real run, so "check" never needs the models or the key
    import pipeline
    import time_retrieval
    print("The one run of " + SETS[act]["name"] + ":", len(todo), "Gemini calls (" + str(len(answers)) + " already answered). Cache off.")
    system = pipeline.load_pipeline(MODE, config.LLM_MODEL_NAME, use_cache=False, act_filter=act,
                                    timeout_waits=config.EVAL_TIMEOUT_WAITS_SECONDS,
                                    timeout_seconds=config.EVAL_GEMINI_TIMEOUT_SECONDS)
    system.warm_up(MODE, config.TOP_K)
    run_questions(system, todo, answers, answers_path, run_info(system, act), print, time_retrieval.power_state, act)
    print("")
    for line in summary_lines(rows, answers, SETS[act]["name"]):
        print(line)


if __name__ == "__main__":
    main(sys.argv[1:])
