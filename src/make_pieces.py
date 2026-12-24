# Usage: python src/make_pieces.py [act]     act = labour (default) or constitution
import json
import re
import sys

import config
import corpus

act_id = config.act_from_command_line(sys.argv)
in_path = config.ACTS[act_id]["chunks_path"]
out_path = config.ACTS[act_id]["pieces_path"]

with open(in_path, "r", encoding="utf-8") as f:
    sections = json.load(f)


def make_one_paragraph(text):
    lines = text.split("\n")
    result = ""
    for line in lines:
        line = line.strip()
        if line == "":
            continue
        if result == "":
            result = line
        elif result.endswith("-"):
            result = result + line
        else:
            result = result + " " + line
    result = re.sub(r"\s+", " ", result)
    return result


def starts_clause_one(line, title):
    # "12. Title: (1) ..."  or  "(1) ..."  (the Labour Act's only two forms)
    if ": (1)" in line or line.startswith("(1)"):
        return True
    # Constitution: two spaces after the colon (Article 158), or no colon at all (Articles 242, 245)
    if re.search(r":\s+\(1\)", line):
        return True
    if title != "" and (title + " (1)") in line:
        return True
    return False


def split_into_pieces(lines, title=""):
    # Look for the line where sub-section (1) starts. Only check the first 3 lines.
    start_index = -1
    for i in range(min(3, len(lines))):
        line = lines[i]
        if starts_clause_one(line, title):
            start_index = i
            break

    # No (1) near the top: keep the whole section as one piece
    if start_index == -1:
        return [lines]

    pieces = []
    current = list(lines[:start_index + 1])
    expected = 2

    for line in lines[start_index + 1:]:
        marker = "(" + str(expected) + ")"
        if line.startswith(marker):
            pieces.append(current)
            current = [line]
            expected = expected + 1
        else:
            current.append(line)

    pieces.append(current)
    return pieces


def is_grouped(lines):
    # Constitution Article 51: "(a) Policies relating to ...:" then "(1) ...", "(2) ...",
    # then "(b) Policies relating to ...:" and the clause numbers start again at (1).
    return len(lines) > 2 and lines[1].startswith("(a) ") and lines[2].startswith("(1)")


def split_grouped(lines):
    # Cut at each letter group, with the expected-next-letter rule: after (a) only "(b) " starts a group.
    # Then cut each group by its own clauses (1), (2), ... and remember the group's heading.
    letters = "abcdefghijklmnopqrstuvwxyz"
    groups = []
    current = list(lines[:2])        # the Article's first line + group (a)
    heading = lines[1]
    letter_index = 1
    for line in lines[2:]:
        if letter_index < len(letters) and line.startswith("(" + letters[letter_index] + ") "):
            groups.append((heading, current))
            current = [line]
            heading = line
            letter_index = letter_index + 1
        else:
            current.append(line)
    groups.append((heading, current))

    result = []
    for heading, group_lines in groups:
        # The group heading ends at its colon: "(i) Policies relating to Labour and Employment"
        short_heading = heading.split(":")[0].strip()
        # Find where clause (1) of this group starts, and cut the clauses from there
        start = -1
        for i in range(len(group_lines)):
            if group_lines[i].startswith("(1)"):
                start = i
                break
        if start == -1:
            result.append((short_heading, group_lines))
            continue
        current = list(group_lines[:start + 1])
        expected = 2
        for line in group_lines[start + 1:]:
            if line.startswith("(" + str(expected) + ")"):
                result.append((short_heading, current))
                current = [line]
                expected = expected + 1
            else:
                current.append(line)
        result.append((short_heading, current))
    return result


ITEMS_PER_SCHEDULE_PIECE = 8


def split_schedule(lines):
    # Schedules are numbered lists ("1. Defence ..." or "(1) From A draw ...").
    # Follow the numbers in order and cut a new piece every 8 items.
    pieces = []
    current = []
    expected = 1
    items_in_piece = 0
    for line in lines:
        is_next_item = line.startswith(str(expected) + ". ") or line.startswith("(" + str(expected) + ") ")
        if is_next_item:
            if items_in_piece == ITEMS_PER_SCHEDULE_PIECE:
                pieces.append(current)
                current = []
                items_in_piece = 0
            items_in_piece = items_in_piece + 1
            expected = expected + 1
        current.append(line)
    pieces.append(current)
    return pieces


def split_by_letters(lines):
    # One piece per lettered clause, (a) to (z). Used where a list is too long for the search
    # model's 512-token limit:
    #   - Labour Section 2 (Definitions): 1,028 tokens as one piece, so the model never read past
    #     the first half (row 8, "who counts as a labour", is definition (x)).
    #   - Labour Section 94(1) (the Labour Office's powers, (a) to (q)): 693 tokens.
    # Expected-next-letter rule: after (a) only a line starting "(b) " starts the next clause.
    # The intro line(s) go with (a).
    letters = "abcdefghijklmnopqrstuvwxyz"
    pieces = [[lines[0]]]
    letter_index = 0
    for line in lines[1:]:
        if letter_index < len(letters) and line.startswith("(" + letters[letter_index] + ") "):
            if letter_index > 0:
                pieces.append([])
            letter_index = letter_index + 1
        pieces[-1].append(line)
    return pieces


def split_by_province(lines):
    # Schedule 4 (Provinces and their districts): one piece per Province, the Province as
    # the group heading. The schedule's own heading lines go with the first Province.
    # The district numbers start again at 1 in every Province, so the 8-item cut does not fit.
    groups = []
    intro = []
    for line in lines:
        if line.startswith("Province No. "):
            groups.append((line, [line]))
        elif len(groups) == 0:
            intro.append(line)
        else:
            groups[-1][1].append(line)
    if len(groups) > 0:
        first_heading, first_lines = groups[0]
        groups[0] = (first_heading, intro + first_lines)
    return groups


def split_section(s):
    # Returns a list of (group heading, lines). The group heading is "" except in Article 51
    # and Schedule 4.
    lines = s["text"].split("\n")
    if s["section_no"] == "Schedule 4":
        return split_by_province(lines)
    if s["section_no"].startswith("Schedule "):
        pieces = split_schedule(lines)
    elif act_id == "labour" and s["section_title"] == "Definitions":
        # Only the Labour Act: the Constitution's Article 306 fits the model's limit, and
        # changing it would be a separate experiment
        pieces = split_by_letters(lines)
    elif act_id == "labour" and s["section_no"] == "94":
        # Sub-section (1) is a 17-item list: cut it by letters; (2) and (3) stay as they are
        sub_sections = split_into_pieces(lines, s["section_title"])
        pieces = split_by_letters(sub_sections[0]) + sub_sections[1:]
    elif is_grouped(lines):
        return split_grouped(lines)
    else:
        pieces = split_into_pieces(lines, s["section_title"])
    result = []
    for piece_lines in pieces:
        result.append(("", piece_lines))
    return result


all_pieces = []
sections_split = 0

for s in sections:
    pieces = split_section(s)

    if len(pieces) > 1:
        sections_split = sections_split + 1

    piece_number = 1
    for group_heading, piece_lines in pieces:
        piece_text = "\n".join(piece_lines)
        one_paragraph = make_one_paragraph(piece_text)

        label = (
            s["act"] + " " + str(s["year_bs"]) + " | "
            + s["chapter"] + " | "
            + corpus.unit_heading(act_id, s["section_no"], s["section_title"]) + " | "
        )
        if group_heading != "":
            label = label + group_heading + " | "
        if len(pieces) > 1:
            label = label + "Part " + str(piece_number) + " of " + str(len(pieces)) + " | "

        record = {
            "chunk_id": s["chunk_id"] + "_p" + str(piece_number),
            "act": s["act"],
            "year_bs": s["year_bs"],
            "chapter": s["chapter"],
            "section_no": s["section_no"],
            "section_title": s["section_title"],
            "piece_no": piece_number,
            "pieces_in_section": len(pieces),
            "page_start": s["page_start"],
            "page_end": s["page_end"],
            "text": piece_text,
            "text_for_embedding": label + one_paragraph,
        }
        all_pieces.append(record)
        piece_number = piece_number + 1

with open(out_path, "w", encoding="utf-8") as f:
    json.dump(all_pieces, f, ensure_ascii=False, indent=2)

# ---------- Report ----------
print("Sections:", len(sections))
print("Sections that were cut into pieces:", sections_split)
print("Total pieces:", len(all_pieces))

print("")
print("Long sections (over 400 words) that were NOT cut:")
for s in sections:
    word_count = len(s["text"].split())
    pieces = split_section(s)
    if word_count > 400 and len(pieces) == 1:
        print("   Section", s["section_no"], "|", s["section_title"], "|", word_count, "words")

for wanted in ["12", "163"]:
    print("")
    print("Pieces of Section", wanted)
    for p in all_pieces:
        if p["section_no"] == wanted:
            print("  ", p["piece_no"], "|", p["text_for_embedding"][:150])

print("")
print("Saved", out_path)