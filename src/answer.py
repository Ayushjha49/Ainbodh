# Ask questions about the Labour Act and the Constitution in the terminal.
# Uses the same pipeline as eval_answers.py (RRF, whole sections, top 10).
#
# Usage:
#   python src/answer.py                 ask Gemini about the Labour Act
#   python src/answer.py dry             no Gemini: only show which sections would be sent
#   python src/answer.py filter=all      search both Acts (or filter=constitution)

import sys

import config
import corpus
import pipeline

mode = "rrf"
dry_run = "dry" in sys.argv[1:]
act_filter = "labour"
for argument in sys.argv[1:]:
    if argument.startswith("filter="):
        act_filter = argument.split("=", 1)[1]
if act_filter not in config.ACT_FILTERS:
    raise SystemExit("Unknown filter: " + act_filter + ". Choose one of: " + ", ".join(config.ACT_FILTERS))

system = pipeline.load_pipeline(mode, config.LLM_MODEL_NAME, dry_run=dry_run, act_filter=act_filter)
print("Searching in:", act_filter)

if dry_run:
    print("Ready (dry run: no Gemini call).")
else:
    print("Ready. Using", config.LLM_MODEL_NAME)
print("Type a question and press Enter. Type q to quit.")

while True:
    try:
        question = input("\nQuestion: ")
    except EOFError:
        break
    if question.strip() == "q":
        break
    if question.strip() == "":
        continue

    try:
        output = system.answer_question(question, mode, config.TOP_K, dry_run=dry_run)
    except Exception as error:
        print("")
        print("The LLM call failed:")
        print(error)
        continue

    if not dry_run:
        print("")
        print("ANSWER:")
        print(output["answer"])

    print("")
    print("Sections that were given to the LLM (" + str(output["prompt_words"]) + " words):")
    for hit in output["hits"]:
        section = system.section_by_number[hit["key"]]
        name = corpus.unit_name(section["act_id"], section["section_no"])
        if act_filter == "all":
            name = config.ACTS[section["act_id"]]["name"] + ", " + name
        print("  " + name, "|", section["section_title"], "| score", round(hit["score"], 4))
