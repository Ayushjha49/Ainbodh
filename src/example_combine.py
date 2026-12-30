# v2 fix 2, the reported example (plan "v2 fix 2"; never part of the decision, never used to tune):
# the Prime Minister age question under the Constitution and Both-laws filters, with today's default
# rules and with "combine". 4 Gemini calls, cache off, saved to eval/example_combine.json.
#
# Usage:
#   python src/example_combine.py dry   free: the sections each run would send, no Gemini
#   python src/example_combine.py run   the 4 calls (only the missing ones; never repeated)

import json
import os
import sys

import config

QUESTION = "how old minimum do you have to be to become prime minister in nepal"
RUNS = [("constitution", None), ("constitution", "combine"), ("all", None), ("all", "combine")]
PATH = os.path.join(config.EVAL_DIR, "example_combine.json")


def run_name(act_filter, rule_set):
    return act_filter + " | " + (rule_set or "default")


def main(arguments):
    if arguments not in [["dry"], ["run"]]:
        raise SystemExit("Usage: python src/example_combine.py dry | run")
    import pipeline
    dry = arguments[0] == "dry"
    saved = {}
    if os.path.exists(PATH):
        with open(PATH, "r", encoding="utf-8") as f:
            saved = json.load(f)
    for act_filter, rule_set in RUNS:
        name = run_name(act_filter, rule_set)
        if not dry and name in saved:
            print(name, "| already saved, not run again")
            continue
        system = pipeline.load_pipeline("rrf", config.LLM_MODEL_NAME, dry_run=dry, use_cache=False,
                                        act_filter=act_filter, rule_set=rule_set)
        output = system.answer_question(QUESTION, "rrf", config.TOP_K, dry_run=dry)
        print(name, "| rules:", system.rule_set, "| sent:", ", ".join(output["retrieved"]))
        if dry:
            continue
        saved[name] = {"act_filter": act_filter, "rules": system.rule_set, "question": QUESTION,
                       "retrieved": output["retrieved"], "answer": output["answer"],
                       "input_tokens": output["input_tokens"], "output_tokens": output["output_tokens"]}
        with open(PATH, "w", encoding="utf-8") as f:
            json.dump(saved, f, indent=2, ensure_ascii=False)
        print(output["answer"])
        print("")


if __name__ == "__main__":
    main(sys.argv[1:])
