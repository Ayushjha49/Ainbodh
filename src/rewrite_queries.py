# Stage 4.3: rewrite each question into the law's words, then check retrieval only.
#
# Usage:
#   python src/rewrite_queries.py act=labour|constitution
#       One Gemini call per question of the dev set (prompting.REWRITE_RULES; the rewrite sees
#       only the question). Cached, resumes where it stopped, stops on any failed call.
#       Saves eval/rewrites_<act>.json.
#   python src/rewrite_queries.py check act=labour|constitution
#       Free. Searches with the question alone and with question + rewrite (RRF of the two
#       rankings), and reports: gold among the 50 reranker candidates, Recall@10, MRR,
#       questions gained and lost.
#   python src/rewrite_queries.py check act=labour|constitution second=terms
#       Free (4.3a). The second query is the grader's saved legal terms instead of a rewrite.
#       Only questions the grader flagged have terms; the others are searched with the question alone.
#
# The Act filter is the Act itself (Labour questions under the Labour filter, and so on).

import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import time

import agent
import config
import corpus
import llm
import metrics
import prompting
import retrieval

TARGETS = {"labour": ["83", "94", "120"], "constitution": ["7", "13"]}

# The saved grader verdicts (4.2) that hold the legal terms for second=terms
GRADES_FILE = {
    "labour": "grades_answers_gemini-3.1-flash-lite_top10_rrf_stage3.json",
    "constitution": "grades_answers_gemini-3.1-flash-lite_top10_rrf_constitution_complete.json",
}


def rewrites_path(act_id):
    return os.path.join(config.EVAL_DIR, "rewrites_" + act_id + ".json")


def rules_fingerprint(rules):
    return hashlib.sha256(rules.encode("utf-8")).hexdigest()[:12]


def run_rewrites(act_id):
    act_filter = act_id
    questions = corpus.load_golden_set(act_id)
    path = rewrites_path(act_id)
    rules = prompting.rewrite_rules_for(act_filter)
    fingerprint = rules_fingerprint(rules)
    rewrites = {}
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            rewrites = json.load(f)
    # One file = one rule text. A changed prompt needs a new file, not a mix.
    for qid in rewrites:
        if rewrites[qid]["rules"] != fingerprint:
            raise SystemExit("The rewrite rules changed since " + os.path.basename(path)
                             + " was started. Move that file away before running new rules.")

    gemini = llm.GeminiLLM(config.LLM_MODEL_NAME, timeout_waits=config.EVAL_TIMEOUT_WAITS_SECONDS,
                           timeout_seconds=config.EVAL_GEMINI_TIMEOUT_SECONDS)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                            cwd=config.PROJECT_DIR).stdout.strip()
    print("Rewriting", act_id, "questions | already done:", len(rewrites), "of", len(questions))

    for row in questions:
        qid = row["id"]
        if qid in rewrites:
            continue
        prompt = prompting.build_rewrite_prompt(row["question"])
        try:
            reply = gemini.ask(prompt, rules)
        except Exception as error:
            print("")
            print("Stopped at question", qid, "because the LLM call failed:")
            print(error)
            print("Run the same command again later, and it will continue from here.")
            break
        rewrite = agent.parse_rewrite(reply["text"])
        rewrites[qid] = {
            "question": row["question"],
            "rewrite": rewrite,
            "reply": reply["text"],
            "rules": fingerprint,
            "input_tokens": reply["input_tokens"],
            "output_tokens": reply["output_tokens"],
            "llm_seconds": round(reply["llm_seconds"], 3),
            "wait_seconds": round(reply["wait_seconds"], 3),
            "from_cache": reply["from_cache"],
            "git_commit": commit,
            "date": datetime.date.today().isoformat(),
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(rewrites, f, ensure_ascii=False, indent=2)
        print("rewrote question", qid, "|", rewrite["query"])
        if not reply["from_cache"]:
            time.sleep(config.PAUSE_BETWEEN_QUESTIONS_SECONDS)
    print("Saved", len(rewrites), "rewrites to", os.path.basename(path))


def names_a_number(query):
    # Rule 3 says no section or article numbers. Counted, not fixed.
    return re.search(r"\b(section|article|schedule)s?\s+\d", query, re.IGNORECASE) is not None


def second_queries(act_id, source):
    # {question id: the second query}, from the rewrites file or the grader's legal terms
    second = {}
    if source == "rewrite":
        with open(rewrites_path(act_id), "r", encoding="utf-8") as f:
            rewrites = json.load(f)
        for qid in rewrites:
            second[qid] = rewrites[qid]["rewrite"]["query"]
    else:
        with open(os.path.join(config.EVAL_DIR, GRADES_FILE[act_id]), "r", encoding="utf-8") as f:
            grades = json.load(f)
        for qid in grades:
            terms = grades[qid]["grade"]["legal_terms"]
            if len(terms) > 0:
                second[qid] = ", ".join(terms)
    return second


def all_groups_found(groups, sections):
    for group in groups:
        if not metrics.group_found(group, sections, len(sections)):
            return False
    return True


def check(act_id, source):
    act_filter = act_id
    questions = corpus.load_golden_set(act_id)
    second = second_queries(act_id, source)
    retriever = retrieval.load_retriever(True, act_filter=act_filter)
    retriever.search("warm-up question", "rrf")
    print("Check:", act_id, "| second query from:", source, "| questions with a second query:", len(second))
    print("")
    print("id   | candidates before -> after | recall@10 before -> after | 1/rank before -> after | second query")

    rows = []
    numbered = []
    no_answer_rows = []
    for row in questions:
        qid = row["id"]
        if row["type"] == "not_in_act":
            # No gold here. What matters: does the second query put NEW sections into the
            # top 10 the answer would see? Each new section is a new chance of a false answer.
            if qid in second:
                if names_a_number(second[qid]):
                    numbered.append(qid)
                fused = retriever.search_many([row["question"], second[qid]])
                before_top = fused["per_query"][0]["top_sections"]
                new_sections = []
                for section in fused["all_sections"][:config.TOP_K]:
                    if section not in before_top:
                        new_sections.append(section)
                no_answer_rows.append({"id": qid, "new": new_sections, "second": second[qid]})
            continue
        groups = corpus.gold_key_groups(row["gold_sections"], act_id, act_filter)
        queries = [row["question"]]
        if qid in second:
            queries.append(second[qid])
            if names_a_number(second[qid]):
                numbered.append(qid)
        after = retriever.search_many(queries)
        # The question's own search is the first one inside search_many: "before" = that ranking
        before_top = after["per_query"][0]["top_sections"]
        before_candidates = after["per_query"][0]["candidate_sections"]
        after_top = after["all_sections"][:config.TOP_K]

        candidates_after = []
        for one in after["per_query"]:
            for section in one["candidate_sections"]:
                if section not in candidates_after:
                    candidates_after.append(section)
        # 1/rank counts only the top 10 (0 below), as in eval_retrieval.py
        result = {
            "id": qid,
            "has_second": qid in second,
            "cand_before": all_groups_found(groups, before_candidates),
            "cand_after": all_groups_found(groups, candidates_after),
            "recall_before": metrics.group_recall_at_k(groups, before_top, config.TOP_K),
            "recall_after": metrics.group_recall_at_k(groups, after_top, config.TOP_K),
            "rr_before": metrics.group_reciprocal_rank(groups, before_top),
            "rr_after": metrics.group_reciprocal_rank(groups, after_top),
        }
        rows.append(result)
        changed = (result["recall_before"] != result["recall_after"] or result["rr_before"] != result["rr_after"]
                   or result["cand_before"] != result["cand_after"])
        if changed or qid in TARGETS[act_id]:
            print(qid.ljust(4), "|", str(result["cand_before"]).ljust(5), "->", str(result["cand_after"]).ljust(5), "|",
                  "%.2f -> %.2f" % (result["recall_before"], result["recall_after"]), "|",
                  "%.2f -> %.2f" % (result["rr_before"], result["rr_after"]), "|", second.get(qid, "(none)"))

    print("")
    print("Answerable questions:", len(rows), "| with a second query:", sum(1 for r in rows if r["has_second"]))
    print("| Search | All gold in the candidates | Recall@10 | MRR |")
    print("|---|---|---|---|")
    for label, suffix in [("Question alone", "_before"), ("Question + second query", "_after")]:
        in_candidates = sum(1 for r in rows if r["cand" + suffix])
        recalls = [r["recall" + suffix] for r in rows]
        rrs = [r["rr" + suffix] for r in rows]
        print("| " + label + " | " + str(in_candidates) + " of " + str(len(rows)) + " | %.3f | %.3f |"
              % (metrics.average(recalls), metrics.average(rrs)))
    gained = [r["id"] for r in rows if r["recall_after"] > r["recall_before"]]
    lost = [r["id"] for r in rows if r["recall_after"] < r["recall_before"]]
    rank_up = [r["id"] for r in rows if r["rr_after"] > r["rr_before"]]
    rank_down = [r["id"] for r in rows if r["rr_after"] < r["rr_before"]]
    print("")
    print("Recall@10 gained:", gained, "| lost:", lost)
    print("First gold ranked higher:", len(rank_up), "| lower:", len(rank_down), rank_down)
    targets_fixed = [r["id"] for r in rows if r["id"] in TARGETS[act_id] and r["recall_after"] == 1.0]
    print("Targets with all gold in the top 10 after:", targets_fixed, "of", TARGETS[act_id])
    print("Second queries that name a section or article number:", len(numbered), numbered)
    print("")
    print("Questions the law does not answer, with a second query:", len(no_answer_rows))
    print("New sections in the top 10 (not in the question's own top 10):")
    new_counts = []
    for item in no_answer_rows:
        new_counts.append(len(item["new"]))
        print("  ", item["id"].ljust(4), "|", len(item["new"]), "new", item["new"], "|", item["second"])
    if len(new_counts) > 0:
        print("Average new sections per question: %.1f of %d | questions with none: %d"
              % (metrics.average(new_counts), config.TOP_K, sum(1 for n in new_counts if n == 0)))


def main():
    act_id = None
    source = "rewrite"
    words = []
    for argument in sys.argv[1:]:
        if argument.startswith("act="):
            act_id = argument.split("=", 1)[1]
        elif argument.startswith("second="):
            source = argument.split("=", 1)[1]
        else:
            words.append(argument)
    if act_id not in ["labour", "constitution"] or source not in ["rewrite", "terms"]:
        raise SystemExit("Usage: python src/rewrite_queries.py [check] act=labour|constitution [second=terms]")
    if words == ["check"]:
        check(act_id, source)
    elif words == []:
        run_rewrites(act_id)
    else:
        raise SystemExit("Usage: python src/rewrite_queries.py [check] act=labour|constitution [second=terms]")


if __name__ == "__main__":
    main()
