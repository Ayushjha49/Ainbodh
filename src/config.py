# All paths, model names and numbers used by the pipeline, in one place.
# Paths are built from the project folder, so scripts and tests work from any folder.

import os

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def project_path(relative_path):
    return os.path.join(PROJECT_DIR, relative_path)


# ---------- Data ----------
GOLDEN_PATH = project_path("eval/golden_set_draft.csv")
PIECES_PATH = project_path("data/clean/labour_act_2074_pieces.json")
SECTIONS_PATH = project_path("data/clean/labour_act_2074_ready.json")
VECTORS_PATH = project_path("data/index/labour_act_pieces_embeddings.npy")
EVAL_DIR = project_path("eval")
LLM_CACHE_PATH = project_path("eval/llm_cache.json")

# ---------- Acts ----------
# One entry per Act. "unit" is the word for its numbered parts (Section or Article).
# "heading" is the word of its big divisions (Chapter-3, Part-3).
# The Labour paths are the same files as above, so nothing about the Labour Act moved.
ACTS = {
    "labour": {
        "name": "Labour Act",               # used in citations under the "All" filter
        "full_name": "Labour Act",          # used in the search labels (kept as before)
        "year_bs": 2074,
        "unit": "Section",
        "heading": "Chapter",
        "has_preamble": False,
        "has_schedules": False,
        "pdf_path": project_path("data/raw/labour_act_2074_en.pdf"),
        "raw_json": project_path("data/clean/labour_act_2074_raw.json"),
        "raw_txt": project_path("data/clean/labour_act_2074_raw.txt"),
        "lines_json": project_path("data/clean/labour_act_2074_lines.json"),
        "lines_txt": project_path("data/clean/labour_act_2074_lines.txt"),
        "chunks_path": project_path("data/clean/labour_act_2074_chunks.json"),
        "chunk_id_prefix": "labour_act_2074_s",
        "sections_path": SECTIONS_PATH,
        "pieces_path": PIECES_PATH,
        "vectors_path": VECTORS_PATH,
        "golden_path": GOLDEN_PATH,
    },
    "constitution": {
        "name": "Constitution",
        "full_name": "Constitution of Nepal",
        "year_bs": 2072,
        "unit": "Article",
        "heading": "Part",
        "has_preamble": True,
        "has_schedules": True,
        # Tables printed in side-by-side columns that the PDF text reads row by row
        "column_tables": ["Schedule 4"],
        "pdf_path": project_path("data/raw/constitution_2072_en_official.pdf"),
        "raw_json": project_path("data/clean/constitution_2072_raw.json"),
        "raw_txt": project_path("data/clean/constitution_2072_raw.txt"),
        "lines_json": project_path("data/clean/constitution_2072_lines.json"),
        "lines_txt": project_path("data/clean/constitution_2072_lines.txt"),
        "chunks_path": project_path("data/clean/constitution_2072_chunks.json"),
        "chunk_id_prefix": "constitution_2072_a",
        "sections_path": project_path("data/clean/constitution_2072_ready.json"),
        "pieces_path": project_path("data/clean/constitution_2072_pieces.json"),
        "vectors_path": project_path("data/index/constitution_pieces_embeddings.npy"),
        "golden_path": project_path("eval/golden_constitution.csv"),
    },
}

# The Act filter: which Acts one question is searched in
ACT_FILTERS = {
    "labour": ["labour"],
    "constitution": ["constitution"],
    "all": ["labour", "constitution"],
}


def act_from_command_line(arguments, default="labour"):
    # The offline scripts take an optional Act id: python src/extract.py constitution
    if len(arguments) > 1:
        act_id = arguments[1]
        if act_id not in ACTS:
            raise SystemExit("Unknown Act: " + act_id + ". Choose one of: " + ", ".join(ACTS))
        return act_id
    return default

# ---------- Search ----------
EMBED_MODEL_NAME = "BAAI/bge-small-en-v1.5"
QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "
RERANKER_NAME = "BAAI/bge-reranker-base"   # the ONLY place the reranker is named
RERANK_CANDIDATES = 50   # pieces from the fast search that the reranker re-sorts
RRF_CONSTANT = 60        # the k in 1 / (k + rank)
# How much the reranker's list counts in RRF, per Act filter: w / (k + rank) instead of 1 / (k + rank).
# All 1 (equal). Constitution = 2 was chosen on the dev set (Stage 3, log Step 30) but NOT confirmed
# on the 37 blind Constitution questions (rule fixed 24 Dec: Recall@10 0.736 -> 0.730, MRR 0.586 -> 0.540),
# so it is back to 1 (log Step 45). Weights above 1 also hurt the Labour Act and "All".
RERANK_WEIGHT = {"labour": 1.0, "constitution": 1.0, "all": 1.0}
SEARCH_DEPTH = 30        # pieces looked at when picking one piece per section (dense mode)
TOP_K = 10               # sections given to the LLM
AGENT_MAX_RETRIES = 2    # Stage 4 agent: at most 2 rewrites after a refusal (3 searches)

# ---------- LLM ----------
LLM_MODEL_NAME = "gemini-3.1-flash-lite"
RETRY_WAITS_SECONDS = [60, 120, 240, 480]   # waits after a 503: 1, 2, 4, 8 minutes
PAUSE_BETWEEN_QUESTIONS_SECONDS = 5        # free tier: 15 requests per minute, so at least 4 s apart
RATE_LIMIT_WAIT_SECONDS = 60               # after a per-minute 429: wait once, try once more
# The longest one Gemini request may take. The client's default is no limit at all, and in the
# Stage 3 runs 17 of 288 calls took over 30 s, 12 of them 2 to 34 minutes (normal: 1-2 s; log Step 31).
# The client also sends this limit to the server ("X-Server-Timeout"), which then answers
# "504 DEADLINE_EXCEEDED" when it runs out: that counts as a timeout too (llm.is_timeout).
GEMINI_TIMEOUT_SECONDS = 30                 # web app: a user should not wait longer
EVAL_GEMINI_TIMEOUT_SECONDS = 120           # eval runs: let a slow but working answer finish
TIMEOUT_RETRIES = 1                         # web app: after a timeout, try once more at once, then give up
# Eval runs (eval_answers.py): after a timeout, wait like after a 503 and try again; the 6th timeout
# in a row on one question stops the run (it resumes from there). Waits are left out of latency.
EVAL_TIMEOUT_WAITS_SECONDS = [60, 120, 240, 480, 960]

# Published paid price, standard tier, USD per 1 million tokens (we use the free tier,
# so this is what the same traffic WOULD cost). Thinking tokens are billed as output.
# Source: ai.google.dev/gemini-api/docs/pricing, checked 15 Dec 2026.
PRICE_PER_MILLION = {
    "gemini-3.1-flash-lite": {"input": 0.25, "output": 1.50},
    # Model experiment (plan, 27 Dec 2026): the price from 1 Jan 2027 ($0.75 / $3.75 through 31 Dec 2026),
    # from aistudio.google.com/docs/pricing, checked 27 Dec 2026.
    "gemini-3.8-flash": {"input": 1.50, "output": 7.50},
    # Stronger model + saved rewrites (plan, 29 Dec 2026): no dated change on the pricing page, checked 29 Dec 2026
    "gemini-3.5-flash-lite": {"input": 0.30, "output": 2.50},
    # Learning check after 3.5 Flash-Lite failed (plan, 29 Dec 2026): no dated change, checked 29 Dec 2026
    "gemini-3-flash-preview": {"input": 0.50, "output": 3.00},
}

# ---------- Web demo (src/app.py) ----------
DEMO_DAILY_LIMIT = 100          # questions sent to Gemini per day, so strangers cannot use up the
                                # free quota. Keep it below the daily limit shown in Google AI Studio.
DEMO_MAX_QUESTION_CHARS = 500   # longer questions are refused before any search or Gemini call
