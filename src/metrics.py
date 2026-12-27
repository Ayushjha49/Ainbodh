# Small scoring functions shared by both evaluation scripts.
# None of them load models or call the LLM, so they are easy to test.

import re


def average(numbers):
    if len(numbers) == 0:
        return 0.0
    return sum(numbers) / len(numbers)


def gold_groups(gold_text):
    # The gold as groups: ";" separates sections that are ALL needed, "|" separates
    # alternatives where ANY ONE counts (Labour row 27: "106|107").
    #   "29; 31"  -> [["29"], ["31"]]
    #   "106|107" -> [["106", "107"]]
    #   ""        -> []   (not_in_act)
    groups = []
    for part in gold_text.split(";"):
        group = []
        for gold in part.split("|"):
            gold = gold.strip()
            if gold != "":
                group.append(gold)
        if len(group) > 0:
            groups.append(group)
    return groups


def gold_sections(gold_text):
    # Every gold section in one flat list, alternatives included.
    # "29; 31" -> ["29", "31"]; "106|107" -> ["106", "107"]; "" -> []
    result = []
    for group in gold_groups(gold_text):
        for gold in group:
            result.append(gold)
    return result


def recall_at_k(gold_list, ranked_sections, k):
    # Share of the gold sections found in the first k ranked sections
    top = ranked_sections[:k]
    found = 0
    for gold in gold_list:
        if gold in top:
            found = found + 1
    return found / len(gold_list)


def reciprocal_rank(gold_list, ranked_sections):
    # 1 / rank of the FIRST gold section found. 0 if none is found.
    first_rank = 0
    for gold in gold_list:
        if gold in ranked_sections:
            rank = ranked_sections.index(gold) + 1
            if first_rank == 0 or rank < first_rank:
                first_rank = rank
    if first_rank == 0:
        return 0.0
    return 1.0 / first_rank


# ---------- Gold groups (the "All" gold: any key of a group counts) ----------

def group_found(group, ranked_sections, k):
    for key in group:
        if key in ranked_sections[:k]:
            return True
    return False


def group_recall_at_k(groups, ranked_sections, k):
    # Share of the gold groups that have at least one key in the first k ranked sections
    found = 0
    for group in groups:
        if group_found(group, ranked_sections, k):
            found = found + 1
    return found / len(groups)


def group_reciprocal_rank(groups, ranked_sections):
    # 1 / rank of the first key from any group. 0 if none is found.
    all_keys = []
    for group in groups:
        for key in group:
            all_keys.append(key)
    return reciprocal_rank(all_keys, ranked_sections)


def is_refusal(answer):
    return "do not answer this question" in answer.lower()


def is_mixed(answer):
    # Gives an answer first and only later says the Act does not answer it
    # (row 94 in the noise-floor rerun). A real refusal says so in its first line.
    if not is_refusal(answer):
        return False
    first_line = ""
    for line in answer.split("\n"):
        if line.strip() != "":
            first_line = line
            break
    return "do not answer this question" not in first_line.lower()


def has_partial_note(answer):
    # The fixed sentence of the "partial2" rules: the answer says part of the question is left out.
    # It is not a refusal ("do not answer the rest of this question" is not the refusal phrase).
    return "do not answer the rest of this question" in answer.lower()


def is_clean_refusal(answer):
    # The refusal sentence comes first. Only this counts as "refused" in the scores.
    # A mixed answer (content first, refusal later) counts as an answer.
    return is_refusal(answer) and not is_mixed(answer)


def needs_review(item):
    # Flag for a human: the answer gives content (not a clean refusal) but does not cite
    # every gold section, or it answers a question the Act does not answer.
    # Catches answers that the "cited" score cannot judge, like row 94 (cites 2(m), gold 66).
    if is_clean_refusal(item["answer"]):
        return False
    if item["type"] == "not_in_act":
        return True
    cited = cited_units(item["answer"], item.get("act_filter", "labour"))
    for group in gold_groups(item["gold"]):
        group_cited = False
        for gold in group:
            if gold in cited:
                group_cited = True
        if not group_cited:
            return True
    return False


# Pieces of a citation, used by cited_sections
SECTION_WORD = re.compile(r"Sections?\s+")
SECTION_NUMBER = re.compile(r"(\d+)(\s*\([0-9a-zA-Z]+\))*")   # 163, 163(2)(d), 128 (1)
LIST_JOINER = re.compile(r"\s*(,\s*and|,|and|&)\s+(Section\s+)?")


def cited_sections(answer):
    # Finds every section number after "Section" / "Sections", including lists:
    #   "[Section 163(2)(d)]"              -> 163
    #   "Sections 40, 41, and 45"          -> 40, 41, 45
    #   "[Section 52(6), Section 53(6)]"   -> 52, 53
    #   "[Section 141 (2) and (3)]"        -> 141 only: (2) and (3) are sub-sections
    return numbers_after(answer, SECTION_WORD, LIST_JOINER)


# The same for the Constitution: "Article 17(2)", "Articles 16 and 17", "Schedule 5", "Preamble"
ARTICLE_WORD = re.compile(r"Articles?\s+")
ARTICLE_LIST_JOINER = re.compile(r"\s*(,\s*and|,|and|&)\s+(Article\s+)?")
SCHEDULE_WORD = re.compile(r"Schedules?[\s-]+")
SCHEDULE_LIST_JOINER = re.compile(r"\s*(,\s*and|,|and|&)\s+(Schedule[\s-]+)?")
PREAMBLE_WORD = re.compile(r"\bPreamble\b")


def cited_constitution(answer):
    # "[Article 17(2)]" -> "17";  "[Schedule 5]" -> "Schedule 5";  "[Preamble]" -> "Preamble"
    found = numbers_after(answer, ARTICLE_WORD, ARTICLE_LIST_JOINER)
    for number in numbers_after(answer, SCHEDULE_WORD, SCHEDULE_LIST_JOINER):
        found.add("Schedule " + number)
    if PREAMBLE_WORD.search(answer):
        found.add("Preamble")
    return found


def cited_units(answer, act_filter="labour"):
    # The cited ids for one Act filter, in the same form as the search keys:
    #   labour       -> {"42"}                (cited_sections, unchanged)
    #   constitution -> {"17", "Schedule 5"}
    #   all          -> {"labour:42", "constitution:17"}
    # Under "All" the unit word tells the Act apart: Section is always the Labour Act,
    # Article / Schedule / Preamble is always the Constitution.
    if act_filter == "labour":
        return cited_sections(answer)
    if act_filter == "constitution":
        return cited_constitution(answer)
    found = set()
    for number in cited_sections(answer):
        found.add("labour:" + number)
    for unit in cited_constitution(answer):
        found.add("constitution:" + unit)
    return found


def numbers_after(answer, word_pattern, joiner_pattern):
    found = set()
    for word in word_pattern.finditer(answer):
        position = word.end()
        while True:
            number = SECTION_NUMBER.match(answer, position)
            if number is None:
                break
            found.add(number.group(1))
            position = number.end()
            # Continue only if a joiner (", " / " and ") is followed by another number
            joiner = joiner_pattern.match(answer, position)
            if joiner is None:
                break
            position = joiner.end()
    return found


def percentile(values, percent):
    # Nearest-rank percentile: sort, then take the value at position ceil(percent/100 * n).
    # p50 of [1, 2, 3, 4] = 2nd value = 2.   p95 of 100 values = the 95th smallest.
    if len(values) == 0:
        return None
    ordered = sorted(values)
    position = (percent * len(ordered) + 99) // 100   # ceil without floats
    if position < 1:
        position = 1
    return ordered[position - 1]


def cost_per_thousand_queries(input_tokens, output_tokens, thinking_tokens, price):
    # Average tokens per query -> dollars for 1,000 queries.
    # price = {"input": $ per 1M tokens, "output": $ per 1M tokens}. Thinking is billed as output.
    average_in = average(input_tokens)
    average_out = average(output_tokens) + average(thinking_tokens)
    cost_one_query = average_in * price["input"] / 1_000_000 + average_out * price["output"] / 1_000_000
    return cost_one_query * 1000


# ---------- Scoring saved answers (used by eval_answers.py and compare.py) ----------

def score_answer(item):
    # item = one saved result. For not_in_act questions, pile, cited and reciprocal_rank are None.
    # item["retrieved"] is in rank order, so its reciprocal rank gives the run's MRR.
    # "refused" means a clean refusal; a mixed answer counts as answered.
    # item["act_filter"] (missing in runs saved before the Constitution was added = "labour")
    # decides how citations are read; item["gold"] and item["retrieved"] use the same keys.
    refused = is_clean_refusal(item["answer"])
    if item["type"] == "not_in_act":
        return {"type": item["type"], "refused": refused, "pile": None, "cited": None, "reciprocal_rank": None}

    # Groups: a group with alternatives ("106|107") counts once, when ANY of them is there.
    # Without alternatives every group has one section, and this is plain recall and MRR.
    groups = gold_groups(item["gold"])
    pile = group_recall_at_k(groups, item["retrieved"], len(item["retrieved"]))
    # Cited only counts for answers: a refusal's "nearest sections" pointer earns nothing
    cited = set()
    if not refused:
        cited = cited_units(item["answer"], item.get("act_filter", "labour"))
    cited_groups = 0
    for group in groups:
        for gold in group:
            if gold in cited:
                cited_groups = cited_groups + 1
                break
    return {"type": item["type"], "refused": refused, "pile": pile, "cited": cited_groups / len(groups),
            "reciprocal_rank": group_reciprocal_rank(groups, item["retrieved"])}


def score_answer_groups(item, groups):
    # Like score_answer, but with the "All" gold groups instead of item["gold"].
    # groups = [] means no Act answers the question, so it must be refused.
    refused = is_clean_refusal(item["answer"])
    if len(groups) == 0:
        return {"type": "not_in_act", "refused": refused, "pile": None, "cited": None, "reciprocal_rank": None}
    question_type = "single"
    if len(groups) > 1:
        question_type = "multi"
    cited = set()
    if not refused:
        cited = cited_units(item["answer"], item.get("act_filter", "labour"))
    cited_groups = 0
    for group in groups:
        for key in group:
            if key in cited:
                cited_groups = cited_groups + 1
                break
    return {"type": question_type, "refused": refused,
            "pile": group_recall_at_k(groups, item["retrieved"], len(item["retrieved"])),
            "cited": cited_groups / len(groups),
            "reciprocal_rank": group_reciprocal_rank(groups, item["retrieved"])}


def summarize_scores(scores):
    # scores = list of (question id, score_answer result), in question order
    pile_scores = []
    cited_scores = []
    reciprocal_ranks = []
    wrong_refusals = []
    no_answer_total = 0
    no_answer_refused = 0
    no_answer_answered = []
    for qid, score in scores:
        if score["type"] == "not_in_act":
            no_answer_total = no_answer_total + 1
            if score["refused"]:
                no_answer_refused = no_answer_refused + 1
            else:
                no_answer_answered.append(qid)
            continue
        pile_scores.append(score["pile"])
        cited_scores.append(score["cited"])
        reciprocal_ranks.append(score["reciprocal_rank"])
        if score["refused"]:
            wrong_refusals.append(qid)
    return {
        "answerable": len(pile_scores),
        "in_pile": average(pile_scores),
        "cited": average(cited_scores),
        "mrr": average(reciprocal_ranks),
        "wrong_refusals": wrong_refusals,
        "no_answer_total": no_answer_total,
        "no_answer_refused": no_answer_refused,
        "no_answer_answered": no_answer_answered,
    }


def gemini_seconds_without_waits(item, shortest_wait=60):
    # Gemini time minus the waits between retries (503 / 429): the time a user would see
    # if the server had not been busy. Returns None when it cannot be known:
    # runs saved before wait_seconds was recorded, where the call took at least as long
    # as the shortest wait (60 s), so a retry may be hidden inside it.
    wait = item.get("wait_seconds")
    if wait is not None:
        return item["llm_seconds"] - wait
    if item["llm_seconds"] >= shortest_wait:
        return None
    return item["llm_seconds"]


def latency_and_tokens(items):
    # items = saved results that really called Gemini (not from the cache)
    # Latency leaves out retry waits; questions where they cannot be removed are skipped
    # in the Gemini and total times and counted in "skipped_for_waits".
    search_times = []
    rerank_times = []
    llm_times = []
    total_times = []
    input_tokens = []
    output_tokens = []
    thinking_tokens = []
    skipped_for_waits = 0
    for item in items:
        search_times.append(item["search_seconds"])
        rerank_times.append(item["rerank_seconds"])
        gemini_seconds = gemini_seconds_without_waits(item)
        if gemini_seconds is None:
            skipped_for_waits = skipped_for_waits + 1
        else:
            llm_times.append(gemini_seconds)
            total_times.append(item["retrieve_seconds"] + gemini_seconds)
        if item["input_tokens"] is not None:
            input_tokens.append(item["input_tokens"])
        if item["output_tokens"] is not None:
            output_tokens.append(item["output_tokens"])
        thinking = item.get("thinking_tokens")
        if thinking is None:
            thinking = 0
        thinking_tokens.append(thinking)

    seconds = {}
    for name, values in [("fast search", search_times), ("reranker", rerank_times),
                         ("Gemini", llm_times), ("total", total_times)]:
        seconds[name] = {"p50": percentile(values, 50), "p95": percentile(values, 95)}
    return {
        "count": len(items),
        "skipped_for_waits": skipped_for_waits,
        "seconds": seconds,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "thinking_tokens": thinking_tokens,
    }


# ---------- Stage 4.2: a retry trigger scored as a classifier ----------

def flag_scores(truth, flagged):
    # truth, flagged: {question id: bool}. True in truth = the pile really lacks a gold section
    # ("not enough"); True in flagged = the signal says "not enough" (so the agent would retry).
    #   precision = of the flagged questions, how many really lacked the gold
    #   recall    = of the questions that lacked the gold, how many were flagged
    true_positive = 0
    false_positive = 0
    false_negative = 0
    for qid in truth:
        if flagged[qid] and truth[qid]:
            true_positive = true_positive + 1
        elif flagged[qid] and not truth[qid]:
            false_positive = false_positive + 1
        elif truth[qid] and not flagged[qid]:
            false_negative = false_negative + 1
    precision = None
    if true_positive + false_positive > 0:
        precision = true_positive / (true_positive + false_positive)
    recall = None
    if true_positive + false_negative > 0:
        recall = true_positive / (true_positive + false_negative)
    return {"true_positive": true_positive, "false_positive": false_positive, "false_negative": false_negative,
            "precision": precision, "recall": recall}
