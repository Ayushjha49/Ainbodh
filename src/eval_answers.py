# End-to-end evaluation with Gemini.
#
# Usage:
#   python src/eval_answers.py <top_k> [model] [mode] [dry] [options]
#   mode: pieces (default) | whole | unique | rrf | rewrite | rewrite_live | agent      (see pipeline.py)
#         rewrite_live: the rewrite call is made live, so latency is end to end (no dry run).
#         agent (Stage 4.5): agent.run_agent, which rewrites and searches again after a refusal.
#         Its dry run checks the FIRST pass (pile and prompt) against the saved trace.
#         rewrite (Stage 4.4) reads the saved rewrites in eval/rewrites_<act>.json
#         (src/rewrite_queries.py); the Act filter must be the Act itself.
#   dry : no Gemini calls. Rebuild every prompt, check that the retrieved
#         sections and prompt length equal the saved results file, then
#         score the saved answers. Questions without a saved answer get a
#         pile check instead (gold in the rebuilt pile, prompt words).
#   options (any order, after the others):
#     cache=off       always call Gemini (needed to measure noise)
#     temperature=0   set Gemini's temperature (default: Gemini's own default)
#     tag=rerun1      save to a separate file: ..._<tag>.json
#     act=constitution   which golden set (default labour)
#     filter=all         which Acts are searched: labour | constitution | all (default: the same as act)
#                        Files: ..._rrf_constitution.json, ..._rrf_labour_all.json (Labour alone: no suffix)
#     subset=build       only the Stage 4.5 build questions (agent.BUILD_IDS); file name gets "_build"
#     rules=standard     the rule set (default: the filter's default, prompting.DEFAULT_RULE_SET:
#                        Constitution = complete since 24 Dec 2026, Labour and All = standard).
#                        A rule set other than the default needs a tag=, so the file is separate.
#                        A file is never resumed with other rules than its saved answers used.
#
# Results go to eval/answers_<model>_top<k>[_mode][_tag].json. A stopped run
# continues where it stopped. On 503 or a timeout it waits and retries (llm.py): 1, 2, 4, 8...
# minutes; it stops on a daily 429, after the last 503 wait, or at the 6th timeout in a row.
# Each try may take up to 120 s (the web app allows 30 s).

import datetime
import json
import os
import subprocess
import sys
import time

import config
import agent
import corpus
import metrics
import pipeline
import prompting
import rewrite_queries
import time_retrieval

# Split the command line into plain words and key=value options
words = []
options = {}
for argument in sys.argv[1:]:
    if "=" in argument:
        key, value = argument.split("=", 1)
        options[key] = value
    else:
        words.append(argument)

if len(words) < 1:
    print("Please give the number of sections, for example: python src/eval_answers.py 10 gemini-3.1-flash-lite rrf")
    sys.exit()

top_k = int(words[0])
llm_model_name = config.LLM_MODEL_NAME
if len(words) > 1:
    llm_model_name = words[1]
# Stop on anything not understood, BEFORE models or the Gemini key are loaded.
# A word that is not understood must never turn a dry run into a real run (log Step 37:
# a shell slip passed "rrf dry tag=stage3" as ONE argument, and 66 real calls ran in "pieces" mode).
KNOWN_OPTIONS = ["cache", "temperature", "tag", "act", "filter", "rules", "subset"]
for key in options:
    if key not in KNOWN_OPTIONS:
        raise SystemExit("Unknown option '" + key + "='. Options: " + ", ".join(KNOWN_OPTIONS))
if len(words) > 2 and words[2] not in pipeline.ANSWER_MODES:
    raise SystemExit("Unknown mode '" + words[2] + "'. Modes: " + ", ".join(pipeline.ANSWER_MODES))
if len(words) > 3 and words[3] != "dry":
    raise SystemExit("The fourth word can only be 'dry', not '" + words[3] + "'")
if len(words) > 4:
    raise SystemExit("Too many words: " + " ".join(words[4:]))
if len(words) > 3 and words[2] == "rewrite_live":
    raise SystemExit("rewrite_live calls Gemini for every rewrite, so it has no dry run")

mode = "pieces"
if len(words) > 2:
    mode = words[2]
dry_run = len(words) > 3

use_cache = options.get("cache", "on") != "off"
temperature = None
if "temperature" in options:
    temperature = float(options["temperature"])
tag = options.get("tag", "")
rule_set = options.get("rules")
act_id = options.get("act", "labour")
act_filter = options.get("filter", act_id)
if act_id not in config.ACTS or act_filter not in config.ACT_FILTERS:
    raise SystemExit("Unknown act or filter. Acts: " + ", ".join(config.ACTS) + " | filters: " + ", ".join(config.ACT_FILTERS))
if rule_set is None:
    rule_set = prompting.DEFAULT_RULE_SET[act_filter]
if (rule_set not in prompting.RULE_SETS or (rule_set == "complete" and act_filter != "constitution")
        or (rule_set in ["partial", "partial2"] and act_filter == "all")
        or (rule_set == "careful" and act_filter != "labour")):
    raise SystemExit("rules=" + rule_set + " does not exist for this filter. Rule sets: " + ", ".join(prompting.RULE_SETS)
                     + " ('complete' is for the Constitution filter only; 'partial' and 'partial2' for the Labour and Constitution filters;"
                     + " 'careful' for the Labour filter only)")
if rule_set != prompting.DEFAULT_RULE_SET[act_filter] and tag == "":
    raise SystemExit("rules=" + rule_set + " is not this filter's default: give a tag= so the answers go to a separate file")

results_name = "answers_" + llm_model_name + "_top" + str(top_k)
if mode != "pieces":
    results_name = results_name + "_" + mode
if act_id != "labour" or act_filter != act_id:
    results_name = results_name + "_" + act_id
if act_filter != act_id:
    results_name = results_name + "_" + act_filter
subset = options.get("subset", "")
if subset not in ["", "build"]:
    raise SystemExit("subset= can only be 'build'")
if subset == "build":
    results_name = results_name + "_build"
if tag != "":
    results_name = results_name + "_" + tag
results_path = os.path.join(config.EVAL_DIR, results_name + ".json")

# Rewrite mode: the rewrites were made beforehand, with the rewrite rules of this Act
rewrites = {}
if mode == "rewrite":
    if act_filter != act_id:
        raise SystemExit("mode rewrite: the rewrites were made per Act, so filter= must be the Act itself")
    rewrites_file = rewrite_queries.rewrites_path(act_id)
    if not os.path.exists(rewrites_file):
        raise SystemExit("No rewrites yet: run python src/rewrite_queries.py act=" + act_id)
    with open(rewrites_file, "r", encoding="utf-8") as f:
        rewrites = json.load(f)
    current_rules = rewrite_queries.rules_fingerprint(prompting.rewrite_rules_for(act_id))
    for qid in rewrites:
        if rewrites[qid]["rules"] != current_rules:
            raise SystemExit("Rewrite " + qid + " was made with other rewrite rules than the current ones")


def rewrite_for(qid, question):
    # The saved rewrite of one question ("" if the rewrite failed). None outside rewrite mode.
    if mode != "rewrite":
        return None
    if qid not in rewrites or rewrites[qid]["question"] != question:
        raise SystemExit("Question " + qid + " has no saved rewrite for its current text")
    return rewrites[qid]["rewrite"]["query"]


def saved_rule_sets(results):
    # The rule sets used by the answers already in a results file, each once
    rule_sets = []
    for qid in results:
        rules = results[qid].get("run", {}).get("rules", "standard")
        if rules not in rule_sets:
            rule_sets.append(rules)
    return rule_sets


def run_info():
    # Saved with every answer, so each result can be traced to the exact code and settings.
    # Saved per answer (not once per file) because a resumed run can be on a newer commit.
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                            cwd=config.PROJECT_DIR).stdout.strip()
    # Uncommitted changes in code, data or the golden set mean the commit alone does not describe the run
    changes = subprocess.run(["git", "status", "--porcelain", "src", "data", config.ACTS[act_id]["golden_path"]],
                             capture_output=True, text=True, cwd=config.PROJECT_DIR).stdout.strip()
    temperature = None
    if system.llm is not None:
        temperature = system.llm.temperature
    reranker_name = None
    if system.retriever.reranker is not None:
        reranker_name = config.RERANKER_NAME
    return {
        "git_commit": commit,
        "uncommitted_changes": changes != "",
        "model": llm_model_name,
        "temperature": temperature,
        "mode": mode,
        "top_k": top_k,
        "embed_model": config.EMBED_MODEL_NAME,
        "reranker": reranker_name,
        "rerank_weight": system.retriever.rerank_weight,
        "rules": system.rule_set,
        "act": act_id,
        "act_filter": act_filter,
        "date": datetime.date.today().isoformat(),
    }


# Load answers saved by an earlier run, so we do not repeat them
results = {}
if os.path.exists(results_path):
    with open(results_path, "r", encoding="utf-8") as f:
        results = json.load(f)

# Never mix rule sets in one file. Answers saved before rules were recorded used "standard".
saved_rules = saved_rule_sets(results)
if not dry_run and len(saved_rules) > 0 and saved_rules != [rule_set]:
    raise SystemExit("The saved answers in " + results_name + ".json used rules " + ", ".join(saved_rules)
                     + ", but this run uses '" + rule_set + "'. Give a new tag= (for example tag=" + rule_set + ").")

# ---------- Load everything ----------
system = pipeline.load_pipeline(mode, llm_model_name, dry_run=dry_run, use_cache=use_cache,
                                temperature=temperature, act_filter=act_filter, rule_set=rule_set,
                                timeout_waits=config.EVAL_TIMEOUT_WAITS_SECONDS,
                                timeout_seconds=config.EVAL_GEMINI_TIMEOUT_SECONDS)
questions = corpus.load_golden_set(act_id)
if subset == "build":
    kept = []
    for row in questions:
        if row["id"] in agent.BUILD_IDS[act_id]:
            kept.append(row)
    questions = kept

# ---------- Dry run: check against the saved file, no Gemini ----------
if dry_run:
    print("DRY RUN | mode:", mode, "| top_k:", top_k, "| saved answers:", len(results), "in", results_name + ".json")
    same = 0
    checked = 0
    unsaved_recalls = []       # questions without a saved answer: gold in the rebuilt pile
    unsaved_prompt_words = []
    for row in questions:
        qid = row["id"]
        if qid not in results:
            output = system.answer_question(row["question"], mode, top_k, dry_run=True,
                                            rewrite_query=rewrite_for(qid, row["question"]))
            unsaved_prompt_words.append(output["prompt_words"])
            if row["type"] != "not_in_act":
                groups = corpus.gold_key_groups(row["gold_sections"], act_id, act_filter)
                unsaved_recalls.append(metrics.group_recall_at_k(groups, output["retrieved"], top_k))
            continue
        checked = checked + 1
        output = system.answer_question(row["question"], mode, top_k, dry_run=True,
                                        rewrite_query=rewrite_for(qid, row["question"]))
        saved = results[qid]
        saved_retrieved = saved["retrieved"]
        saved_prompt_words = saved.get("prompt_words")
        if mode == "agent":
            # Only the first pass can be rebuilt without Gemini (later passes depend on its answers)
            saved_retrieved = saved["first_retrieved"]
            saved_prompt_words = saved["trace"][0]["prompt_words"]
        problems = []
        if output["retrieved"] != saved_retrieved:
            problems.append("sections " + str(saved_retrieved) + " -> " + str(output["retrieved"]))
        if saved_prompt_words is not None and output["prompt_words"] != saved_prompt_words:
            problems.append("prompt words " + str(saved_prompt_words) + " -> " + str(output["prompt_words"]))
        if saved["question"] != row["question"]:
            problems.append("question text changed in the golden set")
        if len(problems) == 0:
            same = same + 1
        else:
            print("DIFF", qid, "|", " | ".join(problems))
    print("Identical:", same, "of", checked)
    if len(unsaved_prompt_words) > 0:
        print("Questions without a saved answer:", len(unsaved_prompt_words),
              "| gold in the rebuilt pile (answerable):", round(metrics.average(unsaved_recalls), 3),
              "| average prompt words:", round(metrics.average(unsaved_prompt_words)))

# ---------- Run the questions ----------
this_run = run_info()
if not dry_run:
    print("Using top_k =", top_k, "| model:", llm_model_name, "| mode:", mode, "| rules:", rule_set, "| already done:", len(results), "of", len(questions))
    print("Code:", this_run["git_commit"], "| uncommitted changes:", this_run["uncommitted_changes"],
          "| cache:", use_cache, "| temperature:", temperature, "| file:", results_name + ".json")
    # Warm-up: the first search is slow while the models load into memory. Not timed.
    system.warm_up(mode, top_k)

stopped_on_failure = False   # a failed run exits with status 1 at the end, so "&&" stops the next command
for row in questions:
    qid = row["id"]
    if dry_run or qid in results:
        continue

    try:
        if mode == "agent":
            output = agent.run_agent(system, row["question"], top_k)
        else:
            output = system.answer_question(row["question"], mode, top_k,
                                            rewrite_query=rewrite_for(qid, row["question"]))
    except Exception as error:
        print("")
        print("Stopped at question", qid, "because the LLM call failed:")
        print(error)
        print("Run the same command again later, and it will continue from here.")
        stopped_on_failure = True
        break

    results[qid] = {
        "question": row["question"],
        "type": row["type"],
        "gold": corpus.gold_text_for_results(row["gold_sections"], act_id, act_filter),
        "act_filter": act_filter,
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
        "use_cache": use_cache,
        "run": this_run,
    }
    # The machine's power state for every answer (log Step 38: timings without it are not results)
    results[qid]["power"] = time_retrieval.power_state()
    if mode == "rewrite_live":
        results[qid]["rewrite"] = output["rewrite"]
    if mode == "agent":
        # Totals above cover every call of the loop; the trace has each step
        for name in ["first_retrieved", "rewrites", "llm_calls", "retries", "stopped_because", "trace"]:
            results[qid][name] = output[name]
    if mode == "rewrite":
        # The rewrite call was made beforehand; its cost belongs to this answer
        saved_rewrite = rewrites[qid]
        results[qid]["rewrite"] = {
            "query": output["rewrite_query"],
            "input_tokens": saved_rewrite["input_tokens"],
            "output_tokens": saved_rewrite["output_tokens"],
            "llm_seconds": saved_rewrite["llm_seconds"],
            "wait_seconds": saved_rewrite["wait_seconds"],
            "rules": saved_rewrite["rules"],
        }
    with open(results_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    if mode == "agent":
        print("done question", qid, "| calls:", output["llm_calls"], "| stopped:", output["stopped_because"])
    else:
        print("done question", qid)
    if not output["from_cache"]:
        time.sleep(config.PAUSE_BETWEEN_QUESTIONS_SECONDS)


# ---------- Mark the answers ----------
print("")
print("id | type       | gold in pile | gold cited | refused")
print("-" * 60)

scores = []
for row in questions:
    qid = row["id"]
    if qid not in results:
        continue
    score = metrics.score_answer(results[qid])
    scores.append((qid, score))
    if score["type"] == "not_in_act":
        print(qid.ljust(2), "|", score["type"].ljust(10), "|      -       |     -      |", score["refused"])
    else:
        print(
            qid.ljust(2), "|", score["type"].ljust(10), "|",
            str(round(score["pile"], 2)).ljust(12), "|",
            str(round(score["cited"], 2)).ljust(10), "|", score["refused"]
        )

summary = metrics.summarize_scores(scores)
print("")
print("=" * 60)
print("SUMMARY with top_k =", top_k)
print("Questions that have an answer in the Act:", summary["answerable"])
print("   Right section was in the pile :", round(summary["in_pile"], 3))
print("   Right section was cited       :", round(summary["cited"], 3))
print("   Wrongly refused               :", len(summary["wrong_refusals"]), summary["wrong_refusals"])
print("Questions with NO answer in the Act:", summary["no_answer_total"])
print("   Refused correctly             :", summary["no_answer_refused"], "of", summary["no_answer_total"])
print("   Answered anyway (check these) :", summary["no_answer_answered"])
flagged = []
for row in questions:
    if row["id"] in results and metrics.needs_review(results[row["id"]]):
        flagged.append(row["id"])
print("Gold section not cited, or mixed answer (check by hand):", flagged)

prompt_word_counts = []
for row in questions:
    qid = row["id"]
    if qid in results and "prompt_words" in results[qid]:
        prompt_word_counts.append(results[qid]["prompt_words"])
if len(prompt_word_counts) > 0:
    print("Average prompt length (words)    :", round(metrics.average(prompt_word_counts)))

# ---------- Latency, tokens and cost (only answers that really called Gemini) ----------
timed = []
for row in questions:
    qid = row["id"]
    if qid in results and results[qid].get("from_cache") is False:
        timed.append(results[qid])

if len(timed) > 0:
    usage = metrics.latency_and_tokens(timed)
    print("")
    print("LATENCY (seconds, " + str(usage["count"]) + " answers that called Gemini)")
    print("   part              p50      p95")
    for name in usage["seconds"]:
        p50 = usage["seconds"][name]["p50"]
        p95 = usage["seconds"][name]["p95"]
        print("   " + name.ljust(14), str(round(p50, 3)).rjust(8), str(round(p95, 3)).rjust(8))
    print("   (Gemini and total leave out waits between retries;", usage["skipped_for_waits"],
          "answers skipped where an old run did not record them)")

    if len(usage["input_tokens"]) > 0:
        print("TOKENS per question (average): input", round(metrics.average(usage["input_tokens"])),
              "| output", round(metrics.average(usage["output_tokens"])),
              "| thinking", round(metrics.average(usage["thinking_tokens"])))
        if llm_model_name in config.PRICE_PER_MILLION:
            cost = metrics.cost_per_thousand_queries(usage["input_tokens"], usage["output_tokens"],
                                                     usage["thinking_tokens"],
                                                     config.PRICE_PER_MILLION[llm_model_name])
            print("COST per 1,000 questions at the paid price: $" + str(round(cost, 3)),
                  "(free tier today: $0)")

if stopped_on_failure:
    print("")
    print("The run stopped before every question was answered (exit status 1).")
    sys.exit(1)
