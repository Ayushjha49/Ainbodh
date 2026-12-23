# Loads the processed Labour Act data and the golden set.
# Later (Stage 5) this gets a per-Act setting.

import csv
import json
import numpy as np

import config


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


def load_golden_set():
    questions = []
    with open(config.GOLDEN_PATH, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            questions.append(row)
    return questions
