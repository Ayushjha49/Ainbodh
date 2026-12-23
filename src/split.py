# Usage: python src/split.py [act]     act = labour (default) or constitution
#
# Cuts the Act into its numbered units (Sections or Articles) with the
# expected-next-number rule: after unit N, only a line starting "N+1." starts a new unit.
# The Constitution also has a Preamble (before Article 1) and Schedules (after the
# last Article); each becomes one unit of its own, named "Preamble" and "Schedule 5".
import json
import re
import sys

import config

act_id = config.act_from_command_line(sys.argv)
act = config.ACTS[act_id]
in_path = act["lines_json"]
out_path = act["chunks_path"]

act_name = act["full_name"]
year_bs = act["year_bs"]
id_prefix = act["chunk_id_prefix"]

# A section start looks like:  12. Title...
section_pattern = re.compile(r"^(\d+)\.\s+(.*)$")

# A chapter heading looks like:  Chapter-22   (Part-22 in the Constitution)
chapter_pattern = re.compile(r"^" + act["heading"] + r"\s*[-–]\s*(\d+)$")

# A schedule heading is a line with only:  Schedule-5
schedule_pattern = re.compile(r"^Schedule\s*[-–]\s*(\d+)$")

with open(in_path, "r", encoding="utf-8") as f:
    lines = json.load(f)

chunks = []
current = None
current_chapter = ""
expected = 1
expected_schedule = 1
in_schedules = False
preamble = None

chapters_found = []
skipped_candidates = []
schedule_lines = []
lines_before_first_section = 0

i = 0
while i < len(lines):
    page = lines[i]["page"]
    text = lines[i]["text"]

    # Schedules (Constitution): "Schedule-N" alone on a line, in order 1, 2, 3, ...
    # Only looked for after the first Article, so references in the Preamble cannot match.
    schedule_match = schedule_pattern.match(text)
    if act["has_schedules"] and current is not None and schedule_match and int(schedule_match.group(1)) == expected_schedule:
        chunks.append(current)
        current = {
            "section_no": "Schedule " + str(expected_schedule),
            "chapter": "Schedules",
            "page_start": page,
            "page_end": page,
            "lines": [text],
        }
        expected_schedule = expected_schedule + 1
        in_schedules = True
        i = i + 1
        continue

    # Preamble (Constitution): from the line "Preamble:" to the first heading
    if act["has_preamble"] and current_chapter == "" and preamble is None and text.startswith("Preamble"):
        preamble = {
            "section_no": "Preamble",
            "chapter": "Preamble",
            "page_start": page,
            "page_end": page,
            "lines": [text],
        }
        i = i + 1
        continue

    # Rule 3: chapter heading. Remember it, and skip the title line after it.
    chapter_match = chapter_pattern.match(text)
    if chapter_match:
        chapter_number = chapter_match.group(1)
        chapter_title = ""
        if i + 1 < len(lines):
            chapter_title = lines[i + 1]["text"]
        current_chapter = act["heading"] + "-" + chapter_number + ": " + chapter_title
        chapters_found.append(current_chapter)
        i = i + 2
        continue

    # Rule 1: is this the section number we are waiting for?
    section_match = section_pattern.match(text)
    # With a Preamble (Constitution), units only start after the first heading (Part-1).
    # The title page lists the amendments as "1. ..." and "2. ...", which are not Articles.
    before_first_heading = act["has_preamble"] and current_chapter == ""
    if section_match and int(section_match.group(1)) == expected and not in_schedules and not before_first_heading:
        if current is not None:
            chunks.append(current)
        current = {
            "section_no": str(expected),
            "chapter": current_chapter,
            "page_start": page,
            "page_end": page,
            "lines": [text],
        }
        expected = expected + 1
        i = i + 1
        continue

    # A number-like line that was NOT the expected one: write it down to check later
    if section_match and not in_schedules:
        skipped_candidates.append((page, expected, text[:70]))

    # Note any line that begins with the word Schedule
    if text.startswith("Schedule"):
        schedule_lines.append((page, text[:70]))

    # Rule 2: every other line belongs to the section we are in
    if current is None and preamble is not None and current_chapter == "":
        preamble["lines"].append(text)
        preamble["page_end"] = page
    elif current is None:
        lines_before_first_section = lines_before_first_section + 1
    else:
        current["lines"].append(text)
        current["page_end"] = page

    i = i + 1

# Do not forget the last section
if current is not None:
    chunks.append(current)

# The Preamble goes first
if preamble is not None:
    chunks.insert(0, preamble)

# Build the final records
records = []
no_title_count = 0

def schedule_title(lines):
    # Schedule-5 / (Relating to clause (1) of Article 57, and Article 109) / List of Federal Powers
    # The "(Relating to ...)" note can run over two lines; the title is the line after it.
    position = 1
    if position < len(lines) and lines[position].startswith("("):
        while position < len(lines) and not lines[position].endswith(")"):
            position = position + 1
        position = position + 1
    if position < len(lines):
        return lines[position]
    return ""


heading_line = re.compile(r"^Province No\. \d+$")
item_line = re.compile(r"^(\d+)\.\s*(.*)$")


def regroup_column_lists(lines):
    # Schedule 4 prints the Provinces side by side. The PDF text gives a row of headings
    # first ("Province No. 1", "Province No. 2"), then the lists one after another in the
    # same left-to-right order:  1. Taplejung ... 14. Sunsari, 1. Saptari ... 8. Parsa.
    # Each list starts again at 1, so the expected-next-number rule finds where each list
    # ends; the k-th list belongs to the k-th heading of its row.
    # A line without a number continues the item above ("Susta)").
    # Stops with an error if the numbers or the counts do not fit, instead of guessing.
    intro = []
    position = 0
    while position < len(lines) and not heading_line.match(lines[position]):
        intro.append(lines[position])
        position = position + 1

    result = list(intro)
    while position < len(lines):
        headings = []
        while position < len(lines) and heading_line.match(lines[position]):
            headings.append(lines[position])
            position = position + 1
        lists = []
        while position < len(lines) and not heading_line.match(lines[position]):
            match = item_line.match(lines[position])
            if match:
                number = int(match.group(1))
                if number == 1:
                    lists.append([])
                elif len(lists) == 0 or number != len(lists[-1]) + 1:
                    raise ValueError("Unexpected list number in a column table: " + lines[position])
                lists[-1].append(str(number) + ". " + match.group(2).strip())
            else:
                if len(lists) == 0 or len(lists[-1]) == 0:
                    raise ValueError("Text before the first list item: " + lines[position])
                lists[-1][-1] = lists[-1][-1] + " " + lines[position].strip()
            position = position + 1
        if len(lists) != len(headings):
            raise ValueError(str(len(headings)) + " headings but " + str(len(lists)) + " lists near " + headings[0])
        for k in range(len(headings)):
            result.append(headings[k])
            for item in lists[k]:
                result.append(item)
    return result


def chunk_id_for(section_no):
    if section_no == "Preamble":
        return id_prefix + "_preamble"
    if section_no.startswith("Schedule "):
        return id_prefix + "_schedule" + section_no.split(" ")[1]
    return id_prefix + section_no


regrouped_tables = []
for c in chunks:
    if c["section_no"] in act.get("column_tables", []):
        c["lines"] = regroup_column_lists(c["lines"])
        regrouped_tables.append(c["section_no"])
    full_text = "\n".join(c["lines"])
    one_line = " ".join(c["lines"])

    if c["section_no"] == "Preamble":
        title = "Preamble"
    elif c["section_no"].startswith("Schedule "):
        title = schedule_title(c["lines"])
    else:
        # The title is the text between the number and the first colon
        after_number = re.sub(r"^\d+\.\s+", "", one_line)
        colon_position = after_number.find(":")
        clause_position = after_number.find(" (1)")
        if colon_position != -1 and colon_position < 250:
            title = after_number[:colon_position].strip()
        elif clause_position != -1 and clause_position < 250:
            # No colon after the title (Constitution Articles 242 and 245): the title ends at "(1)"
            title = after_number[:clause_position].strip()
        else:
            title = ""
            no_title_count = no_title_count + 1

    record = {
        "chunk_id": chunk_id_for(c["section_no"]),
        "act": act_name,
        "year_bs": year_bs,
        "chapter": c["chapter"],
        "section_no": c["section_no"],
        "section_title": title,
        "page_start": c["page_start"],
        "page_end": c["page_end"],
        "text": full_text,
    }
    records.append(record)

with open(out_path, "w", encoding="utf-8") as f:
    json.dump(records, f, ensure_ascii=False, indent=2)

# ---------- Report ----------
print(act["unit"] + "s found (with Preamble and Schedules):", len(records))
print("Last " + act["unit"] + " number found:", expected - 1)
if act["has_schedules"]:
    print("Schedules found:", expected_schedule - 1)
if act["has_preamble"]:
    print("Preamble found:", preamble is not None)
print("Lines before section 1 (preamble, ignored):", lines_before_first_section)
print("Units with no title found:", no_title_count)
print("Column tables put back in column order:", regrouped_tables)

print("")
print(act["heading"] + "s found:", len(chapters_found))
for ch in chapters_found:
    print("  ", ch)

print("")
print("Number-like lines that were NOT the expected number (first 25):")
for item in skipped_candidates[:25]:
    print("   page", item[0], "| expecting", item[1], "| line:", item[2])

print("")
print("Lines starting with Schedule:")
for item in schedule_lines:
    print("   page", item[0], "|", item[1])

print("")
print("5 longest sections (by words):")
sizes = []
for r in records:
    sizes.append((len(r["text"].split()), r["section_no"], r["section_title"]))
sizes.sort(reverse=True)
for s in sizes[:5]:
    print("  ", s[0], "words | Section", s[1], "|", s[2])

print("")
print("Saved", out_path)