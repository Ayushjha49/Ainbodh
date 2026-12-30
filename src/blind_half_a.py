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
#
# Practice-set experiments (plan "Practice-set fixes"; the first runs above are the baselines):
#   python src/blind_half_a.py dry rules=partial [constitution]    free: rebuild every prompt without Gemini
#                                    and check the sections sent equal the baseline run's
#   python src/blind_half_a.py run rules=partial [constitution]    the experiment run (one per rule set);
#                                    answers in answers_half_a_partial.json / answers_constitution_blind_partial.json
#   python src/blind_half_a.py compare rules=partial               free: baseline vs experiment on all 56,
#                                    rules A1 and A2 of the decision rule, and the changed answers for A3
# Fix 2 (send 15 sections instead of 10, default rules): use top=15 instead of rules=NAME, e.g.
#   python src/blind_half_a.py dry top=15 [constitution] | run top=15 [constitution] | compare top=15
#   answers in answers_half_a_top15.json / answers_constitution_blind_top15.json; its own A1 and A4.
# Model experiment (a stronger Gemini model, everything else the same): use model=NAME, e.g.
#   python src/blind_half_a.py dry model=gemini-3.8-flash [constitution] | run model=... | compare model=...
#   answers in answers_half_a_gemini-3.8-flash.json / answers_constitution_blind_gemini-3.8-flash.json.
#   model=gemini-3.8-flash-low: the same model with thinking_level "low" (a second change, judged on its own).
# Fix 3 (rule fixed 28 Dec 2026): rules=careful, Labour only (dry / run / compare rules=careful).
# R1 Stage 2 (query rewrite, plan "Retrieval experiments"; 29 Dec 2026): rewrite=saved, both laws.
#   The question and its SAVED Stage 1 rewrite (eval/blind/rewrites_*.json, practice_retrieval.py) are
#   searched and fused (pipeline mode "rewrite"); no rewrite call is made here.
#   dry / run / compare rewrite=saved; answers in answers_half_a_rewrite.json / answers_constitution_blind_rewrite.json.
# Stronger model + saved R1 rewrites (plan, rule fixed 29 Dec 2026; TWO changes, labelled as such):
#   model=gemini-3.5-flash-lite-rewrite = gemini-3.5-flash-lite answering, searched with the saved R1 rewrites.
#   dry checks that every prompt equals the R1 answer run's (sections and words); compare adds A0 and the
#   reported comparison with the R1 answers. Answers in answers_half_a_gemini-3.5-flash-lite-rewrite.json etc.
# An experiment changes one thing: rules=, top=, model= and rewrite=saved are never used together
# (the one planned exception is the model entry above that carries "rewrite": True).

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
# The saved Stage 1 rewrites of the practice questions (written by practice_retrieval.py)
PRACTICE_REWRITES = {
    "labour": os.path.join(config.EVAL_DIR, "blind", "rewrites_half_a.json"),
    "constitution": os.path.join(config.EVAL_DIR, "blind", "rewrites_constitution_blind.json"),
}
# R1.1 thresholds, checked again on the answer run's own piles (R1.A0)
REWRITE_PILE_NEEDED = {"labour": 0.60, "constitution": 0.80}


def load_practice_rewrites(act, rows):
    # {row key: saved rewrite record}; every row must have one
    rewrites = {}
    if os.path.exists(PRACTICE_REWRITES[act]):
        with open(PRACTICE_REWRITES[act], "r", encoding="utf-8") as f:
            rewrites = json.load(f)
    for row in rows:
        key = row_key(row)
        if key not in rewrites or rewrites[key]["question"] != row["question"]:
            raise SystemExit("No saved rewrite for writer " + row["writer"] + " line " + row["line"]
                             + ": run python src/practice_retrieval.py rewrite first.")
    return rewrites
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


def run_info(system, act=ACT, top_k=config.TOP_K, model_name=config.LLM_MODEL_NAME, thinking_level=None):
    changes = git_output(["status", "--porcelain", "src", "data", SETS[act]["labels"]])
    return {
        "git_commit": git_output(["rev-parse", "--short", "HEAD"]),
        "uncommitted_changes": changes != "",
        "model": model_name,
        "thinking_level": thinking_level,
        "mode": MODE,
        "top_k": top_k,
        "rules": system.rule_set,
        "rerank_weight": system.retriever.rerank_weight,
        "act_filter": act,
        "use_cache": False,
        "date": datetime.date.today().isoformat(),
    }


def run_questions(system, todo, answers, path, run, say, power_state=None, act=ACT, top_k=config.TOP_K, rewrites=None):
    # rewrites = the saved Stage 1 rewrites (R1 Stage 2): each question is searched with its rewrite too
    # Answers each row in todo, saving after each one. Stops at the first failure.
    # Returns how many were answered in this call.
    answered = 0
    for row in todo:
        key = row_key(row)
        try:
            if rewrites is None:
                output = system.answer_question(row["question"], MODE, top_k)
            else:
                output = system.answer_question(row["question"], "rewrite", top_k,
                                                rewrite_query=rewrites[key]["rewrite"]["query"])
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
        if rewrites is not None:
            # The saved rewrite call this answer used (made in Stage 1); A4 adds its tokens and time
            saved = rewrites[key]
            item["rewrite"] = {"query": saved["rewrite"]["query"], "input_tokens": saved["input_tokens"],
                               "output_tokens": saved["output_tokens"], "llm_seconds": saved["llm_seconds"],
                               "wait_seconds": saved["wait_seconds"]}
        if power_state is not None:
            item["power"] = power_state()
        answers[key] = item
        save_answers(path, answers)
        answered = answered + 1
        say("answered " + str(len(answers)) + " | writer " + row["writer"] + " line " + row["line"])
    return answered


def exit_status(rows, answers):
    # 0 when every question has an answer, 1 when the run stopped on a failure with questions left,
    # so "run ... && run ... constitution" does not start the second run after the first gave up
    if len(still_to_run(rows, answers)) > 0:
        return 1
    return 0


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


def answers_path_for(act, experiment):
    # The baseline run's file, or "<baseline>_<experiment>.json" (experiment = a rule set or "top15")
    if experiment is None:
        return SETS[act]["answers"]
    return SETS[act]["answers"][:-len(".json")] + "_" + experiment + ".json"


def is_top_experiment(experiment):
    # "top15" = fix 2, more sections with the default rules
    return experiment is not None and experiment.startswith("top")


# Model experiments: name -> the Gemini model and its thinking level (None = the model's default).
# Lowest level for gemini-3.8-flash is "low" ("minimal" is not supported; Google's docs, checked 28 Dec 2026).
MODEL_EXPERIMENTS = {
    "gemini-3.8-flash": {"model": "gemini-3.8-flash", "thinking_level": None},
    "gemini-3.8-flash-low": {"model": "gemini-3.8-flash", "thinking_level": "low"},
    # Two changes on purpose (plan, 29 Dec 2026): this model AND the saved R1 rewrites; default thinking (minimal)
    "gemini-3.5-flash-lite-rewrite": {"model": "gemini-3.5-flash-lite", "thinking_level": None, "rewrite": True},
    # Learning check only (plan, 29 Dec 2026): the same two changes with gemini-3-flash-preview (default thinking: high).
    # It can never become the default, whatever its result.
    "gemini-3-flash-preview-rewrite": {"model": "gemini-3-flash-preview", "thinking_level": None, "rewrite": True,
                                       "learning_check_only": True},
}


def uses_saved_rewrites(experiment):
    # True for R1 ("rewrite") and for a model experiment that also searches with the saved rewrites
    if experiment == "rewrite":
        return True
    return is_model_experiment(experiment) and MODEL_EXPERIMENTS[experiment].get("rewrite", False)


def is_model_experiment(experiment):
    return experiment in MODEL_EXPERIMENTS


# Experiments that run on one law only; the others run on both practice sets
ONE_LAW_EXPERIMENTS = {"careful": "labour"}


def acts_for(experiment):
    if experiment in ONE_LAW_EXPERIMENTS:
        return [ONE_LAW_EXPERIMENTS[experiment]]
    return ["labour", "constitution"]


def needs_relabel(before_item, after_item, experiment):
    # Which practice answers go into the hidden relabel.
    # Model experiment: every question where at least one run answered (nearly every text changes).
    # Other experiments: the outcome (refused or the cited sections) changed.
    # careful (fix 3): the same, since its gain shows inside answers with the same citations.
    if is_model_experiment(experiment) or experiment == "careful":
        return not (metrics.is_clean_refusal(before_item["answer"]) and metrics.is_clean_refusal(after_item["answer"]))
    return outcome(before_item) != outcome(after_item)


def gold_cited_change(rows, before, after):
    # Among the answerable rows: (keys citing more gold groups than in the baseline, keys citing fewer)
    more = []
    fewer = []
    for row in rows:
        if row["type"].strip() == "not_in_act":
            continue
        key = row_key(row)
        cited_before = metrics.score_answer(before[key])["cited"]
        cited_after = metrics.score_answer(after[key])["cited"]
        if cited_after > cited_before:
            more.append(key)
        if cited_after < cited_before:
            fewer.append(key)
    return more, fewer


def average_input_tokens(rows, answers):
    total = 0
    for row in rows:
        total = total + answers[row_key(row)]["input_tokens"]
    return total / len(rows)


def outcome(item):
    # "refused" or the sorted cited sections: what A3 compares between two runs
    if metrics.is_clean_refusal(item["answer"]):
        return "refused"
    return ", ".join(sorted(metrics.cited_units(item["answer"], item["act_filter"])))


def compare_lines(sets, experiment="partial"):
    # sets = [(name, rows, baseline answers, experiment answers)]. Numbers, writer and line only.
    # A1 and A4 depend on the experiment: the partial rule sets (fix 1) or topN (fix 2, plan "Practice-set fixes").
    lines = []
    total_wrong = [0, 0]
    total_no_answer = [0, 0, 0]
    changed = []
    for name, rows, before, after in sets:
        summaries = []
        for answers in [before, after]:
            scores = []
            for row in rows:
                key = row_key(row)
                scores.append((key, metrics.score_answer(answers[key])))
            summaries.append(metrics.summarize_scores(scores))
        lines.append("| " + name + " | baseline | experiment |")
        lines.append("|---|---|---|")
        for field, label in [("in_pile", "Gold in pile"), ("cited", "Gold cited")]:
            lines.append("| " + label + " | " + str(round(summaries[0][field], 3)) + " | " + str(round(summaries[1][field], 3)) + " |")
        lines.append("| Wrongly refused | " + str(len(summaries[0]["wrong_refusals"])) + " " + str(summaries[0]["wrong_refusals"])
                     + " | " + str(len(summaries[1]["wrong_refusals"])) + " " + str(summaries[1]["wrong_refusals"]) + " |")
        lines.append("| Not in the law, refused | " + str(summaries[0]["no_answer_refused"]) + " of " + str(summaries[0]["no_answer_total"])
                     + " | " + str(summaries[1]["no_answer_refused"]) + " of " + str(summaries[1]["no_answer_total"]) + " |")
        lines.append("")
        total_wrong[0] = total_wrong[0] + len(summaries[0]["wrong_refusals"])
        total_wrong[1] = total_wrong[1] + len(summaries[1]["wrong_refusals"])
        total_no_answer[0] = total_no_answer[0] + summaries[0]["no_answer_refused"]
        total_no_answer[1] = total_no_answer[1] + summaries[1]["no_answer_refused"]
        total_no_answer[2] = total_no_answer[2] + summaries[1]["no_answer_total"]
        for row in rows:
            key = row_key(row)
            if needs_relabel(before[key], after[key], experiment):
                changed.append(key + " (" + (outcome(before[key]) or "no citation") + " -> " + (outcome(after[key]) or "no citation") + ")")
    if is_top_experiment(experiment):
        return lines + top_rule_lines(sets, total_wrong, total_no_answer, changed)
    if is_model_experiment(experiment):
        return lines + model_rule_lines(sets, experiment, total_wrong, total_no_answer, changed)
    if experiment == "careful":
        return lines + careful_rule_lines(sets, total_wrong, changed)
    if experiment == "rewrite":
        return lines + rewrite_rule_lines(sets, total_wrong, total_no_answer, changed)
    if experiment == "combine":
        return lines + combine_rule_lines(sets, total_wrong, total_no_answer, changed)
    # How often the experiment's answers carry the fixed "rest of this question" sentence (partial2); reported only
    lines.append("Answers with the fixed sentence \"The provided sections do not answer the rest of this question.\""
                 + " (reported, not part of the rule):")
    for name, rows, before, after in sets:
        counts = {"before": [0, 0], "after": [0, 0]}   # [with the sentence, answered]
        for row in rows:
            for which, answers in [("before", before), ("after", after)]:
                answer = answers[row_key(row)]["answer"]
                if not metrics.is_clean_refusal(answer):
                    counts[which][1] = counts[which][1] + 1
                    if metrics.has_partial_note(answer):
                        counts[which][0] = counts[which][0] + 1
        lines.append("   " + name + ": baseline " + str(counts["before"][0]) + " of " + str(counts["before"][1])
                     + " answered | experiment " + str(counts["after"][0]) + " of " + str(counts["after"][1]) + " answered")
    a1 = total_wrong[1] <= 15
    a2 = total_no_answer[1] == total_no_answer[2]
    lines.append("A1 wrong refusals on the answerable practice questions: " + str(total_wrong[0]) + " -> " + str(total_wrong[1])
                 + " (needs 15 or fewer): " + ("PASS" if a1 else "FAIL"))
    lines.append("A2 questions the law does not answer, refused: " + str(total_no_answer[1]) + " of " + str(total_no_answer[2])
                 + " (needs all): " + ("PASS" if a2 else "FAIL"))
    lines.append("A3 needs the hidden relabel of every changed answer (" + str(len(changed)) + "): none worse, none harmful.")
    for one in changed:
        lines.append("   " + one)
    return lines


def model_rule_lines(sets, model_name, total_wrong, total_no_answer, changed):
    # A1, A2, A5 and the answers for the hidden relabel (A3, A4) of the model experiment (rule fixed 27 Dec 2026)
    lines = []
    usage = {}
    rewrite_input = []
    rewrite_output = []
    for which in ["before", "after"]:
        usage[which] = {"input": [], "output": [], "thinking": [], "seconds": []}
    for name, rows, before, after in sets:
        for row in rows:
            key = row_key(row)
            for which, answers in [("before", before), ("after", after)]:
                item = answers[key]
                usage[which]["input"].append(item["input_tokens"] or 0)
                usage[which]["output"].append(item["output_tokens"] or 0)
                usage[which]["thinking"].append(item.get("thinking_tokens") or 0)
                # llm_seconds includes the waits between retries; the rule leaves waits out
                seconds = item["retrieve_seconds"] + item["llm_seconds"] - item.get("wait_seconds", 0.0)
                if which == "after" and "rewrite" in item:
                    # the saved rewrite call this answer's search used: its time without waits
                    seconds = seconds + item["rewrite"]["llm_seconds"] - item["rewrite"]["wait_seconds"]
                    rewrite_input.append(item["rewrite"]["input_tokens"] or 0)
                    rewrite_output.append(item["rewrite"]["output_tokens"] or 0)
                usage[which]["seconds"].append(seconds)
    prices = {"before": config.PRICE_PER_MILLION[config.LLM_MODEL_NAME],
              "after": config.PRICE_PER_MILLION[MODEL_EXPERIMENTS[model_name]["model"]]}
    cost = {}
    p50 = {}
    for which in ["before", "after"]:
        cost[which] = metrics.cost_per_thousand_queries(usage[which]["input"], usage[which]["output"],
                                                        usage[which]["thinking"], prices[which])
        if which == "after" and len(rewrite_input) > 0:
            # the rewrites were made by the current model (flash-lite 3.1), so they are priced as that model
            rewrite_cost = metrics.cost_per_thousand_queries(rewrite_input, rewrite_output, [0] * len(rewrite_input),
                                                             config.PRICE_PER_MILLION[config.LLM_MODEL_NAME])
            lines.append("Saved rewrite call, added to the experiment: cost per 1,000 questions $" + str(round(rewrite_cost, 2)))
            cost[which] = cost[which] + rewrite_cost
        p50[which] = metrics.percentile(usage[which]["seconds"], 50)
        lines.append("Tokens per question, " + which + ": input " + str(round(metrics.average(usage[which]["input"])))
                     + " | output " + str(round(metrics.average(usage[which]["output"])))
                     + " | thinking " + str(round(metrics.average(usage[which]["thinking"])))
                     + " | cost per 1,000 questions $" + str(round(cost[which], 2))
                     + " | p50 " + str(round(p50[which], 1)) + " s, p95 "
                     + str(round(metrics.percentile(usage[which]["seconds"], 95), 1)) + " s")
    retried = 0
    for name, rows, before, after in sets:
        for row in rows:
            if after[row_key(row)].get("wait_seconds", 0.0) > 0:
                retried = retried + 1
    lines.append("Answers that needed a wait and retry (timeout, 503 or 429), reported only: " + str(retried))
    a1 = total_wrong[1] <= 15
    a2 = total_no_answer[1] == total_no_answer[2]
    a5 = cost["after"] <= 10 and p50["after"] <= 6
    lines.append("A1 wrong refusals on the answerable practice questions: " + str(total_wrong[0]) + " -> " + str(total_wrong[1])
                 + " (needs 15 or fewer): " + ("PASS" if a1 else "FAIL"))
    lines.append("A2 questions the law does not answer, refused: " + str(total_no_answer[1]) + " of " + str(total_no_answer[2])
                 + " (needs all): " + ("PASS" if a2 else "FAIL"))
    with_rewrite = ""
    if len(rewrite_input) > 0:
        with_rewrite = " (saved rewrite call included)"
    lines.append("A5 cost at most $10 per 1,000 questions and p50 at most 6 s" + with_rewrite + ": " + ("PASS" if a5 else "FAIL"))
    lines.append("A3 and A4 need the hidden relabel of every question where either run answered (" + str(len(changed))
                 + "): none worse, none newly harmful, at least 3 more Correct & supported.")
    for one in changed:
        lines.append("   " + one)
    return lines


def r1_reference_lines(sets):
    # sets = [(name, rows, R1 rewrite answers, experiment answers)]: the model + rewrite experiment against
    # R1's flash-lite answers with the same searches. A0 = the sections sent are identical; the rest is reported only.
    lines = ["Against R1's flash-lite rewrite answers (A0, then reported only: how much is the model alone):"]
    a0 = True
    for name, rows, r1, after in sets:
        same = 0
        summaries = []
        for answers in [r1, after]:
            scores = []
            for row in rows:
                scores.append((row_key(row), metrics.score_answer(answers[row_key(row)])))
            summaries.append(metrics.summarize_scores(scores))
        for row in rows:
            key = row_key(row)
            if r1[key]["retrieved"] == after[key]["retrieved"] and r1[key]["prompt_words"] == after[key]["prompt_words"]:
                same = same + 1
        if same != len(rows):
            a0 = False
        more, fewer = gold_cited_change(rows, r1, after)
        lines.append("   " + name + ": prompts identical " + str(same) + " of " + str(len(rows))
                     + " | gold in pile " + str(round(summaries[0]["in_pile"], 3)) + " -> " + str(round(summaries[1]["in_pile"], 3))
                     + " | gold cited " + str(round(summaries[0]["cited"], 3)) + " -> " + str(round(summaries[1]["cited"], 3))
                     + " | wrongly refused " + str(len(summaries[0]["wrong_refusals"])) + " -> " + str(len(summaries[1]["wrong_refusals"]))
                     + " | citing more gold " + str(len(more)) + ", fewer " + str(len(fewer)))
    lines.append("A0 sections and prompts identical to the R1 answer run: " + ("PASS" if a0 else "FAIL"))
    return lines


def rewrite_rule_lines(sets, total_wrong, total_no_answer, changed):
    # R1 Stage 2 (rule fixed 28 Dec 2026, changed by Ayush 29 Dec to reuse the saved rewrites):
    # A0 piles, A1 net gain, A2 refusals, A4 cost and p50 with the rewrite call, and the changed answers for A3
    lines = []
    a0 = True
    more = []
    fewer = []
    inputs = []
    outputs = []
    seconds = []
    for name, rows, before, after in sets:
        act = after[row_key(rows[0])]["act_filter"]
        scores = []
        for row in rows:
            key = row_key(row)
            scores.append((key, metrics.score_answer(after[key])))
            item = after[key]
            rewrite = item["rewrite"]
            inputs.append((item["input_tokens"] or 0) + (rewrite["input_tokens"] or 0))
            outputs.append((item["output_tokens"] or 0) + (rewrite["output_tokens"] or 0))
            seconds.append(item["retrieve_seconds"] + item["llm_seconds"] - item.get("wait_seconds", 0.0)
                           + rewrite["llm_seconds"] - rewrite["wait_seconds"])
        pile = metrics.summarize_scores(scores)["in_pile"]
        passed = round(pile, 3) >= REWRITE_PILE_NEEDED[act]
        a0 = a0 and passed
        lines.append("A0 " + name + " gold in pile " + str(round(pile, 3)) + " (needs at least "
                     + str(REWRITE_PILE_NEEDED[act]) + "): " + ("pass" if passed else "fail"))
        more_one, fewer_one = gold_cited_change(rows, before, after)
        more = more + more_one
        fewer = fewer + fewer_one
    cost = metrics.cost_per_thousand_queries(inputs, outputs, [0] * len(inputs),
                                             config.PRICE_PER_MILLION[config.LLM_MODEL_NAME])
    p50 = metrics.percentile(seconds, 50)
    net = len(more) - len(fewer)
    a1 = net >= 3 and total_wrong[1] <= total_wrong[0]
    a2 = total_no_answer[1] == total_no_answer[2]
    a4 = cost <= 2 and p50 <= 6
    lines.append("Questions citing more gold: " + str(len(more)) + " " + str(more) + " | citing fewer: " + str(len(fewer)) + " " + str(fewer))
    lines.append("A1 net gain " + str(net) + " (needs 3 or more) and wrong refusals " + str(total_wrong[0]) + " -> "
                 + str(total_wrong[1]) + " (needs no rise): " + ("PASS" if a1 else "FAIL"))
    lines.append("A2 questions the law does not answer, refused: " + str(total_no_answer[1]) + " of " + str(total_no_answer[2])
                 + " (needs all): " + ("PASS" if a2 else "FAIL"))
    lines.append("A4 with the rewrite call: cost per 1,000 questions $" + str(round(cost, 2)) + " (needs at most $2) | p50 "
                 + str(round(p50, 1)) + " s, p95 " + str(round(metrics.percentile(seconds, 95), 1))
                 + " s (p50 needs at most 6 s; waits left out): " + ("PASS" if a4 else "FAIL"))
    lines.append("A0 (answer-run piles meet the Stage 1 thresholds): " + ("PASS" if a0 else "FAIL"))
    lines.append("A3 needs the hidden relabel of every changed answer (" + str(len(changed)) + "): none worse, "
                 + "none harmful unless its baseline was.")
    for one in changed:
        lines.append("   " + one)
    return lines


def careful_rule_lines(sets, total_wrong, changed):
    # A3 of fix 3 (Labour only) and the questions for the hidden relabel (A1, A2); rule fixed 28 Dec 2026
    lines = []
    name, rows, before, after = sets[0]
    cited = []
    words = {"before": [], "after": []}
    output_tokens = {"before": [], "after": []}
    for which, answers in [("before", before), ("after", after)]:
        scores = []
        for row in rows:
            key = row_key(row)
            scores.append((key, metrics.score_answer(answers[key])))
            words[which].append(len(answers[key]["answer"].split()))
            output_tokens[which].append(answers[key]["output_tokens"] or 0)
        cited.append(metrics.summarize_scores(scores)["cited"])
    price = config.PRICE_PER_MILLION[config.LLM_MODEL_NAME]
    for which, answers in [("before", before), ("after", after)]:
        inputs = []
        thinking = []
        for row in rows:
            inputs.append(answers[row_key(row)]["input_tokens"] or 0)
            thinking.append(answers[row_key(row)].get("thinking_tokens") or 0)
        cost = metrics.cost_per_thousand_queries(inputs, output_tokens[which], thinking, price)
        lines.append("Reported, " + which + ": answer words " + str(round(metrics.average(words[which])))
                     + " | output tokens " + str(round(metrics.average(output_tokens[which])))
                     + " | cost per 1,000 questions $" + str(round(cost, 2)))
    a3 = total_wrong[1] <= 8 and round(cited[1], 3) >= 0.351
    lines.append("A3 wrong refusals " + str(total_wrong[0]) + " -> " + str(total_wrong[1]) + " (needs 8 or fewer) and gold cited "
                 + str(round(cited[0], 3)) + " -> " + str(round(cited[1], 3)) + " (needs at least 0.351): " + ("PASS" if a3 else "FAIL"))
    lines.append("A1 and A2 need the hidden relabel of every question where either run answered (" + str(len(changed))
                 + "): at least 2 more Correct & supported, none worse, none newly harmful.")
    for one in changed:
        lines.append("   " + one)
    return lines


def combine_rule_lines(sets, total_wrong, total_no_answer, changed):
    # v2 fix 2 (rule fixed 30 Dec 2026, gain added before any run): A1 wrong refusals fall by at least 2,
    # A2 all refused, A3 and A4 need the hidden relabel
    lines = []
    for name, rows, before, after in sets:
        words = {"before": [], "after": []}
        for row in rows:
            key = row_key(row)
            for which, answers in [("before", before), ("after", after)]:
                if not metrics.is_clean_refusal(answers[key]["answer"]):
                    words[which].append(len(answers[key]["answer"].split()))
        lines.append("Reported, " + name + ": words per answered question " + str(round(metrics.average(words["before"])))
                     + " -> " + str(round(metrics.average(words["after"]))))
    a1 = total_wrong[1] <= total_wrong[0] - COMBINE_FEWER_REFUSALS
    a2 = total_no_answer[1] == total_no_answer[2]
    lines.append("A1 wrong refusals on the answerable practice questions: " + str(total_wrong[0]) + " -> " + str(total_wrong[1])
                 + " (needs " + str(total_wrong[0] - COMBINE_FEWER_REFUSALS) + " or fewer): " + ("PASS" if a1 else "FAIL"))
    lines.append("A2 questions the law does not answer, refused: " + str(total_no_answer[1]) + " of " + str(total_no_answer[2])
                 + " (needs all): " + ("PASS" if a2 else "FAIL"))
    lines.append("A3 and A4 need the hidden relabel of every changed answer (" + str(len(changed)) + "): none worse, "
                 + "none harmful unless its baseline was, at least 2 more Correct & supported.")
    for one in changed:
        lines.append("   " + one)
    return lines


# v2 fix 2 gain requirement (Ayush, 30 Dec 2026, before any run): at least 2 fewer wrong refusals
COMBINE_FEWER_REFUSALS = 2


def top_rule_lines(sets, total_wrong, total_no_answer, changed):
    # A1, A2, A4 and the changed answers for fix 2 (rule fixed 27 Dec 2026 before it was built)
    lines = []
    more = []
    fewer = []
    a4 = True
    for name, rows, before, after in sets:
        more_one, fewer_one = gold_cited_change(rows, before, after)
        more = more + more_one
        fewer = fewer + fewer_one
        tokens_before = average_input_tokens(rows, before)
        tokens_after = average_input_tokens(rows, after)
        ratio = tokens_after / tokens_before
        if ratio > 1.6:
            a4 = False
        lines.append("Input tokens per question, " + name + ": " + str(round(tokens_before)) + " -> " + str(round(tokens_after))
                     + " (" + str(round(ratio, 2)) + " x)")
    net = len(more) - len(fewer)
    a1 = net >= 3 and total_wrong[1] <= total_wrong[0]
    a2 = total_no_answer[1] == total_no_answer[2]
    lines.append("Questions citing more gold: " + str(len(more)) + " " + str(more) + " | citing fewer: " + str(len(fewer)) + " " + str(fewer))
    lines.append("A1 net gain " + str(net) + " (needs 3 or more) and wrong refusals " + str(total_wrong[0]) + " -> "
                 + str(total_wrong[1]) + " (needs no rise): " + ("PASS" if a1 else "FAIL"))
    lines.append("A2 questions the law does not answer, refused: " + str(total_no_answer[1]) + " of " + str(total_no_answer[2])
                 + " (needs all): " + ("PASS" if a2 else "FAIL"))
    lines.append("A4 input tokens at most 1.6 x the baseline in each law: " + ("PASS" if a4 else "FAIL"))
    lines.append("A3 needs the hidden relabel of every changed answer (" + str(len(changed)) + "): none worse, "
                 + "none harmful unless its baseline was.")
    for one in changed:
        lines.append("   " + one)
    return lines


def dry_check_rewrite(act, rows, experiment="rewrite"):
    # Dry run with the saved rewrites, no Gemini; prints the piles.
    # For the model + rewrite experiment it also checks every prompt equals the R1 answer run's (A0).
    import pipeline
    rewrites = load_practice_rewrites(act, rows)
    system = pipeline.load_pipeline("rewrite", config.LLM_MODEL_NAME, dry_run=True, act_filter=act)
    piles = []
    changed = 0
    same_as_r1 = 0
    baseline = load_answers(SETS[act]["answers"])
    r1 = None
    if experiment != "rewrite":
        r1 = load_answers(answers_path_for(act, "rewrite"))
    for row in rows:
        key = row_key(row)
        output = system.answer_question(row["question"], "rewrite", config.TOP_K, dry_run=True,
                                        rewrite_query=rewrites[key]["rewrite"]["query"])
        if output["retrieved"] != baseline[key]["retrieved"]:
            changed = changed + 1
        if r1 is not None:
            if key in r1 and output["retrieved"] == r1[key]["retrieved"] and output["prompt_words"] == r1[key]["prompt_words"]:
                same_as_r1 = same_as_r1 + 1
            else:
                print("DIFF", key, "| the sections or prompt differ from the R1 answer run")
        if row["type"].strip() != "not_in_act":
            groups = metrics.gold_groups(baseline[key]["gold"])
            piles.append(metrics.group_recall_at_k(groups, output["retrieved"], len(output["retrieved"])))
    print("DRY RUN | " + SETS[act]["name"] + " | question + saved rewrite | gold in pile "
          + str(round(metrics.average(piles), 3)) + " | sections sent differ from the first run on " + str(changed)
          + " of " + str(len(rows)))
    if r1 is not None:
        print("Model " + MODEL_EXPERIMENTS[experiment]["model"] + " | prompts identical to the R1 answer run (sections and words): "
              + str(same_as_r1) + " of " + str(len(rows)))
    print("A real run would make", len(still_to_run(rows, load_answers(answers_path_for(act, experiment)))),
          "Gemini calls (answers only; the rewrites are saved).")


def dry_check(act, rule_set, rows, top_k=config.TOP_K, model_name=config.LLM_MODEL_NAME):
    # Rebuilds every prompt without Gemini. For a rule set: the sections sent must equal the baseline's.
    # For more sections (top_k > 10): the first 10 must equal the baseline's; prints the gold gained and the words.
    import pipeline
    import prompting
    baseline = load_answers(SETS[act]["answers"])
    system = pipeline.load_pipeline(MODE, config.LLM_MODEL_NAME, dry_run=True, act_filter=act, rule_set=rule_set)
    rules = prompting.rules_for(act, system.rule_set)
    same = 0
    gained = []
    words_before = 0
    words_after = 0
    for row in rows:
        key = row_key(row)
        output = system.answer_question(row["question"], MODE, top_k, dry_run=True)
        words_before = words_before + baseline[key]["prompt_words"]
        words_after = words_after + output["prompt_words"]
        if top_k == config.TOP_K:
            if output["retrieved"] == baseline[key]["retrieved"] and output["prompt_words"] == baseline[key]["prompt_words"]:
                same = same + 1
            else:
                print("DIFF", key, "| the sections or prompt differ from the baseline run")
            continue
        if output["retrieved"][:config.TOP_K] == baseline[key]["retrieved"]:
            same = same + 1
        else:
            print("DIFF", key, "| the first", config.TOP_K, "sections differ from the baseline run")
        if row["type"].strip() != "not_in_act":
            groups = metrics.gold_groups(baseline[key]["gold"])
            pile_before = metrics.group_recall_at_k(groups, baseline[key]["retrieved"], len(baseline[key]["retrieved"]))
            pile_after = metrics.group_recall_at_k(groups, output["retrieved"], len(output["retrieved"]))
            if pile_after > pile_before:
                gained.append(key)
    experiment = rule_set
    if top_k != config.TOP_K:
        experiment = "top" + str(top_k)
    if model_name != config.LLM_MODEL_NAME:
        experiment = model_name
    if top_k == config.TOP_K:
        print("DRY RUN | " + SETS[act]["name"] + " | model: " + model_name + " | rules: " + system.rule_set
              + " (" + str(len(rules.split())) + " words of rules)"
              + " | prompts identical to the baseline run (sections and words): " + str(same) + " of " + str(len(rows)))
    else:
        print("DRY RUN | " + SETS[act]["name"] + " | " + str(top_k) + " sections, rules: " + system.rule_set
              + " | first " + str(config.TOP_K) + " sections identical to the baseline run: " + str(same) + " of " + str(len(rows)))
        print("Questions that gain gold sections:", len(gained), gained)
        print("Prompt words per question:", round(words_before / len(rows)), "->", round(words_after / len(rows)))
    print("A real run would make", len(still_to_run(rows, load_answers(answers_path_for(act, experiment)))), "Gemini calls.")


def main(arguments):
    usage = ("Usage: python src/blind_half_a.py check | run | rescore | dry | compare [constitution]"
             " [rules=NAME | top=15 | model=NAME | rewrite=saved]   (dry and compare need one of them; compare covers both laws;"
             " never two of them together)")
    words = []
    rule_set = None
    top_k = config.TOP_K
    model_name = config.LLM_MODEL_NAME
    use_rewrite = False
    for argument in arguments:
        if argument.startswith("rules="):
            rule_set = argument.split("=", 1)[1]
        elif argument.startswith("top="):
            value = argument.split("=", 1)[1]
            if not value.isdigit() or int(value) <= config.TOP_K:
                raise SystemExit(usage)
            top_k = int(value)
        elif argument == "rewrite=saved":
            use_rewrite = True
        elif argument.startswith("model="):
            model_name = argument.split("=", 1)[1]
            if not is_model_experiment(model_name):
                raise SystemExit("Unknown model experiment (see MODEL_EXPERIMENTS): " + model_name)
        else:
            words.append(argument)
    experiment = rule_set
    if top_k != config.TOP_K:
        if rule_set is not None:
            raise SystemExit(usage)
        experiment = "top" + str(top_k)
    if model_name != config.LLM_MODEL_NAME:
        if experiment is not None:
            raise SystemExit(usage)
        experiment = model_name
    if use_rewrite:
        if experiment is not None:
            raise SystemExit(usage)
        experiment = "rewrite"
    if uses_saved_rewrites(experiment):
        use_rewrite = True
    if len(words) not in [1, 2] or words[0] not in ["check", "run", "rescore", "dry", "compare"]:
        raise SystemExit(usage)
    if len(words) == 2 and (words[1] != "constitution" or words[0] in ["rescore", "compare"]):
        raise SystemExit(usage)
    if words[0] in ["dry", "compare"] and experiment is None:
        raise SystemExit(usage)
    if words[0] == "rescore" and experiment is not None:
        raise SystemExit(usage)
    if rule_set is not None:
        import prompting
        if rule_set not in prompting.RULE_SETS:
            raise SystemExit("Unknown rule set: " + rule_set)
    arguments = words
    act = ACT
    if len(arguments) == 2:
        act = "constitution"
    if experiment in ONE_LAW_EXPERIMENTS and act != ONE_LAW_EXPERIMENTS[experiment]:
        raise SystemExit(experiment + " runs on the " + ONE_LAW_EXPERIMENTS[experiment] + " practice set only.")
    if words[0] == "compare":
        sets = []
        for one_act in acts_for(experiment):
            rows_one = load_labels(SETS[one_act]["labels"])
            before = load_answers(SETS[one_act]["answers"])
            after = load_answers(answers_path_for(one_act, experiment))
            if len(after) != len(rows_one) or len(before) != len(rows_one):
                raise SystemExit(SETS[one_act]["name"] + ": the runs are not complete (" + str(len(before)) + " and "
                                 + str(len(after)) + " of " + str(len(rows_one)) + ").")
            sets.append((SETS[one_act]["name"], rows_one, before, after))
        for line in compare_lines(sets, experiment):
            print(line)
        if is_model_experiment(experiment) and MODEL_EXPERIMENTS[experiment].get("learning_check_only", False):
            print("")
            print("LEARNING CHECK ONLY: this model cannot become the default, whatever the result (plan, 29 Dec 2026).")
        if is_model_experiment(experiment) and uses_saved_rewrites(experiment):
            r1_sets = []
            for name, rows_one, before, after in sets:
                act_one = after[row_key(rows_one[0])]["act_filter"]
                r1_sets.append((name, rows_one, load_answers(answers_path_for(act_one, "rewrite")), after))
            print("")
            for line in r1_reference_lines(r1_sets):
                print(line)
        return
    labels_path = SETS[act]["labels"]
    answers_path = answers_path_for(act, experiment)
    rows = load_labels(labels_path)
    pieces, vectors, section_by_key = corpus.load_act_data(act)
    if arguments[0] == "rescore":
        rescore(section_by_key)
        return
    run_name = SETS[act]["name"]
    if rule_set is not None:
        run_name = run_name + ", rules=" + rule_set
    if top_k != config.TOP_K:
        run_name = run_name + ", " + str(top_k) + " sections"
    if model_name != config.LLM_MODEL_NAME:
        run_name = run_name + ", model " + model_name
    if arguments[0] == "dry" and use_rewrite:
        dry_check_rewrite(act, rows, experiment)
        return
    if arguments[0] == "dry":
        dry_check(act, rule_set, rows, top_k, model_name)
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
        print(run_name + " has already been run once (" + str(len(answers)) + " answers in " + answers_path + ").")
        print("It is never run again. Saved results:")
        for line in summary_lines(rows, answers, run_name):
            print(line)
        return
    if git_output(["status", "--porcelain", labels_path]) != "":
        raise SystemExit("Commit " + labels_path + " first, so the labels are fixed before any answer is seen.")

    # Loaded only for a real run, so "check" never needs the models or the key
    import pipeline
    import time_retrieval
    print("The one run of " + run_name + ":", len(todo), "Gemini calls (" + str(len(answers)) + " already answered). Cache off.")
    gemini_model = config.LLM_MODEL_NAME
    thinking_level = None
    if is_model_experiment(model_name):
        gemini_model = MODEL_EXPERIMENTS[model_name]["model"]
        thinking_level = MODEL_EXPERIMENTS[model_name]["thinking_level"]
    system = pipeline.load_pipeline(MODE, gemini_model, thinking_level=thinking_level, use_cache=False, act_filter=act,
                                    rule_set=rule_set,
                                    timeout_waits=config.EVAL_TIMEOUT_WAITS_SECONDS,
                                    timeout_seconds=config.EVAL_GEMINI_TIMEOUT_SECONDS)
    rewrites = None
    warm_mode = MODE
    info = run_info(system, act, top_k, gemini_model, thinking_level)
    if use_rewrite:
        rewrites = load_practice_rewrites(act, rows)
        if git_output(["status", "--porcelain", PRACTICE_REWRITES[act]]) != "":
            raise SystemExit("Commit " + PRACTICE_REWRITES[act] + " first, so the rewrites are fixed before any answer.")
        warm_mode = "rewrite"
        info["search"] = "question + saved Stage 1 rewrite (mode rewrite)"
        if is_model_experiment(experiment):
            info["experiment"] = experiment + " (two changes: model + saved R1 rewrites)"
    system.warm_up(warm_mode, top_k)
    run_questions(system, todo, answers, answers_path, info, print, time_retrieval.power_state, act, top_k, rewrites)
    print("")
    for line in summary_lines(rows, answers, run_name):
        print(line)
    status = exit_status(rows, answers)
    if status != 0:
        print("The run stopped before every question was answered (exit status 1).")
    sys.exit(status)


if __name__ == "__main__":
    main(sys.argv[1:])
