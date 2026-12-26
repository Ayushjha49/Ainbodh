# A terminal helper for labelling the blind Constitution questions by hand.
#
# Usage:
#   python src/label_blind.py
#
# Opens eval/blind/constitution_labels.csv and shows one question at a time (writer and line),
# starting at the first unfinished one. Every change is saved at once, so you can quit and resume.
# It reads the law only from the clean section files (data/clean/...). It never calls Gemini and
# never searches with the questions: "search" looks only for the word YOU type.
#
# Commands (type "help" to see them again):
#   show 27 | show Schedule 5 | show Preamble   print an Article, Schedule or the Preamble in full
#   search WORD                                 every Article containing the word, with a snippet
#   lsearch WORD                                every Labour Act section containing the word, with a snippet
#   labour 31                                   print Labour Act Section 31 (for the unclear questions)
#   type single | multi | not_in_act
#   gold 27 | gold 101; 131 | gold 106|107      the dev-set format; every number must exist
#   answer TEXT                                 the reference answer
#   note TEXT                                   a note (e.g. "Labour Act Section 45 answers it")
#   next                                        move to the next unfinished question
#   back                                        move to the previous question
#   quit                                        stop (everything is already saved)

import csv
import json
import os

import config
import corpus

LABELS_PATH = os.path.join(config.EVAL_DIR, "blind", "constitution_labels.csv")
COLUMNS = ["writer", "line", "question", "type", "gold_sections", "reference_answer", "notes"]
TYPES = ["single", "multi", "not_in_act"]
UNCLEAR = [("A", "9"), ("A", "10"), ("A", "18"), ("B", "13"), ("C", "8"), ("C", "12"), ("D", "33")]

HELP = """Commands:
  show 27 | show Schedule 5 | show Preamble    print an Article, Schedule or the Preamble
  search WORD                                  Articles containing the word, with a snippet
  lsearch WORD                                 Labour Act sections containing the word, with a snippet
  labour 31                                    print Labour Act Section 31
  type single | multi | not_in_act
  gold 27 | gold 101; 131 | gold 106|107       (empty for not_in_act: type "gold" alone)
  answer TEXT     note TEXT
  next    back    quit    help"""


def load_law(act_id):
    with open(config.ACTS[act_id]["sections_path"], "r", encoding="utf-8") as f:
        sections = json.load(f)
    return sections, corpus.section_lookup(sections)


def load_rows(path):
    with open(path, "r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def save_rows(path, rows):
    # Write to a temporary file first, then replace: a crash can never leave half a file
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    os.replace(temporary, path)


def is_finished(row):
    kind = row["type"].strip()
    if kind not in TYPES or row["reference_answer"].strip() == "":
        return False
    if kind == "not_in_act":
        return row["gold_sections"].strip() == ""
    return row["gold_sections"].strip() != ""


def next_unfinished(rows, start):
    # The first unfinished row at or after `start`; None if all of them are finished
    for i in range(start, len(rows)):
        if not is_finished(rows[i]):
            return i
    return None


def unit_key(text):
    # "27" -> "27"; "schedule 5" -> "Schedule 5"; "preamble" -> "Preamble"
    text = text.strip()
    if text.lower() == "preamble":
        return "Preamble"
    if text.lower().startswith("schedule"):
        return "Schedule " + text[len("schedule"):].strip()
    return text


def gold_problems(gold, section_by_key):
    # Keys in a gold text that are not in the Constitution (empty list = all fine)
    problems = []
    for group in corpus.gold_key_groups(gold, "constitution", "constitution"):
        for key in group:
            if key not in section_by_key:
                problems.append(key)
    return problems


def search_law(act_id, sections, word, snippet_width=70):
    # [(name, snippet), ...] for every unit whose text contains the word (any case)
    found = []
    word_lower = word.lower()
    for section in sections:
        text = section["text"]
        position = text.lower().find(word_lower)
        if position == -1:
            continue
        start = max(0, position - snippet_width // 2)
        snippet = text[start:start + snippet_width + len(word)].replace("\n", " ")
        found.append((corpus.unit_heading(act_id, section["section_no"], section["section_title"]), snippet))
    return found


def show_row(row, number, total, say):
    say("")
    say("=" * 80)
    say("Question " + str(number) + " of " + str(total) + " | writer " + row["writer"] + " line " + row["line"])
    if (row["writer"], row["line"]) in UNCLEAR:
        say("(Unclear which law: check the Labour Act too.)")
    say(row["question"])
    say("-" * 80)
    say("type: " + row["type"] + " | gold: " + row["gold_sections"])
    say("answer: " + row["reference_answer"])
    say("note: " + row["notes"])


def run(path=LABELS_PATH, ask=input, say=print):
    rows = load_rows(path)
    sections, section_by_key = load_law("constitution")
    labour_sections, labour_by_key = load_law("labour")
    done = len(rows) - sum(1 for row in rows if not is_finished(row))
    say("Blind Constitution labels: " + str(done) + " of " + str(len(rows)) + " finished. Type 'help' for commands.")
    current = next_unfinished(rows, 0)
    if current is None:
        say("All questions are finished.")
        return
    show_row(rows[current], current + 1, len(rows), say)

    while True:
        line = ask("> ").strip()
        if line == "":
            continue
        parts = line.split(" ", 1)
        command = parts[0].lower()
        rest = ""
        if len(parts) > 1:
            rest = parts[1].strip()
        row = rows[current]

        if command == "help":
            say(HELP)
        elif command == "show":
            key = unit_key(rest)
            if key not in section_by_key:
                say("No Article, Schedule or Preamble '" + rest + "'.")
            else:
                section = section_by_key[key]
                say(corpus.unit_heading("constitution", key, section["section_title"]))
                say(section["text"])
        elif command == "labour":
            if rest not in labour_by_key:
                say("No Labour Act Section '" + rest + "'.")
            else:
                section = labour_by_key[rest]
                say(corpus.unit_heading("labour", rest, section["section_title"]))
                say(section["text"])
        elif command == "search":
            if rest == "":
                say("Give a word, e.g. search information")
            else:
                found = search_law("constitution", sections, rest)
                say(str(len(found)) + " unit(s) contain '" + rest + "':")
                for name, snippet in found:
                    say("  " + name + " | ..." + snippet + "...")
        elif command == "lsearch":
            if rest == "":
                say("Give a word, e.g. lsearch maternity")
            else:
                found = search_law("labour", labour_sections, rest)
                say(str(len(found)) + " Labour Act section(s) contain '" + rest + "':")
                for name, snippet in found:
                    say("  " + name + " | ..." + snippet + "...")
        elif command == "type":
            if rest not in TYPES:
                say("Type must be one of: " + ", ".join(TYPES))
            else:
                row["type"] = rest
                save_rows(path, rows)
                say("type saved: " + rest)
        elif command == "gold":
            bad = gold_problems(rest, section_by_key)
            if len(bad) > 0:
                say("Not saved: not in the Constitution: " + ", ".join(bad))
            else:
                row["gold_sections"] = rest
                save_rows(path, rows)
                say("gold saved: " + (rest if rest != "" else "(empty)"))
        elif command == "answer":
            row["reference_answer"] = rest
            save_rows(path, rows)
            say("answer saved")
        elif command == "note":
            row["notes"] = rest
            save_rows(path, rows)
            say("note saved")
        elif command == "next":
            if not is_finished(row):
                say("(This question is not finished yet: it needs a type, a gold that fits the type, and an answer.)")
            following = next_unfinished(rows, current + 1)
            if following is None:
                following = next_unfinished(rows, 0)
                if following is None or following == current:
                    done = len(rows) - sum(1 for one in rows if not is_finished(one))
                    say(str(done) + " of " + str(len(rows)) + " finished.")
                    if following is None:
                        say("All questions are finished.")
                        return
            current = following
            show_row(rows[current], current + 1, len(rows), say)
        elif command == "back":
            if current == 0:
                say("This is the first question.")
            else:
                current = current - 1
                show_row(rows[current], current + 1, len(rows), say)
        elif command == "quit":
            done = len(rows) - sum(1 for one in rows if not is_finished(one))
            say("Saved. " + str(done) + " of " + str(len(rows)) + " finished.")
            return
        else:
            say("Unknown command. Type 'help'.")


if __name__ == "__main__":
    run()
