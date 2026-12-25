# Stage 4: agentic RAG in plain Python (design: docs/PLAN.md, Stage 4.1).
# So far: the grader (4.2, kept as a possible optional "deep" mode; the retry trigger is the
# refusal signal) and the rewrite (4.3). The loop (search -> answer -> rewrite -> search again) comes in 4.5.

import json

import prompting


def grade_prompt(question, pile_keys, section_by_key, act_filter):
    # The grader reads exactly the texts the answer prompt sends, in the same order
    hits = []
    for key in pile_keys:
        hits.append({"key": key})
    return prompting.build_prompt_whole(question, hits, section_by_key, act_filter)


def parse_grade(text):
    # Gemini's reply -> {"enough": bool, "missing": str, "legal_terms": [str], "readable": bool}.
    # Gemini sometimes wraps JSON in ```json ... ```, so take the text from the first "{" to the last "}".
    # Unreadable replies count as "enough" (the baseline does nothing either) and are marked
    # readable = False, so they can be counted.
    fallback = {"enough": True, "missing": "", "legal_terms": [], "readable": False}
    if text is None:
        return fallback
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end < start:
        return fallback
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return fallback
    if not isinstance(data, dict) or not isinstance(data.get("enough"), bool):
        return fallback
    missing = data.get("missing", "")
    if not isinstance(missing, str):
        missing = ""
    terms = []
    raw_terms = data.get("legal_terms", [])
    if isinstance(raw_terms, list):
        for term in raw_terms:
            if isinstance(term, str) and term.strip() != "":
                terms.append(term.strip())
    return {"enough": data["enough"], "missing": missing.strip(), "legal_terms": terms, "readable": True}


def parse_rewrite(text):
    # Gemini's reply -> {"query": str, "readable": bool}.
    # Unreadable replies give query "" and readable = False: the search then uses the question alone.
    fallback = {"query": "", "readable": False}
    if text is None:
        return fallback
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end < start:
        return fallback
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return fallback
    if not isinstance(data, dict) or not isinstance(data.get("query"), str):
        return fallback
    query = data["query"].strip()
    if query == "":
        return fallback
    return {"query": query, "readable": True}
