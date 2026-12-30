# A terminal helper for labelling the blind questions by hand.
#
# Usage:
#   python src/label_blind.py           the 37 Constitution questions (eval/blind/constitution_labels.csv)
#   python src/label_blind.py labour    the 19 Labour Half A questions (eval/blind/labour_half_a_labels.csv)
#   python src/label_blind.py labourb   the 19 Labour Half B questions, the final sealed test
#                                       (eval/blind/labour_half_b_labels.csv). The first time, the file is
#                                       made from the half-B rows of eval/blind/labour_split.csv with empty
#                                       labels. Label by reading the law only; commit the file before the run.
#   python src/label_blind.py kinds     quick pass over the Constitution file: ONLY the kind can change
#                                       (type, gold, answer and note are locked); skips rows with a kind
#   python src/label_blind.py recheck   re-check the 19 Labour Half A labels AFTER the one run, into a
#                                       separate file (eval/blind/labour_half_a_labels_rechecked.csv,
#                                       made from the frozen labels the first time). Only type, gold and
#                                       note change; kind and answer are locked. Each row ends with
#                                       "keep" (same as frozen) or "why REASON" (changed). The frozen
#                                       file is never written. Decide from the question and the law only.
#
# Opens the labels file and shows one question at a time (writer and line),
# starting at the first unfinished one. Every change is saved at once, so you can quit and resume.
# It reads the law only from the clean section files (data/clean/...). It never calls Gemini and
# never searches with the questions: "search" looks only for the word YOU type.
#
# Commands (type "help" to see them again). "show", "search" and "gold" use the law being labelled;
# the others always use the law they name, so the other law can be checked too:
#   show 27 | show Schedule 5 | show Preamble   print a unit of the law being labelled in full
#   search WORD                                 every unit of that law containing the word, with a snippet
#   article 27 | csearch WORD                   the Constitution (Article, search)
#   labour 31 | lsearch WORD                    the Labour Act (Section, search)
#   type single | multi | not_in_act
#   kind general | personal | opinion | foreign | practical | other   (from the question only)
#   gold 27 | gold 101; 131 | gold 106|107      the dev-set format; every number must exist in the law
#   answer TEXT                                 the reference answer
#   note TEXT                                   a note (e.g. "Labour Act Section 45 answers it")
#   next                                        move to the next unfinished question
#   go A 4                                      jump to writer A, line 4 (finished or not)
#   back                                        move to the previous question
#   quit                                        stop (everything is already saved)

import csv
import json
import os
import sys

import config
import corpus

LABELS_PATH = os.path.join(config.EVAL_DIR, "blind", "constitution_labels.csv")
LABOUR_LABELS_PATH = os.path.join(config.EVAL_DIR, "blind", "labour_half_a_labels.csv")
# Stage 9 final sealed test (plan, 29 Dec 2026)
SPLIT_PATH = os.path.join(config.EVAL_DIR, "blind", "labour_split.csv")
HALF_B_LABELS_PATH = os.path.join(config.EVAL_DIR, "blind", "labour_half_b_labels.csv")
LAW_NAMES = {"constitution": "the Constitution", "labour": "the Labour Act"}
COLUMNS = ["writer", "line", "question", "type", "kind", "gold_sections", "reference_answer", "notes"]
TYPES = ["single", "multi", "not_in_act"]
# What kind of question it is, decided by reading the question only (Ayush, 27 Dec 2026; plan "question kinds")
KINDS = ["general", "personal", "opinion", "foreign", "practical", "other"]
KIND_MEANINGS = """Kinds (read the question only):
  general    what the law says, in general
  personal   the asker's own case; the outcome depends on facts the law cannot know
  opinion    asks for a judgement or a view (fair? should?)
  foreign    about another country's law, or a comparison with it
  practical  forms, fees, offices, how to do it in practice
  other      none of these"""
LOCKED_IN_KIND_PASS = ["type", "gold", "answer", "note"]
RECHECK_PATH = os.path.join(config.EVAL_DIR, "blind", "labour_half_a_labels_rechecked.csv")
RECHECK_COLUMNS = COLUMNS + ["recheck"]   # "kept" or "changed: <reason>"
LOCKED_IN_RECHECK = ["kind", "answer"]
UNCLEAR = [("A", "9"), ("A", "10"), ("A", "18"), ("B", "13"), ("C", "8"), ("C", "12"), ("D", "33")]

HELP = """Commands (show, search and gold use the law being labelled):
  show 27 | show Schedule 5 | show Preamble    print a unit of the law being labelled
  search WORD                                  its units containing the word, with a snippet
  article 27      csearch WORD                 the Constitution
  labour 31       lsearch WORD                 the Labour Act
  type single | multi | not_in_act
  kind general | personal | opinion | foreign | practical | other
  gold 27 | gold 101; 131 | gold 106|107       (empty for not_in_act: type "gold" alone)
  answer TEXT     note TEXT
  next    back    go A 4 (jump to writer A, line 4)    quit    help"""


def load_law(act_id):
    with open(config.ACTS[act_id]["sections_path"], "r", encoding="utf-8") as f:
        sections = json.load(f)
    return sections, corpus.section_lookup(sections)


def load_rows(path):
    # Files made before the kind column existed get an empty kind (written out on the next save)
    with open(path, "r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        if row.get("kind") is None:
            row["kind"] = ""
    return rows


def save_rows(path, rows, columns=COLUMNS):
    # Write to a temporary file first, then replace: a crash can never leave half a file
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    os.replace(temporary, path)


def make_half_b_file(split_path=SPLIT_PATH, labels_path=HALF_B_LABELS_PATH):
    # Makes the empty Half B labels file from the split, only if it does not exist yet.
    # Returns how many questions it wrote (0 if the file already existed). Never prints a question.
    if os.path.exists(labels_path):
        return 0
    with open(split_path, "r", encoding="utf-8", newline="") as f:
        split_rows = list(csv.DictReader(f))
    rows = []
    for split_row in split_rows:
        if split_row["half"].strip() == "B":
            rows.append({"writer": split_row["writer"], "line": split_row["line"], "question": split_row["question"],
                         "type": "", "kind": "", "gold_sections": "", "reference_answer": "", "notes": ""})
    save_rows(labels_path, rows)
    return len(rows)


def has_kind(row):
    return row["kind"].strip() in KINDS


def row_problems(row, section_by_key=None, act_id="constitution"):
    # THE finished rule for one label row, used by this helper AND by blind_weight_check.check_labels
    # (so "finished" here always means "ready" for the runners). Never includes question text.
    # section_by_key None: the gold numbers are not looked up in the law (type and group count still are).
    where = "writer " + row["writer"] + " line " + row["line"]
    problems = []
    question_kind = row.get("kind", "").strip()
    question_type = row["type"].strip()
    gold = row["gold_sections"].strip()
    if question_kind not in KINDS:
        problems.append(where + ": kind is '" + question_kind + "', not one of " + ", ".join(KINDS))
    if row["reference_answer"].strip() == "":
        problems.append(where + ": no reference answer")
    if question_type not in TYPES:
        problems.append(where + ": type is '" + question_type + "', not one of " + ", ".join(TYPES))
        return problems
    if question_type == "not_in_act":
        if gold != "":
            problems.append(where + ": not_in_act but has a gold")
        return problems
    if gold == "":
        problems.append(where + ": " + question_type + " but no gold")
        return problems
    groups = corpus.gold_key_groups(gold, act_id, act_id)
    if section_by_key is not None:
        for group in groups:
            for key in group:
                if key not in section_by_key:
                    if act_id == "labour":
                        problems.append(where + ": gold '" + key + "' is not a Labour Act section")
                    else:
                        problems.append(where + ": gold '" + key + "' is not an Article, Schedule or the Preamble")
    if question_type == "single" and len(groups) != 1:
        problems.append(where + ": single but the gold has " + str(len(groups)) + " groups")
    if question_type == "multi" and len(groups) < 2:
        problems.append(where + ": multi but the gold has only one group")
    return problems


def is_finished(row, section_by_key=None, act_id="constitution"):
    return len(row_problems(row, section_by_key, act_id)) == 0


def find_row(rows, text):
    # "A 4" or "A:4" -> the index of writer A line 4; None if there is no such row
    parts = text.replace(":", " ").split()
    if len(parts) != 2:
        return None
    for i in range(len(rows)):
        if rows[i]["writer"].strip().upper() == parts[0].upper() and rows[i]["line"].strip() == parts[1]:
            return i
    return None


def say_problems(row, section_by_key, act_id, say):
    # What still stops this row from being finished (nothing printed when it is finished or untouched)
    problems = row_problems(row, section_by_key, act_id)
    untouched = row["type"].strip() == "" and row["gold_sections"].strip() == "" and row["reference_answer"].strip() == ""
    if len(problems) > 0 and not untouched:
        for problem in problems:
            say("Not finished: " + problem.split(": ", 1)[1])


def same_as_frozen(row, frozen_row):
    return (row["type"].strip() == frozen_row["type"].strip()
            and row["gold_sections"].strip() == frozen_row["gold_sections"].strip())


def recheck_problems(rows, frozen_rows):
    # Problems in a re-checked file (empty = complete and consistent). Writer and line only.
    problems = []
    if len(rows) != len(frozen_rows):
        return ["the re-checked file has " + str(len(rows)) + " rows, the frozen file " + str(len(frozen_rows))]
    for row, frozen_row in zip(rows, frozen_rows):
        where = "writer " + row["writer"] + " line " + row["line"]
        for column in ["writer", "line", "question", "kind", "reference_answer"]:
            if row[column] != frozen_row[column]:
                problems.append(where + ": " + column + " differs from the frozen label (it is locked)")
        status = row.get("recheck", "").strip()
        if status == "":
            problems.append(where + ": not re-checked yet")
        elif status == "kept" and not same_as_frozen(row, frozen_row):
            problems.append(where + ": marked kept, but type or gold differs from the frozen label")
        elif status.startswith("changed:") and same_as_frozen(row, frozen_row):
            problems.append(where + ": marked changed, but type and gold equal the frozen label")
        elif status != "kept" and not status.startswith("changed:"):
            problems.append(where + ": recheck is '" + status + "', not 'kept' or 'changed: ...'")
    return problems


def make_recheck_file(frozen_path, recheck_path):
    # The first time only: a copy of the frozen labels with an empty "recheck" column
    rows = load_rows(frozen_path)
    for row in rows:
        row["recheck"] = ""
    save_rows(recheck_path, rows, RECHECK_COLUMNS)


def next_unfinished(rows, start, finished=is_finished):
    # The first unfinished row at or after `start`; None if all of them are finished
    for i in range(start, len(rows)):
        if not finished(rows[i]):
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


def gold_problems(gold, section_by_key, act_id="constitution"):
    # Keys in a gold text that are not in the law (empty list = all fine)
    problems = []
    for group in corpus.gold_key_groups(gold, act_id, act_id):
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


def show_row(row, number, total, say, act_id="constitution"):
    say("")
    say("=" * 80)
    say("Question " + str(number) + " of " + str(total) + " | writer " + row["writer"] + " line " + row["line"])
    if act_id == "constitution" and (row["writer"], row["line"]) in UNCLEAR:
        say("(Unclear which law: check the Labour Act too.)")
    say(row["question"])
    say("-" * 80)
    say("type: " + row["type"] + " | kind: " + row["kind"] + " | gold: " + row["gold_sections"])
    say("answer: " + row["reference_answer"])
    say("note: " + row["notes"])


def show_unit(act_id, by_key, text, say):
    # Prints one unit of a law in full, or says it does not exist
    key = text.strip()
    if act_id == "constitution":
        key = unit_key(text)
    if key not in by_key:
        if act_id == "constitution":
            say("No Article, Schedule or Preamble '" + text + "'.")
        else:
            say("No Labour Act Section '" + text + "'.")
        return
    section = by_key[key]
    say(corpus.unit_heading(act_id, key, section["section_title"]))
    say(section["text"])


def show_search(act_id, sections, word, say):
    if word == "":
        say("Give a word, e.g. search leave")
        return
    found = search_law(act_id, sections, word)
    if act_id == "labour":
        say(str(len(found)) + " Labour Act section(s) contain '" + word + "':")
    else:
        say(str(len(found)) + " unit(s) contain '" + word + "':")
    for name, snippet in found:
        say("  " + name + " | ..." + snippet + "...")


def show_frozen(row, frozen_row, say):
    say("frozen: type " + frozen_row["type"] + " | gold " + frozen_row["gold_sections"]
        + " | re-check: " + (row.get("recheck", "") or "(not yet)"))


def run(path=LABELS_PATH, ask=input, say=print, act_id="constitution", kinds_only=False, frozen_path=None):
    # kinds_only: the quick pass that adds a kind to finished labels; nothing else can change
    # frozen_path: re-check mode; path is the re-checked copy, frozen_path the frozen labels (read only)
    recheck = frozen_path is not None
    constitution_sections, constitution_by_key = load_law("constitution")
    labour_sections, labour_by_key = load_law("labour")
    laws = {"constitution": (constitution_sections, constitution_by_key), "labour": (labour_sections, labour_by_key)}
    sections, section_by_key = laws[act_id]

    def finished(row):
        # the same rule as the runners' label check (row_problems)
        return is_finished(row, section_by_key, act_id)
    columns = COLUMNS
    if kinds_only:
        finished = has_kind
    if recheck:
        if not os.path.exists(path):
            make_recheck_file(frozen_path, path)
        frozen_rows = load_rows(frozen_path)
        columns = RECHECK_COLUMNS

        def finished(row):
            return row.get("recheck", "").strip() != ""
    rows = load_rows(path)
    done = len(rows) - sum(1 for row in rows if not finished(row))
    if recheck:
        say("Re-check of " + LAW_NAMES[act_id] + " labels: " + str(done) + " of " + str(len(rows))
            + " re-checked. Only type, gold and note change. End each with 'keep' or 'why REASON'.")
        say("Decide from the question and the law only, not from the system's answers or ranks.")
    elif kinds_only:
        say("Kind-only pass for " + LAW_NAMES[act_id] + ": " + str(done) + " of " + str(len(rows))
            + " have a kind. Only 'kind' changes; type, gold, answer and note are locked.")
        say(KIND_MEANINGS)
    else:
        say("Blind labels for " + LAW_NAMES[act_id] + ": " + str(done) + " of " + str(len(rows)) + " finished. Type 'help' for commands.")
    current = next_unfinished(rows, 0, finished)
    if current is None:
        say("All questions are finished.")
        return
    show_row(rows[current], current + 1, len(rows), say, act_id)
    if recheck:
        show_frozen(rows[current], frozen_rows[current], say)
    elif not kinds_only:
        say_problems(rows[current], section_by_key, act_id, say)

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

        if recheck and command in LOCKED_IN_RECHECK:
            say("Locked in the re-check: only type, gold and note change.")
        elif recheck and command == "keep":
            if same_as_frozen(row, frozen_rows[current]):
                row["recheck"] = "kept"
                save_rows(path, rows, columns)
                say("kept")
            else:
                say("Type or gold differs from the frozen label: give the reason with 'why REASON'.")
        elif recheck and command == "why":
            if rest == "":
                say("Give the reason, e.g. why 163 only names the office; the answer does not need it")
            elif same_as_frozen(row, frozen_rows[current]):
                say("Type and gold equal the frozen label: use 'keep'.")
            else:
                row["recheck"] = "changed: " + rest
                save_rows(path, rows, columns)
                say("change and reason saved")
        elif kinds_only and command in LOCKED_IN_KIND_PASS:
            say("Locked in the kind-only pass: only 'kind' changes. Run 'python src/label_blind.py' to change " + command + ".")
        elif command == "help":
            say(HELP)
            say(KIND_MEANINGS)
        elif command == "show":
            show_unit(act_id, section_by_key, rest, say)
        elif command == "article":
            show_unit("constitution", constitution_by_key, rest, say)
        elif command == "labour":
            show_unit("labour", labour_by_key, rest, say)
        elif command == "search":
            show_search(act_id, sections, rest, say)
        elif command == "csearch":
            show_search("constitution", constitution_sections, rest, say)
        elif command == "lsearch":
            if rest == "":
                say("Give a word, e.g. lsearch maternity")
            else:
                show_search("labour", labour_sections, rest, say)
        elif command == "type":
            if rest not in TYPES:
                say("Type must be one of: " + ", ".join(TYPES))
            else:
                row["type"] = rest
                if recheck:
                    row["recheck"] = ""   # a change must be confirmed again with keep or why
                save_rows(path, rows, columns)
                say("type saved: " + rest)
        elif command == "kind":
            if rest not in KINDS:
                say("Kind must be one of: " + ", ".join(KINDS))
            else:
                row["kind"] = rest
                save_rows(path, rows, columns)
                say("kind saved: " + rest)
        elif command == "gold":
            bad = gold_problems(rest, section_by_key, act_id)
            if len(bad) > 0:
                say("Not saved: not in " + LAW_NAMES[act_id] + ": " + ", ".join(bad))
            else:
                row["gold_sections"] = rest
                if recheck:
                    row["recheck"] = ""
                save_rows(path, rows, columns)
                say("gold saved: " + (rest if rest != "" else "(empty)"))
        elif command == "answer":
            row["reference_answer"] = rest
            save_rows(path, rows, columns)
            say("answer saved")
        elif command == "note":
            row["notes"] = rest
            save_rows(path, rows, columns)
            say("note saved")
        elif command == "next":
            if recheck and not finished(row):
                say("(Not re-checked yet: end it with 'keep' or 'why REASON'.)")
            elif kinds_only and not finished(row):
                say("(This question has no kind yet.)")
            elif not finished(row):
                say("(This question is not finished yet: it needs a type, a kind, a gold that fits the type, and an answer.)")
                say_problems(row, section_by_key, act_id, say)
            following = next_unfinished(rows, current + 1, finished)
            if following is None:
                following = next_unfinished(rows, 0, finished)
                if following is None or following == current:
                    done = len(rows) - sum(1 for one in rows if not finished(one))
                    say(str(done) + " of " + str(len(rows)) + " finished.")
                    if following is None:
                        say("All questions are finished.")
                        return
            current = following
            show_row(rows[current], current + 1, len(rows), say, act_id)
            if recheck:
                show_frozen(rows[current], frozen_rows[current], say)
        elif command == "go":
            target = find_row(rows, rest)
            if target is None:
                say("No question with that writer and line. Example: go A 4")
            else:
                current = target
                show_row(rows[current], current + 1, len(rows), say, act_id)
                if recheck:
                    show_frozen(rows[current], frozen_rows[current], say)
                elif not kinds_only:
                    say_problems(rows[current], section_by_key, act_id, say)
        elif command == "back":
            if current == 0:
                say("This is the first question.")
            else:
                current = current - 1
                show_row(rows[current], current + 1, len(rows), say, act_id)
                if recheck:
                    show_frozen(rows[current], frozen_rows[current], say)
        elif command == "quit":
            done = len(rows) - sum(1 for one in rows if not finished(one))
            say("Saved. " + str(done) + " of " + str(len(rows)) + " finished.")
            return
        else:
            say("Unknown command. Type 'help'.")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "labour":
        run(LABOUR_LABELS_PATH, act_id="labour")
    elif len(sys.argv) > 1 and sys.argv[1] == "labourb":
        made = make_half_b_file()
        if made > 0:
            print("Made " + HALF_B_LABELS_PATH + " with " + str(made) + " questions (labels empty).")
        run(HALF_B_LABELS_PATH, act_id="labour")
    elif len(sys.argv) > 1 and sys.argv[1] == "kinds":
        run(kinds_only=True)
    elif len(sys.argv) > 1 and sys.argv[1] == "recheck":
        run(RECHECK_PATH, act_id="labour", frozen_path=LABOUR_LABELS_PATH)
    elif len(sys.argv) > 1:
        raise SystemExit("Usage: python src/label_blind.py [labour | labourb | kinds | recheck]")
    else:
        run()
