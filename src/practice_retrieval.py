# Retrieval experiments on the practice set (plan "Retrieval experiments on the practice set", rules fixed
# 28 Dec 2026): R1 query rewrite, Stage 1 (retrieval only).
#
# Usage:
#   python src/practice_retrieval.py rewrite [constitution]
#       One Gemini call per practice question (Stage 4's REWRITE_RULES, unchanged; the rewrite sees only
#       the question). Cache off, saved after each one, resumes, exits with status 1 if it stops early.
#       Saves eval/blind/rewrites_half_a.json / rewrites_constitution_blind.json.
#   python src/practice_retrieval.py check rewrite
#       Free (no Gemini). Gold in pile with the question alone vs question + rewrite, per law, on the
#       practice set and on the dev sets (saved dev rewrites, eval/rewrites_<act>.json), then rules
#       R1.1 and R1.2, and the cost and latency of the rewrite call.
#
# Prints only writer, line, numbers and section numbers: never a question or a rewrite.
# Half B is never read here.

import datetime
import json
import os
import subprocess
import sys

import agent
import blind_half_a
import config
import corpus
import metrics
import prompting
import rewrite_queries

PRACTICE_REWRITES = {
    "labour": os.path.join(config.EVAL_DIR, "blind", "rewrites_half_a.json"),
    "constitution": os.path.join(config.EVAL_DIR, "blind", "rewrites_constitution_blind.json"),
}
# Rule R1.1: practice pile needed per law. R1.2: the dev pile may drop at most this much.
PILE_NEEDED = {"labour": 0.60, "constitution": 0.80}
DEV_DROP_ALLOWED = 0.02


def load_json(path):
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path, data):
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(temporary, path)


def make_rewrites(rows, rewrites, path, gemini, rules, fingerprint, say):
    # One rewrite per row still missing, saved after each. Returns True if every row has one.
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                            cwd=config.PROJECT_DIR).stdout.strip()
    for row in rows:
        key = blind_half_a.row_key(row)
        if key in rewrites:
            continue
        try:
            reply = gemini.ask(prompting.build_rewrite_prompt(row["question"]), rules)
        except Exception as error:
            say("")
            say("Stopped at writer " + row["writer"] + " line " + row["line"] + " because the LLM call failed:")
            say(str(error))
            say("Run the same command again later: it continues with the missing questions only.")
            return False
        rewrites[key] = {
            "question": row["question"],
            "rewrite": agent.parse_rewrite(reply["text"]),
            "rules": fingerprint,
            "input_tokens": reply["input_tokens"],
            "output_tokens": reply["output_tokens"],
            "llm_seconds": round(reply["llm_seconds"], 3),
            "wait_seconds": round(reply["wait_seconds"], 3),
            "git_commit": commit,
            "date": datetime.date.today().isoformat(),
        }
        save_json(path, rewrites)
        say("rewrote " + str(len(rewrites)) + " | writer " + row["writer"] + " line " + row["line"])
    return True


def run_rewrites(act):
    import llm
    rows = blind_half_a.load_labels(blind_half_a.SETS[act]["labels"])
    path = PRACTICE_REWRITES[act]
    rules = prompting.rewrite_rules_for(act)
    fingerprint = rewrite_queries.rules_fingerprint(rules)
    rewrites = load_json(path)
    for key in rewrites:
        if rewrites[key]["rules"] != fingerprint:
            raise SystemExit("The rewrite rules changed since " + os.path.basename(path) + " was started.")
    missing = len(rows) - len(rewrites)
    print("Rewriting the " + blind_half_a.SETS[act]["name"] + ":", missing, "Gemini calls (" + str(len(rewrites)),
          "already done). Cache off.")
    gemini = llm.GeminiLLM(config.LLM_MODEL_NAME, use_cache=False, timeout_waits=config.EVAL_TIMEOUT_WAITS_SECONDS,
                           timeout_seconds=config.EVAL_GEMINI_TIMEOUT_SECONDS)
    finished = make_rewrites(rows, rewrites, path, gemini, rules, fingerprint, print)
    print("Saved", len(rewrites), "of", len(rows), "rewrites to", os.path.basename(path))
    if not finished:
        print("The run stopped before every question was rewritten (exit status 1).")
        sys.exit(1)


def pile_before_after(retriever, items):
    # items = [(key, question, second query, gold groups or None for not_in_act)]
    # Returns per answerable key: (pile before, pile after), and per not_in_act key: new sections in the top 10.
    piles = {}
    new_sections = {}
    for key, question, second, groups in items:
        result = retriever.search_many([question, second])
        before_top = result["per_query"][0]["top_sections"][:config.TOP_K]
        after_top = result["all_sections"][:config.TOP_K]
        if groups is None:
            added = []
            for section in after_top:
                if section not in before_top:
                    added.append(section)
            new_sections[key] = added
            continue
        piles[key] = (metrics.group_recall_at_k(groups, before_top, config.TOP_K),
                      metrics.group_recall_at_k(groups, after_top, config.TOP_K))
    return piles, new_sections


def average_pair(piles):
    before = []
    after = []
    for key in piles:
        before.append(piles[key][0])
        after.append(piles[key][1])
    return metrics.average(before), metrics.average(after)


def rule_lines(practice, dev):
    # practice / dev = {law: (pile before, pile after)} -> the lines for R1.1 and R1.2
    lines = []
    r11 = True
    for act in ["labour", "constitution"]:
        before, after = practice[act]
        passed = round(after, 3) >= PILE_NEEDED[act]
        r11 = r11 and passed
        lines.append("R1.1 " + act + " practice pile " + str(round(before, 3)) + " -> " + str(round(after, 3))
                     + " (needs at least " + str(PILE_NEEDED[act]) + "): " + ("pass" if passed else "fail"))
    r12 = True
    for act in ["labour", "constitution"]:
        before, after = dev[act]
        passed = round(before - after, 3) <= DEV_DROP_ALLOWED
        r12 = r12 and passed
        lines.append("R1.2 " + act + " dev pile " + str(round(before, 3)) + " -> " + str(round(after, 3))
                     + " (may drop at most " + str(DEV_DROP_ALLOWED) + "): " + ("pass" if passed else "fail"))
    lines.append("R1 Stage 1: " + ("PASS" if r11 and r12 else "FAIL (stop: no answer run)"))
    return lines


def cost_and_latency_lines(records):
    # records = the saved practice rewrites of both laws
    inputs = []
    outputs = []
    seconds = []
    for record in records:
        inputs.append(record["input_tokens"] or 0)
        outputs.append(record["output_tokens"] or 0)
        seconds.append(record["llm_seconds"] - record["wait_seconds"])
    cost = metrics.cost_per_thousand_queries(inputs, outputs, [0] * len(inputs),
                                             config.PRICE_PER_MILLION[config.LLM_MODEL_NAME])
    return ["Rewrite call: input " + str(round(metrics.average(inputs))) + " | output " + str(round(metrics.average(outputs)))
            + " tokens | adds $" + str(round(cost, 3)) + " per 1,000 questions | p50 "
            + str(round(metrics.percentile(seconds, 50), 2)) + " s, p95 " + str(round(metrics.percentile(seconds, 95), 2))
            + " s (waits left out), plus a second search per question"]


def check_rewrite():
    import retrieval
    practice = {}
    dev = {}
    records = []
    for act in ["labour", "constitution"]:
        rows = blind_half_a.load_labels(blind_half_a.SETS[act]["labels"])
        rewrites = load_json(PRACTICE_REWRITES[act])
        if len(rewrites) != len(rows):
            raise SystemExit(act + ": " + str(len(rewrites)) + " of " + str(len(rows)) + " practice rewrites. Run: "
                             + "python src/practice_retrieval.py rewrite" + (" constitution" if act == "constitution" else ""))
        retriever = retrieval.load_retriever(True, act_filter=act)
        items = []
        for row in rows:
            key = blind_half_a.row_key(row)
            records.append(rewrites[key])
            groups = None
            if row["type"].strip() != "not_in_act":
                groups = corpus.gold_key_groups(row["gold_sections"], act, act)
            items.append((key, row["question"], rewrites[key]["rewrite"]["query"], groups))
        piles, new_sections = pile_before_after(retriever, items)
        practice[act] = average_pair(piles)
        gained = []
        lost = []
        for key in piles:
            if piles[key][1] > piles[key][0]:
                gained.append(key)
            if piles[key][1] < piles[key][0]:
                lost.append(key)
        print(blind_half_a.SETS[act]["name"] + ": gold in pile", round(practice[act][0], 3), "->", round(practice[act][1], 3),
              "| more gold:", len(gained), gained, "| less:", len(lost), lost)
        if len(new_sections) > 0:
            counts = []
            for key in new_sections:
                counts.append(len(new_sections[key]))
            print("   not in the law (" + str(len(new_sections)) + "): new sections in the top 10, average",
                  round(metrics.average(counts), 1), "of", config.TOP_K)
        # Dev sets with the saved dev rewrites (same rules)
        dev_rewrites = load_json(rewrite_queries.rewrites_path(act))
        fingerprint = rewrite_queries.rules_fingerprint(prompting.rewrite_rules_for(act))
        dev_items = []
        for row in corpus.load_golden_set(act):
            saved = dev_rewrites.get(row["id"])
            if saved is None or saved["question"] != row["question"] or saved["rules"] != fingerprint:
                raise SystemExit("Dev question " + row["id"] + " has no saved rewrite with the current rules")
            if row["type"] == "not_in_act":
                continue
            dev_items.append((row["id"], row["question"], saved["rewrite"]["query"],
                              corpus.gold_key_groups(row["gold_sections"], act, act)))
        dev_piles, unused = pile_before_after(retriever, dev_items)
        dev[act] = average_pair(dev_piles)
        print("   dev (" + str(len(dev_piles)) + " answerable): gold in pile", round(dev[act][0], 3), "->", round(dev[act][1], 3))
    print("")
    for line in cost_and_latency_lines(records) + rule_lines(practice, dev):
        print(line)


def main(arguments):
    usage = "Usage: python src/practice_retrieval.py rewrite [constitution] | check rewrite"
    if arguments in [["rewrite"], ["rewrite", "constitution"]]:
        act = "labour"
        if len(arguments) == 2:
            act = "constitution"
        run_rewrites(act)
    elif arguments == ["check", "rewrite"]:
        check_rewrite()
    else:
        raise SystemExit(usage)


if __name__ == "__main__":
    main(sys.argv[1:])
