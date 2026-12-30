# Tests for every API endpoint, with fake pipelines: no models, no Gemini, no API key.

from fastapi.testclient import TestClient

import api
import config
import demo


def make_section(act_id, number, title, text):
    return {"act_id": act_id, "section_no": number, "section_title": title, "text": text, "chapter": "Chapter-1"}


LABOUR = {
    "7": make_section("labour", "7", "Prohibition on discrimination in remuneration for equal work", "7. ... equal value ..."),
    "31": make_section("labour", "31", "Additional remuneration to be paid", "31. ... 1.5 times ..."),
}
CONSTITUTION = {
    "18": make_section("constitution", "18", "Right to Equality", "18. Right to Equality: ..."),
    "Schedule 5": make_section("constitution", "Schedule 5", "List of Federal Powers", "Schedule-5 ..."),
    "Preamble": make_section("constitution", "Preamble", "Preamble", "Preamble: We, the Sovereign People ..."),
}


def sections_for(act_filter):
    if act_filter == "labour":
        return dict(LABOUR)
    if act_filter == "constitution":
        return dict(CONSTITUTION)
    both = {}
    for number in LABOUR:
        both["labour:" + number] = LABOUR[number]
    for number in CONSTITUTION:
        both["constitution:" + number] = CONSTITUTION[number]
    return both


class FakePipeline:
    def __init__(self, act_filter, answer_text="", error=None, hit_keys=None, wait_seconds=0.0):
        self.act_filter = act_filter
        self.section_by_number = sections_for(act_filter)
        self.answer_text = answer_text
        self.error = error
        self.hit_keys = hit_keys or list(self.section_by_number)
        self.wait_seconds = wait_seconds
        self.calls = 0

    def answer_question(self, question, mode, top_k):
        self.calls = self.calls + 1
        if self.error is not None:
            raise self.error
        hits = []
        for key in self.hit_keys:
            hits.append({"key": key, "section_no": self.section_by_number[key]["section_no"]})
        return {"answer": self.answer_text, "hits": hits, "retrieve_seconds": 3.0,
                "llm_seconds": 2.0 + self.wait_seconds, "wait_seconds": self.wait_seconds}


def make_client(pipelines=None, limit=100):
    if pipelines is None:
        pipelines = {}
        for act_filter in config.ACT_FILTERS:
            pipelines[act_filter] = FakePipeline(act_filter, "An answer [Section 31].")
    app = api.create_app(load_system=lambda: pipelines, daily_limit=demo.DailyLimit(limit), serve_frontend=False)
    return TestClient(app), pipelines


# ---------- GET /health ----------

def test_health_after_startup():
    client, _ = make_client()
    with client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "models_loaded": True}


# ---------- GET /acts ----------

def test_acts_lists_both_acts_and_three_filters_with_examples():
    client, _ = make_client()
    with client:
        data = client.get("/acts").json()
    assert [a["id"] for a in data["acts"]] == ["labour", "constitution"]
    assert [f["id"] for f in data["filters"]] == ["labour", "constitution", "all"]
    for one_filter in data["filters"]:
        assert len(one_filter["examples"]) >= 2
    assert data["max_question_chars"] == config.DEMO_MAX_QUESTION_CHARS


# ---------- GET /section/{act}/{number} ----------

def test_section_returns_the_full_text():
    client, _ = make_client()
    with client:
        data = client.get("/section/labour/31").json()
    assert data["label"] == "Labour Act, Section 31"
    assert data["text"].startswith("31.")


def test_constitution_schedule_and_preamble():
    client, _ = make_client()
    with client:
        schedule = client.get("/section/constitution/Schedule 5").json()
        preamble = client.get("/section/constitution/preamble").json()
    assert schedule["label"] == "Constitution, Schedule 5"
    assert preamble["heading"] == "Preamble"


def test_unknown_act_or_number_is_404():
    client, _ = make_client()
    with client:
        assert client.get("/section/tax/5").status_code == 404
        assert client.get("/section/labour/999").status_code == 404


# ---------- POST /ask ----------

def test_answer_with_citation_and_section_text():
    client, _ = make_client()
    with client:
        data = client.post("/ask", json={"question": "Overtime pay?", "act_filter": "labour"}).json()
    assert data["refused"] is False
    assert [c["label"] for c in data["citations"]] == ["Labour Act, Section 31"]
    assert data["citations"][0]["text"].startswith("31.")
    assert data["citations"][0]["was_given"] is True
    cited_flags = {s["number"]: s["cited"] for s in data["sections_given"]}
    assert cited_flags == {"7": False, "31": True}
    assert data["note"] == "This is information, not legal advice."


def test_all_filter_citations_name_the_act():
    pipelines = {f: FakePipeline(f) for f in config.ACT_FILTERS}
    pipelines["all"].answer_text = "No [Labour Act, Section 7] [Constitution, Article 18]."
    client, _ = make_client(pipelines)
    with client:
        data = client.post("/ask", json={"question": "Equal pay?", "act_filter": "all"}).json()
    assert [c["label"] for c in data["citations"]] == ["Constitution, Article 18", "Labour Act, Section 7"]


def test_refusal_has_no_citations():
    pipelines = {f: FakePipeline(f) for f in config.ACT_FILTERS}
    pipelines["labour"].answer_text = ("The provided sections of the Labour Act do not answer this question.\n\n"
                                       "The nearest section is [Section 31].")
    client, _ = make_client(pipelines)
    with client:
        data = client.post("/ask", json={"question": "Daycare?", "act_filter": "labour"}).json()
    assert data["refused"] is True
    assert data["citations"] == []


def test_made_up_section_is_not_returned():
    pipelines = {f: FakePipeline(f) for f in config.ACT_FILTERS}
    pipelines["labour"].answer_text = "Yes [Section 31] and [Section 999]."
    client, _ = make_client(pipelines)
    with client:
        data = client.post("/ask", json={"question": "x?", "act_filter": "labour"}).json()
    assert [c["number"] for c in data["citations"]] == ["31"]
    assert data["invalid_citations"] == ["Labour Act, Section 999"]


def test_invalid_citations_name_the_act_under_all():
    pipelines = {f: FakePipeline(f) for f in config.ACT_FILTERS}
    pipelines["all"].answer_text = "Yes [Constitution, Article 400] [Constitution, Schedule 12] [Labour Act, Section 7]."
    client, _ = make_client(pipelines)
    with client:
        data = client.post("/ask", json={"question": "x?", "act_filter": "all"}).json()
    assert data["invalid_citations"] == ["Constitution, Article 400", "Constitution, Schedule 12"]
    assert [c["label"] for c in data["citations"]] == ["Labour Act, Section 7"]


def test_valid_answer_has_no_invalid_citations():
    client, _ = make_client()
    with client:
        data = client.post("/ask", json={"question": "x?"}).json()
    assert data["invalid_citations"] == []


def test_timing_leaves_out_retry_waits():
    pipelines = {f: FakePipeline(f, "A [Section 31].", wait_seconds=60.0) for f in config.ACT_FILTERS}
    client, _ = make_client(pipelines)
    with client:
        timing = client.post("/ask", json={"question": "x?"}).json()["timing"]
    assert timing == {"search_seconds": 3.0, "gemini_seconds": 2.0, "total_seconds": 5.0}


def test_default_filter_is_labour():
    client, pipelines = make_client()
    with client:
        client.post("/ask", json={"question": "x?"})
    assert pipelines["labour"].calls == 1


def test_bad_questions_never_reach_the_pipeline():
    client, pipelines = make_client()
    with client:
        empty = client.post("/ask", json={"question": "   ", "act_filter": "labour"})
        too_long = client.post("/ask", json={"question": "x" * 501, "act_filter": "labour"})
        bad_filter = client.post("/ask", json={"question": "x?", "act_filter": "tax"})
    assert empty.status_code == 400 and too_long.status_code == 400 and bad_filter.status_code == 400
    assert pipelines["labour"].calls == 0


def test_daily_limit_gives_429():
    client, _ = make_client(limit=1)
    with client:
        first = client.post("/ask", json={"question": "x?"})
        second = client.post("/ask", json={"question": "x?"})
    assert first.status_code == 200
    assert second.status_code == 429


def test_gemini_errors_are_friendly_and_never_print_the_question(capsys):
    pipelines = {f: FakePipeline(f, error=RuntimeError("503 UNAVAILABLE")) for f in config.ACT_FILTERS}
    pipelines["constitution"].error = RuntimeError("429 RESOURCE_EXHAUSTED")
    client, _ = make_client(pipelines)
    with client:
        busy = client.post("/ask", json={"question": "my secret question", "act_filter": "labour"})
        limited = client.post("/ask", json={"question": "my secret question", "act_filter": "constitution"})
    assert busy.status_code == 503
    assert limited.status_code == 429
    printed = capsys.readouterr()
    assert "my secret question" not in printed.out + printed.err



def test_gemini_timeout_gives_a_friendly_504(capsys):
    import httpx
    pipelines = {f: FakePipeline(f, error=httpx.ReadTimeout("The read operation timed out")) for f in config.ACT_FILTERS}
    client, _ = make_client(pipelines)
    with client:
        response = client.post("/ask", json={"question": "my secret question", "act_filter": "labour"})
    assert response.status_code == 504
    assert "took too long" in response.json()["detail"]
    printed = capsys.readouterr()
    assert "my secret question" not in printed.out + printed.err


def test_server_deadline_gives_the_same_friendly_504():
    pipelines = {f: FakePipeline(f, error=RuntimeError("504 DEADLINE_EXCEEDED")) for f in config.ACT_FILTERS}
    client, _ = make_client(pipelines)
    with client:
        response = client.post("/ask", json={"question": "a question", "act_filter": "labour"})
    assert response.status_code == 504
    assert "took too long" in response.json()["detail"]


# ---------- Refusal pointers (v2) ----------

def refusal_client(answer_text, act_filter="labour", hit_keys=None):
    pipelines = {f: FakePipeline(f) for f in config.ACT_FILTERS}
    pipelines[act_filter].answer_text = answer_text
    if hit_keys is not None:
        pipelines[act_filter].hit_keys = hit_keys
    return make_client(pipelines)


def test_refusal_pointers_name_the_sent_sections_in_search_order():
    client, _ = refusal_client("The provided sections of the Labour Act do not answer this question.\n\n"
                               "The nearest sections are [Section 31] and [Section 7].", hit_keys=["7", "31"])
    with client:
        data = client.post("/ask", json={"question": "x?", "act_filter": "labour"}).json()
    assert data["refused"] is True and data["citations"] == []
    assert [(p["number"], p["was_given"]) for p in data["refusal_pointers"]] == [("7", True), ("31", True)]
    assert data["invalid_citations"] == []


def test_refusal_pointer_that_was_not_sent_or_does_not_exist_is_flagged():
    client, _ = refusal_client("The provided sections of the Labour Act do not answer this question.\n\n"
                               "The nearest are [Section 31], [Section 7] and [Section 999].", hit_keys=["31"])
    with client:
        data = client.post("/ask", json={"question": "x?", "act_filter": "labour"}).json()
    assert [(p["number"], p["was_given"]) for p in data["refusal_pointers"]] == [("31", True), ("7", False)]
    assert data["invalid_citations"] == ["Labour Act, Section 999"]


def test_refusal_pointers_under_all_name_the_act():
    client, _ = refusal_client("The provided sections of the Labour Act and the Constitution do not answer this question.\n\n"
                               "The nearest are Article 18 and Schedule 5.", act_filter="all",
                               hit_keys=["constitution:Schedule 5", "constitution:18", "labour:31"])
    with client:
        data = client.post("/ask", json={"question": "x?", "act_filter": "all"}).json()
    assert [p["label"] for p in data["refusal_pointers"]] == ["Constitution, Schedule 5", "Constitution, Article 18"]


def test_an_answer_has_no_refusal_pointers():
    client, _ = make_client()
    with client:
        data = client.post("/ask", json={"question": "x?"}).json()
    assert data["refusal_pointers"] == []
