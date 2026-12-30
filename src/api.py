# The web API (FastAPI) around the same pipeline the evaluation uses (RRF, whole sections, top 10).
#
# Usage (from the project folder):
#   uvicorn api:app --app-dir src            then open http://127.0.0.1:8000/docs
#
# Endpoints:
#   GET  /health                   is the server up and are the models loaded
#   GET  /acts                     the Acts, the Act filters and example questions
#   GET  /section/{act}/{number}   the full text of one section / Article / Schedule / the Preamble
#   POST /ask                      {"question", "act_filter"} -> answer, citations, sections given, timing
#
# Privacy and safety:
#   - The user's question is never printed, logged or saved. Errors print only their kind.
#   - The Gemini key is read on the server (llm.py) and never sent to the browser.
#   - Questions over 500 characters are refused before any search; a daily limit protects the quota.
#
# create_app() takes the function that loads the pipelines, so the tests can pass fakes
# and never load the models or call Gemini.

import datetime
import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import config
import corpus
import demo
import llm
import metrics

# Example questions shown in the app (from the development sets, never from the blind set)
EXAMPLES = {
    "labour": [
        "Can my employer move me from a full-time job to part-time work without asking me?",
        "I worked as a casual labourer for one day. When must I be paid?",
        "Does my company have to provide a daycare or creche for workers' children?",
    ],
    "constitution": [
        "Do I have to pay school fees for my child at a government school up to grade 10?",
        "A tea shop owner refused to serve me because of my caste. Is that against the law?",
        "What is the speed limit on highways?",
    ],
    "all": [
        "Can my employer pay a woman less than a man for the same job?",
        "How much extra pay do I get for overtime?",
        "Can a 15-year-old be made to work in a factory?",
    ],
}

FILTER_LABELS = {"labour": "Labour Act", "constitution": "Constitution", "all": "Both laws"}


class AskRequest(BaseModel):
    question: str
    act_filter: str = "labour"


def load_real_pipelines():
    # Loads the two models once, then one pipeline per Act filter that shares them
    import pipeline
    print("Loading the search models and the Acts...")
    pipelines = pipeline.load_pipelines("rrf", config.LLM_MODEL_NAME, use_cache=False)
    # A visitor should not wait minutes for a busy server: fail at once instead.
    # (All pipelines share one Gemini client, so this covers every filter.)
    pipelines["labour"].llm.waits = []
    print("Ready.")
    return pipelines


def section_json(section, include_text):
    act_id = section["act_id"]
    result = {
        "act": act_id,
        "act_name": config.ACTS[act_id]["name"],
        "number": section["section_no"],
        "label": config.ACTS[act_id]["name"] + ", " + corpus.unit_name(act_id, section["section_no"]),
        "title": section["section_title"],
        "heading": corpus.unit_heading(act_id, section["section_no"], section["section_title"]),
        "chapter": section.get("chapter", ""),
    }
    if include_text:
        result["text"] = section["text"]
    return result


def citation_label(key, act_filter):
    # "labour:999" or (Labour filter) "999" -> "Labour Act, Section 999"
    if ":" in key:
        act_id, number = key.split(":", 1)
    else:
        act_id = config.ACT_FILTERS[act_filter][0]
        number = key
    return config.ACTS[act_id]["name"] + ", " + corpus.unit_name(act_id, number)


def build_answer_json(output, system, act_filter):
    # Turns the pipeline output into what the page needs. Only citations of sections that
    # exist are returned; a clean refusal cites nothing (its "nearest sections" are pointers).
    # A cited number that does not exist in the Act is kept out of "citations" but listed
    # in "invalid_citations", so it is never silently lost.
    # The refusal's pointers get the same check (v2): "refusal_pointers" lists the sections the
    # "nearest" line names that exist, each with "was_given"; made-up ones go to "invalid_citations".
    answer = output["answer"]
    refused = metrics.is_clean_refusal(answer)
    cited_keys = set()
    pointer_keys = set()
    if refused:
        pointer_keys = metrics.cited_units(answer, act_filter)
    else:
        cited_keys = metrics.cited_units(answer, act_filter)

    given = []
    given_keys = []
    for hit in output["hits"]:
        key = hit["key"]
        if key in given_keys:
            continue
        given_keys.append(key)
        item = section_json(system.section_by_number[key], include_text=False)
        item["cited"] = key in cited_keys
        given.append(item)

    citations = []
    invalid_citations = []
    for key in sorted(cited_keys):
        if key not in system.section_by_number:
            invalid_citations.append(citation_label(key, act_filter))
            continue
        item = section_json(system.section_by_number[key], include_text=True)
        item["was_given"] = key in given_keys
        citations.append(item)

    # Refusal pointers: the ones that were sent first, in search order; then the others
    refusal_pointers = []
    pointer_order = []
    for key in given_keys:
        if key in pointer_keys:
            pointer_order.append(key)
    for key in sorted(pointer_keys):
        if key not in pointer_order:
            pointer_order.append(key)
    for key in pointer_order:
        if key not in system.section_by_number:
            invalid_citations.append(citation_label(key, act_filter))
            continue
        item = section_json(system.section_by_number[key], include_text=False)
        item["was_given"] = key in given_keys
        refusal_pointers.append(item)

    wait = output.get("wait_seconds") or 0.0
    gemini_seconds = output["llm_seconds"] - wait
    return {
        "answer": answer,
        "refused": refused,
        "act_filter": act_filter,
        "citations": citations,
        "invalid_citations": invalid_citations,
        "sections_given": given,
        "refusal_pointers": refusal_pointers,
        "timing": {
            "search_seconds": round(output["retrieve_seconds"], 2),
            "gemini_seconds": round(gemini_seconds, 2),
            "total_seconds": round(output["retrieve_seconds"] + gemini_seconds, 2),
        },
        "note": "This is information, not legal advice.",
    }


def create_app(load_system=load_real_pipelines, daily_limit=None, serve_frontend=True):
    state = {"pipelines": None}
    if daily_limit is None:
        daily_limit = demo.DailyLimit(config.DEMO_DAILY_LIMIT)
    # One question at a time: the models and the daily count are shared by every request
    lock = threading.Lock()

    @asynccontextmanager
    async def lifespan(app):
        state["pipelines"] = load_system()
        yield

    app = FastAPI(title="Nepal Law Q&A", lifespan=lifespan)

    @app.get("/health")
    def health():
        return {"status": "ok", "models_loaded": state["pipelines"] is not None}

    @app.get("/acts")
    def acts():
        act_list = []
        for act_id in config.ACTS:
            act = config.ACTS[act_id]
            act_list.append({"id": act_id, "name": act["name"], "full_name": act["full_name"],
                             "year_bs": act["year_bs"], "unit": act["unit"], "heading": act["heading"]})
        filters = []
        for filter_id in config.ACT_FILTERS:
            filters.append({"id": filter_id, "label": FILTER_LABELS[filter_id],
                            "acts": config.ACT_FILTERS[filter_id], "examples": EXAMPLES[filter_id]})
        return {"acts": act_list, "filters": filters, "max_question_chars": config.DEMO_MAX_QUESTION_CHARS}

    @app.get("/section/{act}/{number}")
    def section(act: str, number: str):
        if act not in config.ACTS:
            raise HTTPException(status_code=404, detail="Unknown Act: " + act)
        # The single-Act pipeline keys its sections by the plain number ("42", "Schedule 5")
        sections = state["pipelines"][act].section_by_number
        if number.lower() == "preamble":
            number = "Preamble"
        if number not in sections:
            raise HTTPException(status_code=404, detail="No such " + config.ACTS[act]["unit"] + " in the " + config.ACTS[act]["name"])
        return section_json(sections[number], include_text=True)

    @app.post("/ask")
    def ask(request: AskRequest):
        if request.act_filter not in config.ACT_FILTERS:
            raise HTTPException(status_code=400, detail="Unknown Act filter.")
        problem = demo.check_question(request.question)
        if problem is not None:
            raise HTTPException(status_code=400, detail=problem)

        with lock:
            today = datetime.date.today().isoformat()
            if not daily_limit.try_use(today):
                raise HTTPException(status_code=429,
                                    detail="The app has reached its limit of questions for today. Please try again tomorrow.")
            system = state["pipelines"][request.act_filter]
            try:
                output = system.answer_question(request.question.strip(), "rrf", config.TOP_K)
            except Exception as error:
                # Only the kind of error is printed, never the question
                print("Answering failed:", type(error).__name__)
                if llm.is_rate_limited(error):
                    raise HTTPException(status_code=429, detail="Too many questions right now. Please try again in a minute.")
                if llm.is_timeout(error):
                    raise HTTPException(status_code=504,
                                        detail="The model took too long to answer. Please try again; it usually takes a few seconds.")
                raise HTTPException(status_code=503, detail="Something went wrong while asking the model. Please try again later.")
        return build_answer_json(output, system, request.act_filter)

    # The built web page (npm run build in frontend/), served by the same server.
    # Mounted last, so the API paths above are matched first.
    dist_folder = config.project_path("frontend/dist")
    if serve_frontend and os.path.isdir(dist_folder):
        app.mount("/", StaticFiles(directory=dist_folder, html=True), name="frontend")

    return app


# For uvicorn. Building it is cheap: the models load only when the server starts.
app = create_app()
