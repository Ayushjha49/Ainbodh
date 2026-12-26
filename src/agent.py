# Stage 4: agentic RAG in plain Python (design: docs/PLAN.md, Stage 4.1).
# So far: the grader (4.2, kept as a possible optional "deep" mode; the retry trigger is the
# refusal signal), the rewrite (4.3) and the loop (4.5: search -> answer -> rewrite -> search again).

import json

import config
import metrics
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


# ---------- The agent loop (Stage 4.5) ----------
# search -> answer -> if the answer is a refusal (or mixed): rewrite -> search with the question
# and all rewrites -> answer again; at most config.AGENT_MAX_RETRIES rewrites.
# The trigger is the refusal signal (log Step 34), so an answered question costs one call.

def is_refusal_like(answer):
    # The retry trigger: a clean refusal, or a mixed answer (part answer, part refusal)
    return metrics.is_clean_refusal(answer) or metrics.is_mixed(answer)


def answer_step(queries, output):
    # One search + answer, for the trace
    return {
        "step": "answer",
        "queries": list(queries),
        "pile": output["retrieved"],
        "prompt_words": output["prompt_words"],
        "answer": output["answer"],
        "refusal": is_refusal_like(output["answer"]),
        "retrieve_seconds": round(output["retrieve_seconds"], 3),
        "search_seconds": round(output["search_seconds"], 3),
        "rerank_seconds": round(output["rerank_seconds"], 3),
        "llm_seconds": round(output["llm_seconds"], 3),
        "wait_seconds": round(output["wait_seconds"], 3),
        "input_tokens": output["input_tokens"],
        "output_tokens": output["output_tokens"],
        "thinking_tokens": output["thinking_tokens"],
        "from_cache": output["from_cache"],
    }


def rewrite_step(earlier_rewrites, reply, rewrite):
    return {
        "step": "rewrite",
        "round": len(earlier_rewrites) + 1,
        "query": rewrite["query"],
        "readable": rewrite["readable"],
        "reply": reply["text"],
        "llm_seconds": round(reply["llm_seconds"], 3),
        "wait_seconds": round(reply.get("wait_seconds", 0.0), 3),
        "input_tokens": reply["input_tokens"],
        "output_tokens": reply["output_tokens"],
        "thinking_tokens": reply.get("thinking_tokens", 0),
        "from_cache": reply["from_cache"],
    }


def ask_for_rewrite(llm, question, earlier_rewrites, act_filter):
    # First rewrite: the same prompt as 4.3 and 4.4 (the question only).
    # Later rewrites: the question and the earlier rewrites, "use different legal words".
    if len(earlier_rewrites) == 0:
        prompt = prompting.build_rewrite_prompt(question)
        rules = prompting.rewrite_rules_for(act_filter)
    else:
        prompt = prompting.build_rewrite_again_prompt(question, earlier_rewrites)
        rules = prompting.rewrite_again_rules_for(act_filter)
    reply = llm.ask(prompt, rules)
    return reply, parse_rewrite(reply["text"])


def run_agent(pipe, question, top_k=config.TOP_K, max_retries=config.AGENT_MAX_RETRIES):
    # pipe: a pipeline.Pipeline with an LLM. Returns the final answer's output (as
    # Pipeline.answer_question) with totals over ALL calls, plus the trace.
    trace = []
    output = pipe.answer_question(question, "rrf", top_k)
    first_retrieved = output["retrieved"]
    trace.append(answer_step([question], output))
    rewrites = []
    stopped_because = "answered"
    while is_refusal_like(output["answer"]):
        if len(rewrites) >= max_retries:
            stopped_because = "max retries"
            break
        reply, rewrite = ask_for_rewrite(pipe.llm, question, rewrites, pipe.act_filter)
        trace.append(rewrite_step(rewrites, reply, rewrite))
        if rewrite["query"] == "" or rewrite["query"] == question or rewrite["query"] in rewrites:
            stopped_because = "no new query"
            break
        rewrites.append(rewrite["query"])
        output = pipe.answer_question(question, "rewrite", top_k, rewrite_query=list(rewrites))
        queries = [question]
        for one_rewrite in rewrites:
            queries.append(one_rewrite)
        trace.append(answer_step(queries, output))

    totals = {"retrieve_seconds": 0.0, "search_seconds": 0.0, "rerank_seconds": 0.0, "llm_seconds": 0.0,
              "wait_seconds": 0.0, "input_tokens": 0, "output_tokens": 0, "thinking_tokens": 0}
    llm_calls = 0
    all_cached = True
    for step in trace:
        llm_calls = llm_calls + 1
        if not step["from_cache"]:
            all_cached = False
        for name in ["llm_seconds", "wait_seconds"]:
            totals[name] = totals[name] + step[name]
        for name in ["input_tokens", "output_tokens", "thinking_tokens"]:
            totals[name] = totals[name] + (step[name] or 0)
        if step["step"] == "answer":
            for name in ["retrieve_seconds", "search_seconds", "rerank_seconds"]:
                totals[name] = totals[name] + step[name]

    result = dict(output)
    for name in totals:
        result[name] = totals[name]
    result["from_cache"] = all_cached
    result["first_retrieved"] = first_retrieved
    result["rewrites"] = rewrites
    result["trace"] = trace
    result["llm_calls"] = llm_calls
    result["retries"] = len(rewrites)
    result["stopped_because"] = stopped_because
    return result


# The 20 build questions of Stage 4.5 (plan): the 5 targets, the Constitution's partly missing
# multis (35, 45, 50, 59), and 6 no-answer + 5 other questions drawn with random.Random(20261226):
# per Act, no-answer ids first, then the other answerable ids (targets left out).
BUILD_IDS = {
    "labour": ["83", "94", "120", "44", "93", "98", "16", "45", "70"],
    "constitution": ["7", "13", "35", "45", "50", "59", "14", "101", "105", "18", "36"],
}
