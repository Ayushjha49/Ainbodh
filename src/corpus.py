# Loads the processed Act data and the golden sets.
#
# Every piece and section gets two extra fields when loaded (not saved in the files):
#   "act_id" : "labour" or "constitution"
#   "key"    : the id used everywhere in search and scoring.
#              One Act  -> the plain number: "42"   (so the Labour results stay as they were)
#              "All"    -> Act and number:   "labour:42", "constitution:17"

import csv
import json
import numpy as np

import config
import metrics


def load_pieces():
    with open(config.PIECES_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def load_sections():
    with open(config.SECTIONS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def load_vectors():
    return np.load(config.VECTORS_PATH)


def unit_name(act_id, section_no):
    # "42" in the Labour Act -> "Section 42"; "17" in the Constitution -> "Article 17".
    # The Constitution's "Preamble" and "Schedule 5" are already full names.
    if section_no == "Preamble" or section_no.startswith("Schedule "):
        return section_no
    return config.ACTS[act_id]["unit"] + " " + section_no


def unit_heading(act_id, section_no, title):
    # "Section 42: Maternity leave" (the title is left out when it only repeats the name: "Preamble")
    name = unit_name(act_id, section_no)
    if title == "" or title == name:
        return name
    return name + ": " + title


def section_lookup(sections):
    # {"42": {...section 42...}, ...}
    by_number = {}
    for section in sections:
        by_number[section["section_no"]] = section
    return by_number


def section_key(act_filter, act_id, section_no):
    if len(config.ACT_FILTERS[act_filter]) == 1:
        return section_no
    return act_id + ":" + section_no


def load_act_data(act_filter="labour"):
    # Pieces, vectors and {key: section} for every Act in the filter, in the order of ACT_FILTERS.
    # Row i of the vectors always belongs to piece i.
    pieces = []
    vector_parts = []
    section_by_key = {}
    for act_id in config.ACT_FILTERS[act_filter]:
        act = config.ACTS[act_id]
        with open(act["pieces_path"], "r", encoding="utf-8") as f:
            act_pieces = json.load(f)
        with open(act["sections_path"], "r", encoding="utf-8") as f:
            act_sections = json.load(f)
        act_vectors = np.load(act["vectors_path"])
        if len(act_pieces) != len(act_vectors):
            raise ValueError("Pieces and vectors do not match for " + act_id)
        for piece in act_pieces:
            piece["act_id"] = act_id
            piece["key"] = section_key(act_filter, act_id, piece["section_no"])
            pieces.append(piece)
        for section in act_sections:
            section["act_id"] = act_id
            section["key"] = section_key(act_filter, act_id, section["section_no"])
            section_by_key[section["key"]] = section
        vector_parts.append(act_vectors)
    if len(vector_parts) == 1:
        vectors = vector_parts[0]
    else:
        vectors = np.concatenate(vector_parts)
    return pieces, vectors, section_by_key


def gold_key_groups(gold_text, act_id, act_filter):
    # The golden sets store plain numbers ("29; 31", alternatives "106|107").
    # Under "All" they become "labour:29", "labour:31". Returns groups, as metrics.gold_groups.
    groups = []
    for group in metrics.gold_groups(gold_text):
        keys = []
        for gold in group:
            keys.append(section_key(act_filter, act_id, gold))
        groups.append(keys)
    return groups


def gold_keys(gold_text, act_id, act_filter):
    # Every gold key in one flat list, alternatives included
    keys = []
    for group in gold_key_groups(gold_text, act_id, act_filter):
        for key in group:
            keys.append(key)
    return keys


def gold_text_for_results(gold_text, act_id, act_filter):
    # The gold as saved with each answer: "labour:29; labour:31", alternatives "106|107"
    parts = []
    for group in gold_key_groups(gold_text, act_id, act_filter):
        parts.append("|".join(group))
    return "; ".join(parts)


def load_golden_set(act_id="labour"):
    questions = []
    with open(config.ACTS[act_id]["golden_path"], "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            questions.append(row)
    return questions


def gold_groups_all(row, act_id):
    # Gold for the "All" filter, where a section of either Act may answer.
    # Returns a list of groups; each group is a list of keys, and finding ANY key of a
    # group counts as finding that group. An empty list = no Act answers the question.
    #   gold_all "constitution:39|labour:5"                  -> [["constitution:39", "labour:5"]]
    #   gold_all "constitution:34|labour:8;constitution:17"  -> two groups
    #   gold_all empty -> one group per strict gold section: "29;31" -> [["labour:29"], ["labour:31"]]
    # A not_in_act row can have a gold_all: it is answered by the OTHER Act (Constitution row 14).
    text = row.get("gold_all", "").strip()
    groups = []
    if text == "":
        return gold_key_groups(row["gold_sections"], act_id, "all")
    for part in text.split(";"):
        group = []
        for key in part.split("|"):
            key = key.strip()
            if key != "":
                group.append(key)
        if len(group) > 0:
            groups.append(group)
    return groups
