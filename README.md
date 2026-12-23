# Nepal Law RAG: cited answers from Nepal's Labour Act

Ask a plain-English question about Nepal's Labour Act 2074. The system finds the relevant sections, and Gemini answers **only from those sections**, citing them as `[Section N]`. If the Act does not answer the question, it says so with a fixed refusal sentence instead of guessing.

> **Status: development-set numbers; blind evaluation in progress.** Everything below is measured on a 100-question development set that was also used for tuning. Final numbers will come from a blind set (see [Evaluation data](#evaluation-data)).

## Results at a glance

| What | Result (100 dev questions: 75 answerable, 25 not answered by the Act) |
|---|---|
| Right section among the 10 sent to the LLM (Recall@10) | **0.96** |
| Answers fully correct and supported (hand-labelled) | **48 of 73 answered = 66%** |
| Answers that could mislead a user (hand-labelled) | **2 of 100** |
| Questions the Act does not answer, correctly refused | **25 of 25** |
| Answerable questions wrongly refused | 2 of 75 |
| Latency per question, p50 / p95 | 6.2 s / **11.8 s** on a laptop (target: p95 under 10 s; **over the target today**) |
| Cost per 1,000 questions | $0.88 at the published paid price (runs on the free tier today) |

## Examples (real answers from the evaluation run)

**Q:** Can my employer move me from a full-time job to part-time work without asking me?
**A:** No, an employer may not employ a full-time worker in part-time work without his or her consent [Section 19].
This is information, not legal advice.

**Q:** Does my company have to provide a daycare or creche for workers' children?
**A:** The provided sections of the Labour Act do not answer this question.
The nearest sections are those regarding leave and general employer obligations, but they do not mention daycare or creche facilities.
This is information, not legal advice.

## How it works

Built without a RAG framework, so every step (chunking, retrieval, fusion, prompting, evaluation) is visible and measurable.

```
Offline (run once)
  PDF ──> text per page ──> cleaned lines ──> 183 sections ──> 547 sub-section pieces ──> embeddings
          (PyMuPDF)         (site lines,      (a section       (labelled "Labour Act 2074 |
                             page numbers      starts only      Chapter | Section N: Title | Part k of n")
                             removed)          at "N+1.")

Per question
  question
    ──> fast search: bge-small-en-v1.5, dot product over 547 pieces ──> top 50 pieces
    ──> reranker: bge-reranker-base (cross-encoder) re-scores those 50
    ──> Reciprocal Rank Fusion of the two rankings ──> 10 different sections
    ──> gemini-3.1-flash-lite gets the full text of those 10 sections and the rules:
        use only these sections, cite [Section N], refuse with the exact sentence
        "The provided sections of the Labour Act do not answer this question."
    ──> answer with citations, or the refusal
```

Design choices, each measured on the development set:

- **Sub-section pieces for search, whole sections for the LLM.** Small pieces make search precise. But when the LLM saw only a piece, it sometimes saw the wrong half of a section, so it gets each section's full text.
- **One slot per section.** Ten pieces from the same section would waste the prompt on one rule.
- **Fusion instead of choosing.** The fast search and the reranker fail on different questions. Reciprocal Rank Fusion (score = Σ 1 / (60 + rank)) uses only ranks, so the two score scales never need matching.
- **The section text is never changed.** Cleaning and labels apply only to the copy used for search.

## Results in detail

### Retrieval (free to run, no LLM; 75 answerable questions)

| Setting | Recall@10 | MRR |
|---|---|---|
| Fast search only (bge-small-en-v1.5) | 0.947 | 0.702 |
| + MiniLM reranker (ms-marco-MiniLM-L-6-v2) | 0.913 | 0.755 |
| + bge-reranker-base | 0.940 | 0.755 |
| **Fusion: fast search + bge-reranker-base (used)** | **0.960** | **0.766** |

Recall@10: share of gold sections found among the 10 sections sent to the LLM. MRR: average of 1 / (rank of the first gold section), so it rewards putting the right section near the top.

### End to end (gemini-3.1-flash-lite, 100 questions)

Every answer was labelled by hand against the section text and a reference answer, with a 7-label rubric:

| Label | Count |
|---|---|
| Correct & supported | 48 |
| Partly correct (true and cited, but misses a part of the reference answer) | 23 |
| Wrong | 1 |
| Faithful but wrong (quotes the Act correctly, but a different section decides the case) | 1 |
| Unsupported claim | 0 |
| Correct refusal | 25 of 25 |
| Wrong refusal | 2 |

- **Faithfulness: 48 / 73 = 66%** of answered questions are fully correct and supported. This is a strict number: an answer is "Partly correct" if it leaves out anything the reference answer gives, even a related rule the question did not directly ask about.
- **Harmful: 2 / 100.** Both cite real text from the Act (details below).
- An answer that makes a claim and then adds the refusal sentence counts as an **answer**, not a refusal. A refusal's pointer to the "nearest sections" earns no citation credit.
- **How reliable the labels are:** on a 25-answer sample, a second, independent labelling pass (done blind, before seeing my labels) agreed on 23 of 25 labels, and on 25 of 25 harmful vs not-harmful calls.
- **An LLM judge is not used for these numbers.** A Gemini judge matched the hand labels on 24 of 25 answers it had been tuned on. But on answers it had not seen, it called a wrong answer correct and labelled 7 of 27 refusals as answers. It is used only to choose which answers a person reads first. Refusals are labelled by a rule in code.
- **Run-to-run noise:** running the same 100 questions twice with nothing changed, 95 answer texts differed but only about 1 outcome in 100 changed. A change that moves one question is treated as noise unless its cause can be shown.

### Latency and cost

Measured over 100 fresh calls on a laptop (Apple Silicon Mac, models on its GPU, Gemini free tier):

| Part | p50 | p95 |
|---|---|---|
| Retrieval (fast search + reranker) | 3.0 s | 5.5 s |
| Gemini | 3.1 s | 9.1 s |
| **Whole question** | **6.2 s** | **11.8 s** |

- **Target: p95 under 10 s end to end, on the deployment hardware. Today's p95 (11.8 s) is over the target.**
- The reranker takes about 3.5 s of every question; the fast search takes 16 ms. The slow tail comes mostly from Gemini.
- Average prompt: 3,159 input tokens and 58 output tokens (thinking included). At the published paid price for gemini-3.1-flash-lite ($0.25 / 1M input, $1.50 / 1M output tokens, checked 15 Dec 2026), that is **$0.88 per 1,000 questions**. Input tokens are 90% of the cost.

### Known failures

| Question (row) | What goes wrong | Why |
|---|---|---|
| "Who counts as a labour under this law?" (8) | Wrongly refused | Section 2 (Definitions) is one 791-word piece, longer than the 512-token model limit, so most of it is never embedded. |
| "The owner says if I don't keep working for him without pay he will tell the police I stole from him." (83) | Wrongly refused | The user describes a situation; the law names it ("forced labour", Section 4). The search follows other words. |
| "I got this factory job through a manpower agency … the agency has no license. Who is actually my employer?" (94) | **Misleading answer** | Licence sections crowd out Section 66. The answer quotes the definition in 2(m) correctly but misses the rule that decides the case. |
| "Our company sells chemicals to factories. What paperwork must we give the factory owner?" (16) | **Wrong answer** | Cites the right section (72) but applies 72(2), which is about equipment manufacturers and installers, to a chemical supplier. |

Planned fixes: split Section 2 into one piece per definition; rewrite the user's question into legal terms and retry when the retrieved sections are not enough.

## Evaluation data

- **Development set** (`eval/golden_set_draft.csv`): 100 questions in everyday words: 67 with one gold section, 8 with several, and 25 that the Act does not answer and must be refused. Each label was checked by reading the section and searching the whole Act, never by using the system. The questions were written while reading the law, so their wording may be closer to the Act than real users' questions. Final numbers come from a blind set of 75 questions written by four people who never saw the law or the system.
- **Blind set** (`eval/blind/`): 75 questions, 38 about the Labour Act and 37 about the Constitution. The Labour Act questions are split at random into two halves of 19. One half is run once for an interim result; the other stays untouched until the final evaluation. The system is never run on blind questions during development.
- **Source text:** an English translation of the Labour Act 2074 from FAOLEX (see `sources.csv`). It is not an official version and may lack later amendments.

## Run it

Tested with Python 3.14 on macOS (Apple Silicon).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a file `.env` in the project folder with your Gemini API key (never commit it):

```
GEMINI_API_KEY=your-key-here
```

On first use, the two models download from Hugging Face: bge-small-en-v1.5 (about 130 MB) and bge-reranker-base (about 1.1 GB).

### Web app

The web app is a FastAPI server (`src/api.py`) and a React page (`frontend/`). The models load once when the server starts (about 15 s).

Build the page once (needs Node.js 22 or newer; the packages are about 90 MB on disk):

```bash
cd frontend
npm install
npm run build      # type check, then the page goes to frontend/dist
cd ..
```

Then start the server and open http://127.0.0.1:8000:

```bash
uvicorn api:app --app-dir src
```

The same server answers the API and serves the page. The API is described at http://127.0.0.1:8000/docs:

| Endpoint | What it does |
|---|---|
| `POST /ask` | `{"question": "...", "act_filter": "labour"}` (or `constitution`, `all`) → the answer, its citations with the full text of each cited section, cited numbers that do not exist (`invalid_citations`), the sections searched, and the time taken |
| `GET /acts` | The laws, the Act filters and example questions |
| `GET /section/{act}/{number}` | The text of one section, e.g. `/section/labour/31`, `/section/constitution/17`, `/section/constitution/Schedule 5` |
| `GET /health` | Whether the server is up and the models are loaded |

Questions are never logged or saved. Questions over 500 characters are refused, and a daily limit (`DEMO_DAILY_LIMIT` in `src/config.py`) protects the Gemini quota. The API key stays on the server.

To change the page with live reloading, run the server as above and, in a second terminal, `cd frontend && npm run dev`, then open http://127.0.0.1:5173. The page's tests: `cd frontend && npm test`.

### Commands

Run every command from the project folder. Most commands take `act=labour` or `act=constitution` (which question set) and `filter=labour`, `filter=constitution` or `filter=all` (which laws are searched). The default is the Labour Act.

| Command | What it does | Gemini calls |
|---|---|---|
| `python src/answer.py` | Ask questions in the terminal (`filter=` picks the laws) | 1 per question |
| `python src/answer.py dry` | Show which sections would be sent, without calling Gemini | 0 |
| `python src/eval_retrieval.py rrf` | Recall@10, MRR and the recall curve, e.g. `rrf act=constitution` or `rrf act=labour filter=all` | 0 |
| `python src/eval_answers.py 10 gemini-3.1-flash-lite rrf` | Full evaluation on the 100 Labour questions (`act=` / `filter=` as above); resumes if stopped | up to 100 |
| `python src/eval_answers.py 10 gemini-3.1-flash-lite rrf dry` | Re-check and re-score a saved run | 0 |
| `python src/compare.py <run A> <run B>` | Scoreboard for two saved runs, and every question that changed | 0 |
| `python src/app.py` | The older Gradio demo for the Labour Act (needs `pip install gradio==6.34.0`) | 1 per question |
| `python -m pytest` | Tests | 0 |

The processed sections and the embeddings are already in `data/`, so the offline pipeline is only needed to rebuild them:

```bash
python src/extract.py        # PDF -> text per page
python src/clean.py          # remove site lines and page numbers, join split lines
python src/split.py          # 183 sections
python src/prepare.py        # search labels; the original text stays unchanged
python src/make_pieces.py    # 547 sub-section pieces
python src/embed_pieces.py   # embeddings -> data/index/
```

Each script takes the Act as its argument, e.g. `python src/split.py constitution` (Preamble, 308 Articles and 9 Schedules; 1,130 pieces). Without one it uses the Labour Act.

Rebuilding from the PDFs also needs PyMuPDF: `pip install pymupdf==2.0`.

## Project layout

```
src/       pipeline modules (config, corpus, retrieval, prompting, llm, pipeline, metrics),
           offline scripts, evaluation scripts, the terminal app, the web API (api.py)
frontend/  the React web page (Vite, TypeScript, Tailwind)
tests/     unit tests, one per API endpoint included (no models, no API key)
eval/      development sets, blind set, saved runs, hand labels
data/      raw PDFs, processed sections, embeddings
docs/      project plan and a step-by-step log of every experiment
```

## Roadmap

1. Retrieval fixes: split Section 2 into its definitions.
2. An agent step: check whether the retrieved sections are enough; if not, rewrite the question into legal terms and retry (at most twice). Compared against the plain pipeline on quality, LLM calls, latency and cost.
3. More Acts: the Constitution of Nepal, then the Consumer Protection Act and the Privacy Act, with the Act's name in each citation.
4. An API (FastAPI), Docker, CI and a public deployment, with p95 measured against the 10 s target.
5. Final numbers on the blind set.

## Disclaimer

This is information, not legal advice. Answers are based on an unofficial English translation that may not include later amendments.
