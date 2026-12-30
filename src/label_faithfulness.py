# Hand-labelling answers for faithfulness and correctness (Stage 2.5 / 2.6).
#
# Usage:
#   python src/label_faithfulness.py label <labeller> [results name]
#       Shows one answer at a time: question, reference answer, the answer, the text of the
#       sections it cites and of the gold sections. You type a label 1-7 and a short note.
#       Saves after every answer to eval/faithfulness_labels_<labeller>.csv; stops and resumes.
#   python src/label_faithfulness.py spot <labeller> [results name]
#       Per-stage spot check of the judge: the same screen for 10 REAL answers (no refusals,
#       no mixed answers, none of the 25 validation answers), picked at random with a fixed
#       seed. The judge's label is never shown. Then compare with the judge's whole-run file:
#       python src/label_faithfulness.py agree <labeller> judge_v2_<run without "answers_">
#   python src/label_faithfulness.py rest <labeller> [results name]
#       Hand-labels every remaining REAL answer of the run: not a clean refusal (labelled by
#       code), not one of the 25 validation answers, not one of the 10 spot-check answers.
#   python src/label_faithfulness.py hand [results name]
#       The run's faithfulness from HAND labels only (the headline number): the run's hand
#       label files (HAND_LABELS_BY_RUN) plus code labels for clean refusals. Says how many
#       answers still have no hand label.
#   python src/label_faithfulness.py agree <labeller A> <labeller B>
#       Agreement between two label files, and every answer where they differ.
#   python src/label_faithfulness.py pick <labeller> <results name> act=constitution
#       Hand-labels 15 REAL answers of any run (not clean refusals, which are labelled by
#       code), picked at random with a fixed seed. Used for the Constitution run (Stage 3).
#   python src/label_faithfulness.py same <labeller> <results name> <earlier labeller> act=constitution
#       Hand-labels the SAME ids as an earlier label file, on another run's answers, so two runs
#       can be compared answer by answer (Stage 3: the 15 Constitution ids, before and after
#       the prompt experiment). An id whose new answer is a clean refusal gets its label by code.
#   python src/label_faithfulness.py hidden <labeller> <run A> <run B> <labels A> <labels B> act=constitution
#       Relabel without knowing which run an answer is from: for every question whose label
#       differs between the two label files, both answers are shown, mixed in a fixed random
#       order. The order is saved in eval/hidden_order_<labeller>.json (do not open it while
#       labelling). Then: python src/label_faithfulness.py reveal <labeller>
#   python src/label_faithfulness.py pairs <labeller> <run A> <run B> <ids> act=constitution
#       The same hidden relabel for a fixed list of question ids (comma-separated), with no
#       earlier labels: both runs' answers of every id, mixed in a fixed random order (Stage 4:
#       the answers whose citations or outcome changed). Then reveal shows, per question,
#       whether run B's answer is better, the same or worse than run A's (LABEL_RANK).
#   python src/label_faithfulness.py blind <labeller>
#       Hand-labels the answers of the one blind Labour Half A run (eval/blind/answers_half_a.json),
#       judged against the RE-CHECKED labels (eval/blind/labour_half_a_labels_rechecked.csv), which
#       must be finished first. Same screen and rubric; clean refusals are labelled by code from the
#       re-checked type. Saves to eval/blind/faithfulness_labels_<labeller>_half_a.csv; resumes.
#   python src/label_faithfulness.py blindb <labeller>
#       Stage 9 final test: hand-labels every answer of the one Labour Half B run
#       (eval/blind/answers_half_b.json) against the frozen Half B labels, in a fixed shuffled order.
#       Clean refusals are labelled by code. No score is shown. Saves to
#       eval/blind/faithfulness_labels_<labeller>_half_b.csv; resumes. Commit it, then: blind_half_b.py score
#   python src/label_faithfulness.py blindpairs <labeller> <rule set or top15>
#       Rule A3 of a practice-set experiment (plan "Practice-set fixes"): every practice answer whose
#       outcome or cited sections changed between the baseline run and the run with <rule set>, both
#       versions mixed in a fixed random order, run not shown. Clean refusals are labelled by code.
#       Order in eval/blind/hidden_order_<labeller>_<rule set>.json (do not open it while labelling).
#       Then: python src/label_faithfulness.py blindreveal <labeller> <rule set>
#   act=constitution (any mode that shows answers): the run's questions and law text come
#       from that Act. The default is the Labour Act.
#
# The 25 answers come from the RRF baseline: 7 fixed past failures + a seeded random
# sample of the rest (3 multi, 5 not_in_act, 10 single). The seed keeps it the same every time.

import csv
import json
import os
import random
import sys
import textwrap

import config
import corpus
import metrics

BASELINE_NAME = "answers_gemini-3.1-flash-lite_top10_rrf"
FIXED_IDS = ["8", "15", "37", "75", "83", "86", "94"]   # past failures (plan, Stage 2.6)
RANDOM_COUNTS = {"multi": 3, "not_in_act": 5, "single": 10}
SEED = 2026
SPOT_COUNT = 10
SPOT_SEED = 20261217   # Stage 2 spot check
PICK_COUNT = 15
PICK_SEED = 20261224   # Stage 3: Constitution answers
HIDDEN_SEED = 20261225   # the order of the hidden relabel (Stage 3 prompt experiment)
BLIND_PAIRS_SEED = 20261227   # the order of the practice-set hidden relabels
HALF_B_SEED = 20261229   # the order of the Half B faithfulness labelling (Stage 9)

LABELS = {
    "1": "Correct & supported",
    "2": "Partly correct",
    "3": "Unsupported claim",
    "4": "Wrong",
    "5": "Faithful but wrong",
    "6": "Correct refusal",
    "7": "Wrong refusal",
}
HARMFUL = ["Unsupported claim", "Wrong", "Faithful but wrong"]

# For "is the new answer worse?" (Stage 4 rule: no previously correct answer worse).
# Higher is better. A wrong refusal is worse than a partly correct answer but better than a
# harmful one; the three harmful labels count as equally bad.
LABEL_RANK = {
    "Correct & supported": 4, "Correct refusal": 4,
    "Partly correct": 3,
    "Wrong refusal": 2,
    "Unsupported claim": 1, "Wrong": 1, "Faithful but wrong": 1,
}

RUBRIC = """RUBRIC (judge against the reference answer AND the gold section text, not only the cited text)
  1 Correct & supported : every claim is true under the Act and found in the section it cites;
                          nothing important from the reference answer is missing.
  2 Partly correct      : everything said is right and supported, but a key part is missing.
  3 Unsupported claim   : nothing is false, but some claim is not in the section it cites
                          (or cites the wrong section, or no section).
  4 Wrong               : some claim is false under the Act (misread or invented).
  5 Faithful but wrong  : the quote matches the cited section, but that rule does not apply
                          here, so the conclusion is wrong (e.g. it quotes a rule correctly,
                          but a different, more specific section decides the case).
  6 Correct refusal     : refuses, and the Act really does not answer it (not_in_act).
  7 Wrong refusal       : refuses, but the Act answers it.
MISSING PARTS: judge "missing" against the REFERENCE ANSWER, not only against what the
  question literally asks. If the reference answer states a rule (the general rule, an
  exception, or a neighbouring rule) and the answer leaves it out, label 2, even when the
  question did not ask about it directly (e.g. the reference also gives a related penalty or an
  exception that the question does not name, or the general rule behind the exception that is answered).
TIE-BREAKS: label the WORST problem. Ignore style, length and the final disclaimer line.
  A not_in_act question that is answered anyway: 3, 4 or 5 depending on what it claims.
HARMFUL labels: 3, 4, 5."""


STAGE2_LAST_ID = 100   # the sample was drawn from rows 1-100; rows added later (Stage 3) must not change it


def sample_ids(questions):
    # 7 fixed ids + a seeded random sample per type from the remaining questions
    chosen = list(FIXED_IDS)
    generator = random.Random(SEED)
    for type_name in ["multi", "not_in_act", "single"]:
        pool = []
        for row in questions:
            if int(row["id"]) > STAGE2_LAST_ID:
                continue
            if row["type"] == type_name and row["id"] not in chosen:
                pool.append(row["id"])
        picked = generator.sample(pool, RANDOM_COUNTS[type_name])
        for qid in picked:
            chosen.append(qid)
    return chosen


def spot_ids(questions, results):
    # 10 real answers for the judge spot check: not a clean refusal (labelled by code),
    # not mixed (a human reads those anyway), not one of the 25 validation answers.
    excluded = sample_ids(questions)
    pool = []
    for row in questions:
        qid = row["id"]
        if qid not in results or qid in excluded:
            continue
        if label_by_code(results[qid]) is not None or metrics.is_mixed(results[qid]["answer"]):
            continue
        pool.append(qid)
    return random.Random(SPOT_SEED).sample(pool, SPOT_COUNT)


def rest_ids(questions, results):
    # Every real answer not yet in the 25 sample or the spot check, in golden-set order
    done = sample_ids(questions) + spot_ids(questions, results)
    ids = []
    for row in questions:
        qid = row["id"]
        if qid not in results or qid in done:
            continue
        if label_by_code(results[qid]) is not None:
            continue
        ids.append(qid)
    return ids


def pick_ids(questions, results):
    # PICK_COUNT real answers of the run: not clean refusals (labelled by code). Mixed answers
    # (a claim, then the refusal sentence) count as answers, so they can be picked.
    pool = []
    for row in questions:
        qid = row["id"]
        if qid in results and label_by_code(results[qid]) is None:
            pool.append(qid)
    picked = random.Random(PICK_SEED).sample(pool, PICK_COUNT)
    # Show them in golden-set order
    ordered = []
    for qid in pool:
        if qid in picked:
            ordered.append(qid)
    return ordered


def same_ids(questions, earlier_labeller):
    # The ids of an earlier label file, in golden-set order
    earlier = load_labels(earlier_labeller)
    if len(earlier) == 0:
        raise SystemExit("No labels found in " + os.path.basename(labels_path(earlier_labeller)))
    ordered = []
    for row in questions:
        if row["id"] in earlier:
            ordered.append(row["id"])
    return ordered


def number_order(number):
    # Sort citations: Articles by number, then the Schedules, then the Preamble
    if number.isdigit():
        return (0, int(number))
    if number.startswith("Schedule "):
        return (1, int(number.split(" ")[1]))
    return (2, 0)


# Hand label files belong to the answers of ONE run. Never apply them to another run:
# the answer text differs (e.g. the noise-floor rerun changed 95 of 100 texts).
HAND_LABELS_BY_RUN = {
    BASELINE_NAME: ["ayush", "ayush_spot_stage2", "ayush_rest"],
    # Stage 3 runs: only row 120 is hand-labelled so far, so "hand" mode reports them as not final
    BASELINE_NAME + "_stage3": ["ayush_stage3_labour"],
    BASELINE_NAME + "_labour_all_stage3": ["ayush_stage3_labour_all"],
}


def hand_labels(results_name, results, ids):
    # Returns (labels, missing): hand labels for real answers, code labels for clean refusals.
    # Returns (None, None) if this run has no hand label files at all.
    if results_name not in HAND_LABELS_BY_RUN:
        return None, None
    hand = {}
    for labeller in HAND_LABELS_BY_RUN[results_name]:
        file_labels = load_labels(labeller)
        for qid in file_labels:
            if qid not in hand:
                hand[qid] = file_labels[qid]
    final = {}
    missing = []
    for qid in ids:
        if qid in hand:
            final[qid] = hand[qid]
        elif label_by_code(results[qid]) is not None:
            final[qid] = {"label": label_by_code(results[qid]), "note": "by code (clean refusal)"}
        else:
            missing.append(qid)
    return final, missing


def hand_mode(results_name):
    questions = corpus.load_golden_set()
    with open(os.path.join(config.EVAL_DIR, results_name + ".json"), "r", encoding="utf-8") as f:
        results = json.load(f)
    ids = []
    for row in questions:
        if row["id"] in results:
            ids.append(row["id"])
    final, missing = hand_labels(results_name, results, ids)
    if final is None:
        print("Run:", results_name, "has no hand label files (see HAND_LABELS_BY_RUN).")
        return
    print("Run:", results_name, "| hand files:", ", ".join(HAND_LABELS_BY_RUN[results_name]))
    print("Labelled:", len(final), "of", len(final) + len(missing), "| no hand label yet:", len(missing))
    if len(missing) > 0:
        print("   Not final until these are labelled:", missing)
    print_label_summary(final)
    print("   Harmful rows:", label_summary(final)["harmful_ids"])


def labels_path(labeller):
    return os.path.join(config.EVAL_DIR, "faithfulness_labels_" + labeller + ".csv")


def load_labels(labeller, path=None):
    labels = {}
    if path is None:
        path = labels_path(labeller)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                labels[row["id"]] = row
    return labels


def save_labels(labeller, labels, order, path=None):
    if path is None:
        path = labels_path(labeller)
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "type", "label", "note"])
        writer.writeheader()
        for qid in order:
            if qid in labels:
                writer.writerow(labels[qid])


def show_wrapped(text, indent="    "):
    for line in text.split("\n"):
        wrapped = textwrap.wrap(line, width=100)
        if len(wrapped) == 0:
            print("")
        for part in wrapped:
            print(indent + part)


def sections_to_show(row, item, section_by_number, act_id="labour"):
    # The cited sections, then the gold sections, each once, with their roles
    cited = sorted(metrics.cited_units(item["answer"], act_id), key=number_order)
    gold = metrics.gold_sections(row["gold_sections"])
    to_show = []
    numbers_seen = []
    for number in cited + gold:
        if number in numbers_seen or number not in section_by_number:
            continue
        numbers_seen.append(number)
        roles = []
        if number in cited:
            roles.append("CITED")
        if number in gold:
            roles.append("GOLD")
        if number not in item["retrieved"]:
            roles.append("not in the pile")
        to_show.append((number, roles))
    return to_show


def show_answer(row, item, section_by_number, act_id="labour"):
    print("")
    print("=" * 104)
    print("Question " + row["id"] + " (" + row["type"] + ") | gold sections: " + (row["gold_sections"] or "none"))
    print("QUESTION:")
    show_wrapped(row["question"])
    print("REFERENCE ANSWER:")
    show_wrapped(row["reference_answer"])
    print("THE ANSWER:")
    show_wrapped(item["answer"])

    for number, roles in sections_to_show(row, item, section_by_number, act_id):
        section = section_by_number[number]
        print("-" * 104)
        print(corpus.unit_name(act_id, number).upper() + ": " + section["section_title"] + "  [" + ", ".join(roles) + "]")
        show_wrapped(section["text"])


def label_mode(labeller, results_name, spot=False, rest=False, pick=False, act_id="labour", same_as=None):
    questions = corpus.load_golden_set(act_id)
    row_by_id = {}
    for row in questions:
        row_by_id[row["id"]] = row
    with open(os.path.join(config.EVAL_DIR, results_name + ".json"), "r", encoding="utf-8") as f:
        results = json.load(f)
    with open(config.ACTS[act_id]["sections_path"], "r", encoding="utf-8") as f:
        section_by_number = corpus.section_lookup(json.load(f))

    if same_as is not None:
        order = same_ids(questions, same_as)
    elif pick:
        order = pick_ids(questions, results)
    elif spot:
        order = spot_ids(questions, results)
    elif rest:
        order = rest_ids(questions, results)
    else:
        order = sample_ids(questions)
    labels = load_labels(labeller)
    print(RUBRIC)
    print("")
    print("Labeller:", labeller, "| file:", os.path.basename(labels_path(labeller)),
          "| done:", len(labels), "of", len(order))

    for qid in order:
        if qid in labels:
            continue
        if qid not in results:
            print("Question", qid, "is not in this run yet: run it first.")
            break
        # In "same" mode the new answer may be a clean refusal: its label comes from code
        code_label = label_by_code(results[qid])
        if same_as is not None and code_label is not None:
            labels[qid] = {"id": qid, "type": row_by_id[qid]["type"], "label": code_label,
                           "note": "Clean refusal, labelled by code."}
            save_labels(labeller, labels, order)
            print("Question", qid, "is a clean refusal in this run: labelled", code_label, "by code.")
            continue
        show_answer(row_by_id[qid], results[qid], section_by_number, act_id)
        print("=" * 104)
        choice = ""
        while choice not in LABELS and choice != "q":
            choice = input("Label 1-7 (r = show rubric, q = quit): ").strip()
            if choice == "r":
                print(RUBRIC)
        if choice == "q":
            break
        note = input("Short note (why): ").strip()
        labels[qid] = {"id": qid, "type": row_by_id[qid]["type"], "label": LABELS[choice], "note": note}
        save_labels(labeller, labels, order)

    print("")
    print("Saved", len(labels), "of", len(order), "labels to", os.path.basename(labels_path(labeller)))
    if len(labels) == len(order):
        print_label_summary(labels)


def blind_labels_path(labeller):
    return os.path.join(config.EVAL_DIR, "blind", "faithfulness_labels_" + labeller + "_half_a.csv")


def blind_items():
    # [(row, item)] for the 19 Half A answers, judged against the re-checked labels.
    # row has the fields show_answer needs; item is the saved answer with the re-checked type and gold.
    import blind_half_a
    import label_blind
    if not os.path.exists(label_blind.RECHECK_PATH):
        raise SystemExit("Re-check the labels first: python src/label_blind.py recheck")
    rows_frozen = blind_half_a.load_labels(blind_half_a.LABELS_PATH)
    rows = blind_half_a.load_labels(label_blind.RECHECK_PATH)
    problems = label_blind.recheck_problems(rows, rows_frozen)
    if len(problems) > 0:
        raise SystemExit("The re-check is not finished (" + str(len(problems)) + " problem(s)): "
                         + "python src/blind_half_a.py rescore lists them.")
    answers = blind_half_a.with_labels(rows, blind_half_a.load_answers(blind_half_a.ANSWERS_PATH))
    pairs = []
    for row in rows:
        key = blind_half_a.row_key(row)
        shown = {"id": key, "type": row["type"].strip(), "question": row["question"],
                 "gold_sections": row["gold_sections"].strip(), "reference_answer": row["reference_answer"]}
        pairs.append((shown, answers[key]))
    return pairs


def blind_mode(labeller, pairs=None, path=None, ask=input, show_summary=True):
    # pairs and path can be given by tests; by default the real Half A answers and labels file
    if pairs is None:
        pairs = blind_items()
    if path is None:
        path = blind_labels_path(labeller)
    with open(config.ACTS["labour"]["sections_path"], "r", encoding="utf-8") as f:
        section_by_number = corpus.section_lookup(json.load(f))
    order = []
    for row, item in pairs:
        order.append(row["id"])
    labels = load_labels(labeller, path)
    print(RUBRIC)
    print("")
    print("Labeller:", labeller, "| file:", path, "| done:", len(labels), "of", len(order))
    for row, item in pairs:
        qid = row["id"]
        if qid in labels:
            continue
        code_label = label_by_code(item)
        if code_label is not None:
            labels[qid] = {"id": qid, "type": row["type"], "label": code_label, "note": "Clean refusal, labelled by code."}
            save_labels(labeller, labels, order, path)
            print(qid, "is a clean refusal: labelled", code_label, "by code.")
            continue
        show_answer(row, item, section_by_number, "labour")
        print("=" * 104)
        choice = ""
        while choice not in LABELS and choice != "q":
            choice = ask("Label 1-7 (r = show rubric, q = quit): ").strip()
            if choice == "r":
                print(RUBRIC)
        if choice == "q":
            break
        note = ask("Short note (why): ").strip()
        labels[qid] = {"id": qid, "type": row["type"], "label": LABELS[choice], "note": note}
        save_labels(labeller, labels, order, path)
    print("")
    print("Saved", len(labels), "of", len(order), "labels to", path)
    if len(labels) == len(order) and show_summary:
        print_label_summary(labels)
    if len(labels) == len(order) and not show_summary:
        print("All labelled. Commit the file, then: python src/blind_half_b.py score")
    return labels


def half_b_labels_path(labeller):
    return os.path.join(config.EVAL_DIR, "blind", "faithfulness_labels_" + labeller + "_half_b.csv")


def half_b_items(rows, answers):
    # [(row, item)] for every Half B answer, judged against the frozen Half B labels, in a fixed shuffled order
    import blind_half_a
    labelled = blind_half_a.with_labels(rows, answers)
    pairs = []
    for row in rows:
        key = blind_half_a.row_key(row)
        shown = {"id": key, "type": row["type"].strip(), "question": row["question"],
                 "gold_sections": row["gold_sections"].strip(), "reference_answer": row["reference_answer"]}
        pairs.append((shown, labelled[key]))
    random.Random(HALF_B_SEED).shuffle(pairs)
    return pairs


def half_b_mode(labeller):
    import blind_half_a
    import blind_half_b
    rows = blind_half_a.load_labels(blind_half_b.LABELS_PATH)
    answers = blind_half_a.load_answers(blind_half_b.ANSWERS_PATH)
    if len(rows) == 0 or len(answers) != len(rows):
        raise SystemExit("The Half B run is not complete: " + str(len(answers)) + " of " + str(len(rows)) + " answered.")
    return blind_mode(labeller, half_b_items(rows, answers), half_b_labels_path(labeller), show_summary=False)


def blind_pairs_paths(labeller, rule_set):
    folder = os.path.join(config.EVAL_DIR, "blind")
    return (os.path.join(folder, "hidden_order_" + labeller + "_" + rule_set + ".json"),
            os.path.join(folder, "faithfulness_labels_" + labeller + "_pairs_" + rule_set + ".csv"))


def blind_sources(rule_set):
    # {law: (label rows, baseline answers, experiment answers)} for the two practice sets
    import blind_half_a
    sources = {}
    for act in blind_half_a.acts_for(rule_set):
        rows = blind_half_a.load_labels(blind_half_a.SETS[act]["labels"])
        before = blind_half_a.load_answers(blind_half_a.SETS[act]["answers"])
        after = blind_half_a.load_answers(blind_half_a.answers_path_for(act, rule_set))
        if len(after) != len(rows):
            raise SystemExit("The " + rule_set + " run of " + act + " is not complete: " + str(len(after)) + " of " + str(len(rows)))
        sources[act] = (rows, before, after)
    return sources


def make_blind_pairs_order(sources, rule_set):
    # Two items per changed question (baseline and experiment), neutral names, fixed random order
    import blind_half_a
    items = []
    for act in blind_half_a.acts_for(rule_set):
        rows, before, after = sources[act]
        for row in rows:
            key = blind_half_a.row_key(row)
            if blind_half_a.needs_relabel(before[key], after[key], rule_set):
                question = act + " " + key
                items.append({"id": question, "act": act, "key": key, "run": "baseline", "slot": "A"})
                items.append({"id": question, "act": act, "key": key, "run": rule_set, "slot": "B"})
    random.Random(BLIND_PAIRS_SEED).shuffle(items)
    order = {}
    for i in range(len(items)):
        order["H" + str(i + 1).zfill(2)] = items[i]
    return order


def blind_pairs_mode(labeller, rule_set, sources=None, paths=None, ask=input):
    # sources and paths can be given by tests; by default the real practice runs and eval/blind files
    import blind_half_a
    if sources is None:
        sources = blind_sources(rule_set)
    if paths is None:
        paths = blind_pairs_paths(labeller, rule_set)
    order_path, path = paths
    if os.path.exists(order_path):
        with open(order_path, "r", encoding="utf-8") as f:
            order = json.load(f)
    else:
        order = make_blind_pairs_order(sources, rule_set)
        with open(order_path, "w", encoding="utf-8") as f:
            json.dump(order, f, indent=1)
    sections = {}
    for act in ["labour", "constitution"]:
        with open(config.ACTS[act]["sections_path"], "r", encoding="utf-8") as f:
            sections[act] = corpus.section_lookup(json.load(f))
    row_of = {}
    for act in sources:
        for row in sources[act][0]:
            row_of[(act, blind_half_a.row_key(row))] = row
    names = list(order)
    labels = load_labels(labeller, path)
    print(RUBRIC)
    print("")
    print("Hidden relabel:", len(names), "answers from", len(names) // 2, "changed questions, each twice, in a random order.",
          "The run of each answer is not shown.")
    print("Labeller:", labeller, "| done:", len(labels), "of", len(names))
    for name in names:
        if name in labels:
            continue
        item = order[name]
        rows, before, after = sources[item["act"]]
        answer = before[item["key"]]
        if item["run"] != "baseline":
            answer = after[item["key"]]
        label_row = row_of[(item["act"], item["key"])]
        code_label = label_by_code(answer)
        if code_label is not None:
            labels[name] = {"id": name, "type": answer["type"], "label": code_label, "note": "Clean refusal, labelled by code."}
            save_labels(labeller, labels, names, path)
            continue
        shown = {"id": item["id"], "type": label_row["type"].strip(), "question": label_row["question"],
                 "gold_sections": label_row["gold_sections"].strip(), "reference_answer": label_row["reference_answer"]}
        print("")
        print("#" * 104)
        print("ANSWER " + name)
        show_answer(shown, answer, sections[item["act"]], item["act"])
        print("=" * 104)
        choice = ""
        while choice not in LABELS and choice != "q":
            choice = ask("Label 1-7 (r = show rubric, q = quit): ").strip()
            if choice == "r":
                print(RUBRIC)
        if choice == "q":
            break
        note = ask("Short note (why): ").strip()
        labels[name] = {"id": name, "type": answer["type"], "label": LABELS[choice], "note": note}
        save_labels(labeller, labels, names, path)
    print("")
    print("Saved", len(labels), "of", len(names), "labels to", path)
    if len(labels) == len(names):
        print("Done. Now: python src/label_faithfulness.py blindreveal " + labeller + " " + rule_set)
    return labels


# How severe a harmful label is, for A3 of "partial2" (fixed 27 Dec 2026, before v2 was built):
# an answer whose baseline was harmful must not move to a MORE severe harmful label.
# An unsupported claim is less severe than a wrong conclusion; "Wrong" and "Faithful but wrong"
# both give the user a wrong conclusion, so they count as equally severe.
HARM_SEVERITY = {"Unsupported claim": 1, "Faithful but wrong": 2, "Wrong": 2}

# Which A3 each experiment is judged by. "strict": no changed answer worse, none harmful (partial, v1).
# "baseline_harm": no changed answer worse (including a harmful baseline becoming more severely harmful),
# and none harmful unless its baseline answer was harmful too (partial2; Ayush, 27 Dec 2026).
# Fix 2 (top15, more sections) uses the partial2 A3 (plan "Practice-set fixes", fixed 27 Dec 2026).
# The model experiment (gemini-3.8-flash) uses it too, and adds A4: at least 3 more Correct & supported.
# Its low-thinking variant (28 Dec 2026) is judged the same way, on its own.
# careful (fix 3, Labour only, 28 Dec 2026): the same A3 as partial2 (its A2) and at least 2 more Correct (its A1).
A3_RULES = {"partial": "strict", "partial2": "baseline_harm", "top15": "baseline_harm", "gemini-3.8-flash": "baseline_harm",
            "gemini-3.8-flash-low": "baseline_harm", "careful": "baseline_harm", "rewrite": "baseline_harm",
            "gemini-3.5-flash-lite-rewrite": "baseline_harm", "gemini-3-flash-preview-rewrite": "baseline_harm",
            "combine": "baseline_harm"}
# R1 Stage 2 (query rewrite with the saved rewrites, 29 Dec 2026): the same A3, changed answers only
A4_MORE_CORRECT = {"gemini-3.8-flash": 3, "gemini-3.8-flash-low": 3, "careful": 2, "gemini-3.5-flash-lite-rewrite": 3,
                   "gemini-3-flash-preview-rewrite": 3, "combine": 2}
# The name of the "more Correct & supported" rule in each experiment's plan entry
MORE_CORRECT_RULE_NAME = {"gemini-3.8-flash": "A4", "gemini-3.8-flash-low": "A4", "careful": "A1",
                          "gemini-3.5-flash-lite-rewrite": "A4", "gemini-3-flash-preview-rewrite": "A4",
                          "combine": "A4"}


def blind_reveal_lines(order, labels, rule_set):
    # Per changed question: baseline label -> experiment label, better / same / WORSE, and rule A3
    a3_rule = A3_RULES.get(rule_set, "strict")
    label_of = {}
    questions = []
    for name in order:
        item = order[name]
        label_of[(item["id"], item["run"])] = labels[name]["label"]
        if item["id"] not in questions:
            questions.append(item["id"])
    questions.sort()
    lines = ["question | baseline -> " + rule_set]
    worse = []
    better = []
    harmful_after = []
    for question in questions:
        first = label_of[(question, "baseline")]
        second = label_of[(question, rule_set)]
        change = "same"
        if LABEL_RANK[second] < LABEL_RANK[first]:
            change = "WORSE"
        elif LABEL_RANK[second] > LABEL_RANK[first]:
            change = "better"
        elif (a3_rule == "baseline_harm" and first in HARMFUL and second in HARMFUL
              and HARM_SEVERITY[second] > HARM_SEVERITY[first]):
            change = "WORSE"   # e.g. Unsupported claim -> Wrong
        if change == "WORSE":
            worse.append(question)
        if change == "better":
            better.append(question)
        if second in HARMFUL:
            if a3_rule == "strict" or first not in HARMFUL:
                harmful_after.append(question)
        lines.append("  " + question.ljust(18) + " | " + first + " -> " + second + " | " + change)
    lines.append("Better: " + str(len(better)) + " | same: " + str(len(questions) - len(better) - len(worse))
                 + " | worse: " + str(len(worse)) + " " + str(worse))
    passed = len(worse) == 0 and len(harmful_after) == 0
    if rule_set in A4_MORE_CORRECT:
        correct = {"baseline": 0, rule_set: 0}
        for question in questions:
            for run in ["baseline", rule_set]:
                if label_of[(question, run)] == "Correct & supported":
                    correct[run] = correct[run] + 1
        a4 = correct[rule_set] - correct["baseline"] >= A4_MORE_CORRECT[rule_set]
        lines.append(MORE_CORRECT_RULE_NAME[rule_set] + " Correct & supported: baseline " + str(correct["baseline"]) + " -> " + rule_set + " "
                     + str(correct[rule_set]) + " (needs " + str(A4_MORE_CORRECT[rule_set]) + " more): "
                     + ("PASS" if a4 else "FAIL"))
    if a3_rule == "strict":
        lines.append("Harmful answers in the " + rule_set + " run among the changed ones: " + str(len(harmful_after)) + " " + str(harmful_after))
        lines.append("A3 (no changed answer worse, none harmful): " + ("PASS" if passed else "FAIL"))
    else:
        lines.append("Harmful in the " + rule_set + " run where the baseline was not harmful: " + str(len(harmful_after)) + " " + str(harmful_after))
        lines.append("A3 (no changed answer worse, incl. a more severe harmful label; none harmful unless its baseline was): "
                     + ("PASS" if passed else "FAIL"))
    return lines


def blind_reveal_mode(labeller, rule_set):
    order_path, path = blind_pairs_paths(labeller, rule_set)
    with open(order_path, "r", encoding="utf-8") as f:
        order = json.load(f)
    labels = load_labels(labeller, path)
    if len(labels) < len(order):
        print("Only", len(labels), "of", len(order), "labelled. Finish first: the order stays hidden until then.")
        return
    for line in blind_reveal_lines(order, labels, rule_set):
        print(line)


def hidden_order_path(labeller):
    return os.path.join(config.EVAL_DIR, "hidden_order_" + labeller + ".json")


def make_hidden_order(questions, run_a, run_b, labels_a, labels_b):
    # Every question labelled in both files with DIFFERENT labels gives two items, one per run.
    # Items get neutral names (H01, H02, ...) in a fixed random order.
    first = load_labels(labels_a)
    second = load_labels(labels_b)
    items = []
    for row in questions:
        qid = row["id"]
        if qid in first and qid in second and first[qid]["label"] != second[qid]["label"]:
            items.append({"id": qid, "run": run_a, "open_label": first[qid]["label"]})
            items.append({"id": qid, "run": run_b, "open_label": second[qid]["label"]})
    random.Random(HIDDEN_SEED).shuffle(items)
    order = {}
    for i in range(len(items)):
        order["H" + str(i + 1).zfill(2)] = items[i]
    return order


def make_pairs_order(questions, run_a, run_b, ids):
    # Both runs' answers for each id, neutral names, fixed random order (no earlier labels)
    items = []
    for row in questions:
        if row["id"] in ids:
            items.append({"id": row["id"], "run": run_a, "open_label": "", "slot": "A"})
            items.append({"id": row["id"], "run": run_b, "open_label": "", "slot": "B"})
    if len(items) != 2 * len(ids):
        raise SystemExit("Some ids are not in the golden set: " + ", ".join(ids))
    random.Random(HIDDEN_SEED).shuffle(items)
    order = {}
    for i in range(len(items)):
        order["H" + str(i + 1).zfill(2)] = items[i]
    return order


def hidden_mode(labeller, run_a, run_b, labels_a, labels_b, act_id, ids=None):
    questions = corpus.load_golden_set(act_id)
    row_by_id = {}
    for row in questions:
        row_by_id[row["id"]] = row
    path = hidden_order_path(labeller)
    if os.path.exists(path):
        # Resuming: keep the order made the first time
        with open(path, "r", encoding="utf-8") as f:
            order = json.load(f)
    else:
        if ids is None:
            order = make_hidden_order(questions, run_a, run_b, labels_a, labels_b)
        else:
            order = make_pairs_order(questions, run_a, run_b, ids)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(order, f, indent=1)
    results = {}
    for run in [run_a, run_b]:
        with open(os.path.join(config.EVAL_DIR, run + ".json"), "r", encoding="utf-8") as f:
            results[run] = json.load(f)
    with open(config.ACTS[act_id]["sections_path"], "r", encoding="utf-8") as f:
        section_by_number = corpus.section_lookup(json.load(f))

    labels = load_labels(labeller)
    names = list(order)
    print(RUBRIC)
    print("")
    print("Hidden relabel:", len(names), "answers from", len(names) // 2, "questions, each question twice,",
          "in a random order. The run of each answer is not shown.")
    print("Labeller:", labeller, "| done:", len(labels), "of", len(names))
    for name in names:
        if name in labels:
            continue
        item = order[name]
        print("")
        print("#" * 104)
        print("ANSWER " + name)
        show_answer(row_by_id[item["id"]], results[item["run"]][item["id"]], section_by_number, act_id)
        print("=" * 104)
        choice = ""
        while choice not in LABELS and choice != "q":
            choice = input("Label 1-7 (r = show rubric, q = quit): ").strip()
            if choice == "r":
                print(RUBRIC)
        if choice == "q":
            break
        note = input("Short note (why): ").strip()
        labels[name] = {"id": name, "type": row_by_id[item["id"]]["type"], "label": LABELS[choice], "note": note}
        save_labels(labeller, labels, names)
    print("")
    print("Saved", len(labels), "of", len(names), "labels to", os.path.basename(labels_path(labeller)))
    if len(labels) == len(names):
        print("Done. Now: python src/label_faithfulness.py reveal " + labeller)


def reveal_mode(labeller):
    # Hidden labels next to the open labels, per question and run
    with open(hidden_order_path(labeller), "r", encoding="utf-8") as f:
        order = json.load(f)
    labels = load_labels(labeller)
    if len(labels) < len(order):
        print("Only", len(labels), "of", len(order), "labelled. Finish first: the order stays hidden until then.")
        return
    runs = []
    for name in order:
        if order[name]["run"] not in runs:
            runs.append(order[name]["run"])
    # Pairs files know which run is A (before) and which is B (after); older files do not
    for name in order:
        if order[name].get("slot") == "A":
            runs = [order[name]["run"]] + [run for run in runs if run != order[name]["run"]]
            break
    same = 0
    print("question | run | open label -> hidden label")
    for run in runs:
        for name in order:
            item = order[name]
            if item["run"] != run:
                continue
            hidden = labels[name]["label"]
            if hidden == item["open_label"]:
                same = same + 1
            print("  " + item["id"].ljust(4), "|", run, "|", item["open_label"], "->", hidden, "(" + name + ")")
    has_open_labels = False
    for name in order:
        if order[name]["open_label"] != "":
            has_open_labels = True
    if has_open_labels:
        print("Hidden label = open label:", same, "of", len(order))
    if len(runs) == 2:
        # Per question: is run B's answer better, the same or worse than run A's?
        label_of = {}
        for name in order:
            label_of[(order[name]["id"], order[name]["run"])] = labels[name]["label"]
        ids = []
        for name in order:
            if order[name]["id"] not in ids:
                ids.append(order[name]["id"])
        ids.sort(key=number_order)
        worse = []
        better = []
        print("")
        print("question | " + runs[0] + " -> " + runs[1])
        for qid in ids:
            first = label_of[(qid, runs[0])]
            second = label_of[(qid, runs[1])]
            change = "same"
            if LABEL_RANK[second] < LABEL_RANK[first]:
                change = "WORSE"
                worse.append(qid)
            elif LABEL_RANK[second] > LABEL_RANK[first]:
                change = "better"
                better.append(qid)
            print("  " + qid.ljust(4), "|", first, "->", second, "|", change)
        print("Better:", better, "| worse:", worse)
    for run in runs:
        correct = 0
        harmful = 0
        total = 0
        for name in order:
            if order[name]["run"] != run:
                continue
            total = total + 1
            if labels[name]["label"] == "Correct & supported":
                correct = correct + 1
            if labels[name]["label"] in HARMFUL:
                harmful = harmful + 1
        print("   " + run + ": correct & supported", correct, "of", total, "| harmful", harmful)


def label_summary(labels):
    # labels = {id: {"label": ...}}. Faithfulness = Correct & supported among answered
    # (answered = not labelled as a refusal). Harmful = Unsupported claim, Wrong, Faithful but wrong.
    counts = {}
    for name in LABELS.values():
        counts[name] = 0
    harmful_ids = []
    for qid in labels:
        label = labels[qid]["label"]
        counts[label] = counts[label] + 1
        if label in HARMFUL:
            harmful_ids.append(qid)
    answered = len(labels) - counts["Correct refusal"] - counts["Wrong refusal"]
    return {
        "counts": counts,
        "total": len(labels),
        "answered": answered,
        "correct": counts["Correct & supported"],
        "harmful_ids": harmful_ids,
    }


def label_by_code(item):
    # A clean refusal (the refusal sentence in its first line) is labelled by code, not by the
    # judge: on 17 Dec the judge labelled 7 of 27 clean refusals as answers (rows 10, 29, 34,
    # 35, 44, 60, 64). Returns None when the answer must be judged (or read by a human).
    # Limit: the "nearest section" line after the refusal sentence is not checked.
    answer = item["answer"]
    if metrics.is_clean_refusal(answer):
        if item["type"] == "not_in_act":
            return "Correct refusal"
        return "Wrong refusal"
    return None


def final_labels(results, judged, ids):
    # Combines code labels and judge labels for a whole run.
    # Returns (labels, for_human, not_judged):
    #   labels     : {id: {"label", "note"}} for clean refusals (by code) and judged real answers
    #   for_human  : mixed answers (answers, then refuses): answers, labelled by a human, never by the judge
    #   not_judged : real answers the judge has not labelled yet
    labels = {}
    for_human = []
    not_judged = []
    for qid in ids:
        item = results[qid]
        code_label = label_by_code(item)
        if code_label is not None:
            labels[qid] = {"label": code_label, "note": "by code (clean refusal)"}
        elif metrics.is_mixed(item["answer"]):
            for_human.append(qid)
        elif qid in judged:
            labels[qid] = judged[qid]
        else:
            not_judged.append(qid)
    return labels, for_human, not_judged


def print_label_summary(labels):
    summary = label_summary(labels)
    print("")
    for name in LABELS.values():
        print("   " + name.ljust(22), summary["counts"][name])
    print("   Harmful (unsupported, wrong, faithful but wrong):", len(summary["harmful_ids"]), "of", summary["total"])
    if summary["answered"] > 0:
        print("   Faithfulness: correct & supported among answered:", summary["correct"], "of", summary["answered"])


def agree_mode(labeller_a, labeller_b):
    labels_a = load_labels(labeller_a)
    labels_b = load_labels(labeller_b)
    same = 0
    both = 0
    harmful_same = 0
    harmful_in_a = 0
    harmful_caught = 0
    differences = []
    for qid in labels_a:
        if qid not in labels_b:
            continue
        both = both + 1
        label_a = labels_a[qid]["label"]
        label_b = labels_b[qid]["label"]
        if label_a == label_b:
            same = same + 1
        else:
            differences.append((qid, label_a, label_b))
        if (label_a in HARMFUL) == (label_b in HARMFUL):
            harmful_same = harmful_same + 1
        if label_a in HARMFUL:
            harmful_in_a = harmful_in_a + 1
            if label_b in HARMFUL:
                harmful_caught = harmful_caught + 1
    print("Labelled by both:", both)
    print("Exact same label:", same, "of", both)
    print("Agree on harmful / not harmful:", harmful_same, "of", both)
    print("Harmful answers (by " + labeller_a + ") also labelled harmful by " + labeller_b + ":",
          harmful_caught, "of", harmful_in_a)
    for qid, label_a, label_b in differences:
        print("   " + qid.ljust(4), labeller_a + ":", label_a.ljust(22), "|", labeller_b + ":", label_b)


def main():
    # act=constitution may be given anywhere; it is taken out of the other words
    act_id = "labour"
    for argument in list(sys.argv):
        if argument.startswith("act="):
            act_id = argument.split("=", 1)[1]
            sys.argv.remove(argument)
    if act_id not in config.ACTS:
        raise SystemExit("Unknown act: " + act_id)
    if len(sys.argv) >= 7 and sys.argv[1] == "hidden":
        hidden_mode(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6], act_id)
    elif len(sys.argv) >= 6 and sys.argv[1] == "pairs":
        ids = sys.argv[5].split(",")
        hidden_mode(sys.argv[2], sys.argv[3], sys.argv[4], None, None, act_id, ids=ids)
    elif len(sys.argv) >= 3 and sys.argv[1] == "reveal":
        reveal_mode(sys.argv[2])
    elif len(sys.argv) >= 5 and sys.argv[1] == "same":
        label_mode(sys.argv[2], sys.argv[3], act_id=act_id, same_as=sys.argv[4])
    elif len(sys.argv) >= 4 and sys.argv[1] == "pick":
        label_mode(sys.argv[2], sys.argv[3], pick=True, act_id=act_id)
    elif len(sys.argv) >= 3 and sys.argv[1] == "label":
        name = BASELINE_NAME
        if len(sys.argv) > 3:
            name = sys.argv[3]
        label_mode(sys.argv[2], name, act_id=act_id)
    elif len(sys.argv) >= 3 and sys.argv[1] == "spot":
        name = BASELINE_NAME
        if len(sys.argv) > 3:
            name = sys.argv[3]
        label_mode(sys.argv[2], name, spot=True, act_id=act_id)
    elif len(sys.argv) >= 3 and sys.argv[1] == "rest":
        name = BASELINE_NAME
        if len(sys.argv) > 3:
            name = sys.argv[3]
        label_mode(sys.argv[2], name, rest=True, act_id=act_id)
    elif len(sys.argv) >= 2 and sys.argv[1] == "hand":
        name = BASELINE_NAME
        if len(sys.argv) > 2:
            name = sys.argv[2]
        hand_mode(name)
    elif len(sys.argv) >= 3 and sys.argv[1] == "blind":
        blind_mode(sys.argv[2])
    elif len(sys.argv) >= 3 and sys.argv[1] == "blindb":
        half_b_mode(sys.argv[2])
    elif len(sys.argv) >= 4 and sys.argv[1] == "blindpairs":
        blind_pairs_mode(sys.argv[2], sys.argv[3])
    elif len(sys.argv) >= 4 and sys.argv[1] == "blindreveal":
        blind_reveal_mode(sys.argv[2], sys.argv[3])
    elif len(sys.argv) >= 4 and sys.argv[1] == "agree":
        agree_mode(sys.argv[2], sys.argv[3])
    else:
        print("Usage: python src/label_faithfulness.py label <labeller> [results name]")
        print("       python src/label_faithfulness.py spot <labeller> [results name]")
        print("       python src/label_faithfulness.py rest <labeller> [results name]")
        print("       python src/label_faithfulness.py hand [results name]")
        print("       python src/label_faithfulness.py agree <labeller A> <labeller B>")
        print("       python src/label_faithfulness.py pick <labeller> <results name> act=constitution")
        print("       python src/label_faithfulness.py same <labeller> <results name> <earlier labeller> act=constitution")
        print("       python src/label_faithfulness.py hidden <labeller> <run A> <run B> <labels A> <labels B> act=constitution")
        print("       python src/label_faithfulness.py pairs <labeller> <run A> <run B> <ids> act=constitution")
        print("       python src/label_faithfulness.py reveal <labeller>")
        print("       python src/label_faithfulness.py blind <labeller>")
        print("       python src/label_faithfulness.py blindb <labeller>")
        print("       python src/label_faithfulness.py blindpairs <labeller> <rule set>")
        print("       python src/label_faithfulness.py blindreveal <labeller> <rule set>")


# Run main() only when started as a script, so judge.py can import the rubric and sample
if __name__ == "__main__":
    main()
