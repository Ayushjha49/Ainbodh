# Ainbodh (Nepal Law RAG): project plan

> **Working agreement (from 11 Dec 2026):**
> - Work autonomously inside each stage, and commit after each completed step (plain message, no trailers; pushing is done by hand after each checkpoint).
> - Stop and wait only at:
>   - the learning checkpoint (C1–C6)
>   - downloads over 50 MB
>   - deleting, moving or renaming files, or layout changes beyond this plan
>   - anything involving `.env` or the API key
>   - decision points with a close or surprising result
> - Otherwise decide by this plan's rules and log the reason. If a long Gemini run stops on 429, record where it stopped and report it at the checkpoint.

## Context

**Where we are (checked in the repo, 11 Dec 2026):**
- The Labour Act pipeline works end to end: 183 sections, 547 pieces, bge-small, bge-reranker-base, RRF, and the top 10 different sections sent whole to `gemini-3.1-flash-lite`.
- Dev set: 100 questions (67 single, 8 multi, 25 not_in_act). Retrieval with RRF: Recall@10 0.960, MRR 0.766.
- The RRF end-to-end run is stopped at **14 of 100** (Gemini 503 errors). The RRF code is already committed (`25e3dc7`), and the working tree is clean.
- Learning log has Steps 1–4. Steps 5 (recall curve), 6 (rerankers) and 7 (RRF) are missing.
- **The same RRF logic is written twice** (`src/eval_retrieval.py:113-135` and `src/eval_answers.py:122-163`). This is the kind of drift that caused the Step 3 bug.
- **A trap:** `eval_retrieval.py rrf` uses the MiniLM reranker by default; `eval_answers.py` uses bge-reranker-base.
- `src/answer.py` uses old retrieval (plain top-10 pieces, duplicates allowed, no whole sections) and a different model (`gemini-3.5-flash`).
- Section 2 is a single 791-word piece, but the embedding limit is 512 tokens, so most of it is never embedded.
- There are no tests. pytest, LangGraph and FastAPI are not installed.

**Goal:** a project that is honest, measured and ready for production, and that I fully understand. It needs measured retrieval and answer quality, an agentic layer, four Acts, a deployed API, and a README with real numbers and an error analysis.

**Decided with Ayush:**
- About 30 h/week. No deadline: quality and accuracy come before speed.
- **Must-have Acts (exactly four):** Labour, **Constitution (main motive: understanding and quoting it)**, Consumer Protection, Privacy. RTI, Civil Code and the rest are nice-to-have (Stage 10).
- Agent: plain Python first, then port to LangGraph.
- Blind set: written by 3–5 friends or classmates.

PDF check (all have a text layer, so no OCR is needed):

| Act | Pages | Words |
|---|---|---|
| Labour | 82 | 28,400 |
| Constitution | 161 | 52,800 |
| Consumer Protection | 34 | 11,100 |
| Privacy | 19 | 6,100 |

---

## How every stage works

### The experiment loop (every change, no exceptions)
1. **Predict** with the free check first. Run retrieval-only eval (no Gemini) and write down what we expect.
2. **Build one change.** Only one.
3. **Run the same evaluation**: same questions, same Gemini model, same settings otherwise.
4. **Compare in a table** against the baseline, and list every question that flipped (better or worse).
5. **Read the failures** and the flipped answers by hand.
6. **Decide:** keep, drop, or adjust. Write the decision and the numbers in LEARNING_LOG.md.
7. If the difference is smaller than the **noise floor** (measured in Stage 2), call it "no change".

### The learning checkpoint (last step of EVERY stage, never skipped)
- **C1.** Explain what we built and where it sits in the whole system. Use the Concept / Analogy / In our project / Interview answer format.
- **C2.** Before/after numbers for the stage, and what they mean.
- **C3.** Problems we hit, why they happened, and why we chose this fix over the alternatives.
- **C4.** 2–3 check questions, **one at a time**. If an answer is off, explain again a different way.
- **C5.** The 3 most likely interview questions about this stage, with short model answers.
- **C6.** Update `docs/LEARNING_LOG.md`, the local project notes (never committed) and the "Plan changes" log here. Give a 5-line summary of code changes and commits made in the stage. Review the plan for the next stage. **Wait for "go".**

### Time-box rule
If a stage takes **more than 50% longer than its estimate** (e.g. a 20 h stage reaches 30 h), stop at that point and run its learning checkpoint early. Then decide together: **continue** (with a new estimate), **cut scope** (drop steps marked Nice, or move them to Stage 10), or **move on** (record what is unfinished). The decision goes in the "Plan changes" log.

### Repository rule
Committed files (this plan, `docs/LEARNING_LOG.md`, the README, code, comments, commit messages) never mention AI assistance or the tools used to write them. The dev set is described honestly as a "development set used during tuning", without claims about who wrote each question.

### Gemini free-tier rules (all stages)
- Retrieval-only eval is free: always run it first, and spend Gemini calls only when it predicts a change.
- Exponential backoff on 503 errors (Stage 0). On 429 (quota), stop cleanly and resume later. Results files already resume.
- An LLM response cache keyed by (model, prompt): re-scoring and regression checks then cost nothing (Stage 1).
- Develop agent ideas on a 20-question subset. Run the full set once per decision.
- If `gemini-3.1-flash-lite` is retired mid-project: re-run the current baseline on the new model once, record it in Plan changes, and continue.

---

## Proposed code layout (Ayush must approve in Step 1.1; nothing moves before that)

Plain Python modules in `src/`, no package tricks. Each module has one job and can be tested alone.

| Module | Job | How we test it alone |
|---|---|---|
| `config.py` | All paths, model names, k values and constants in one place | — |
| `corpus.py` | Load pieces, sections and vectors (later per Act) | Counts match: 183 sections, 547 pieces, vectors shape (547, 384) |
| `retrieval.py` | `dense_search`, `rerank`, `rrf_fuse`, `retrieve(question)` → ranked sections | `rrf_fuse` on toy lists checked by hand; full retrieval gives the same 100 rankings as today |
| `prompting.py` | Rules text, `build_prompt(question, sections)` | Prompt for a fixed input matches a saved expected text |
| `llm.py` | Gemini call with backoff, cache, and timing/token logging | A fake client that fails twice with 503, then succeeds |
| `metrics.py` | `is_refusal`, `cited_sections`, `recall_at_k`, `reciprocal_rank`, … | pytest with real answer strings (e.g. "Sections 29 and 31") |
| `pipeline.py` | `answer_question(q)` = retrieve → prompt → LLM. Returns answer, sections, timings, tokens | Dry-run mode (no LLM): prompts identical to the saved RRF run |
| `agent.py` (Stage 4) | Grade → rewrite → retry loop | Grader scored alone as a classifier; trace for each question |
| `api.py` (Stage 8) | FastAPI wrapper around `pipeline` / `agent` | FastAPI TestClient with a fake LLM |
| `eval_retrieval.py`, `eval_answers.py`, `answer.py` | Thin runners that use the modules above | — |
| `compare.py` (new) | Scoreboard: two result files → standard table + flipped questions | Run on two existing result files |

- Tests go in `tests/`. They never download models or call Gemini, so CI can run them.
- Offline scripts (`extract`, `clean`, `split`, `prepare`, `make_pieces`, `embed_pieces`) stay as they are until Stage 5, when they get a per-Act setting.
- Old exploration scripts (`search.py`, `embed.py`, `show_top*.py`, `peek.py`, `check_spacing.py`, `list_models.py`): Ayush decides whether to keep, move to `src/scratch/`, or delete.

---

## Stage order and why

| # | Stage | Must / Nice | Why here |
|---|---|---|---|
| 0 | Close out pending work + start blind set | Must | Finish the running experiment before starting new ones. Blind writers need weeks of lead time. |
| 1 | Shared modules + tests + `answer.py` aligned | Must | Every later stage changes retrieval or eval; one shared copy stops the drift we already hit once. The app must use what we measure. |
| 2 | Better evaluation | Must | The "cited" metric already gave full marks to a wrong answer. Fix the yardstick before trusting more experiments. |
| S | **Showable v1** (README v1 + simple demo) | Must | First moment with trustworthy numbers (faithfulness, latency, cost). Gives something to show job applications now. |
| 3 | Retrieval fixes (Labour) | Must | Known misses, cheap to fix, measured with the new yardstick. Gives the agent a strong baseline to beat. |
| 4 | Agentic RAG | Must | Only worth adding if it beats a strong non-agent pipeline. Measured on one Act, so nothing else is changing. |
| 5 | Multi-Act foundation | Must | Generalise the pipeline once, while there is only one Act to check against (regression). |
| 6 | Constitution | Must | The main motive. Articles, Parts and Schedules are new structure. |
| 7 | Consumer Protection → Privacy | Must | Small, clean Acts. They test routing and overlap (privacy is also Constitution Article 28). |
| 8 | API, Docker, CI, load test, deploy | Must | Wrap a settled system. API shape depends on multi-Act citations. |
| 9 | Final blind eval, error analysis, README, resume bullets | Must | Honest numbers only after the system is frozen. |
| 10 | Extras (incl. more Acts) | Nice | Only after 9. |

Estimated total: about 250–325 hours, so roughly 8.5–11 weeks at 30 h/week, checkpoints included. Estimates get revised at every checkpoint.

### Minimum resume-worthy version (MRV)
**Stages 0–4 + Showable v1 + a light deploy update (agent in the demo) + a mini blind evaluation on the Labour Act.**
- About 135–175 h, so roughly 5–6 weeks at 30 h/week. Showable v1 lands after about 60–80 h (2–3 weeks).
- It already has: measured retrieval and answer quality (faithfulness, cost, latency), an agentic layer compared against a strong baseline, a public demo, and blind numbers.
- **Mini blind evaluation:** split the Labour blind questions in half at random when they arrive. Half A is run once at MRV for the README; Half B stays untouched for the final Stage 9 run. Neither half is ever used for tuning.

### If I fall behind: cut in this order (first cut first)
1. Stage 10 extras (all of it).
2. Stage 8 Nice items: web/Gradio polish, load test with real Gemini (keep the fake-LLM load test).
3. Stage 3.5 embedding model upgrade, and Stage 3.3 BM25 on Labour (re-tested in Stage 6 anyway).
4. Stage 7 Privacy, then Stage 7 Consumer Protection. The routing experiment then runs on Labour + Constitution only.
5. **Never cut:** Stages 0–2, Showable v1, Stage 4's measured comparison, the Constitution (Stages 5–6, the main motive) once MRV is done, and the Stage 9 blind evaluation + README.

---

## Stage 0: Close out pending work (≈8–12 h)

**Goal:** finish the RRF end-to-end run, fill the learning log, and start the blind-set process.

**Steps**
- 0.1 Add exponential backoff to `ask_llm` in `src/eval_answers.py`: waits of 1, 2, 4 and 8 min on 503/UNAVAILABLE, then stop cleanly. 429 still stops at once. Check: a tiny script with a fake function that fails twice.
- 0.2 Resume the run: `python src/eval_answers.py 10 gemini-3.1-flash-lite rrf` (from question 14). Can run overnight.
- 0.3 Compare `unique` and `rrf` on 100 questions: table, flipped questions, then read the failures.
- 0.4 LEARNING_LOG entries for Step 5 (recall curve, `where_is_gold`), Step 6 (rerankers), Step 7 (RRF retrieval), Step 8 (RRF end to end).
- 0.5 Commit the results file + log (pushing is done by hand at the checkpoint).
- 0.6 Write `docs/BLIND_SET_BRIEF.md` for friends: topics of the Labour Act and the Constitution, "write how you'd really ask", 10–20 questions each, include some the law may not answer. They never see the golden set or the system. Send it.

**Deliverables:** backoff code, `eval/answers_..._top10_rrf.json` (100/100), log Steps 5–8, blind-set brief.
**Metrics / baseline:** in pile, cited, wrongly refused, no-answer refused, compared with `unique` on 100 (0.947 / 0.947 / 3 / 25 of 25).
**Exit:** RRF run complete, comparison table in the log, committed, brief sent.
**Decision:** if RRF end to end is not better than `unique` (beyond one question), keep RRF anyway only if retrieval MRR gains hold, and write down why. Otherwise go back to `unique` as the baseline.
**0.C Learning checkpoint** (C1–C6).

---

## Stage 1: Shared modules, tests, aligned app (≈18–25 h)

**Goal:** one copy of every pipeline part, used by both eval scripts and the app, with small tests. **No number may change.**

**Steps**
- 1.1 Show the layout above. Ayush approves or edits it. Nothing moves before that.
- 1.2 Install pytest (≈3 MB). Create `metrics.py` + `tests/test_metrics.py`. Recall and MRR examples are worked by hand.
- 1.3 `config.py`, `corpus.py`, `retrieval.py` (dense, rerank, RRF). Reranker name defined once, which removes the MiniLM trap. `tests/test_rrf.py` on toy lists.
- 1.4 Point `eval_retrieval.py` at `retrieval.py`. **Regression:** all 100 per-question rankings and Recall@10/MRR identical (0.960 / 0.766).
- 1.5 `prompting.py`, `llm.py` (backoff moved here, plus cache), `pipeline.py` with a dry-run mode.
- 1.6 Point `eval_answers.py` at `pipeline`. **Regression (no Gemini calls):** for all 100 questions, the retrieved sections and `prompt_words` equal the saved RRF run.
- 1.7 `answer.py` uses `pipeline` and `gemini-3.1-flash-lite`. Manual check: rows 15 and 41 give the same sections as the eval.
- 1.8 Each results file records run metadata: git commit, model, mode, k, date.

**Deliverables:** modules, `tests/`, aligned `answer.py`.
**Metric:** a regression with no differences (same numbers before and after).
**Exit:** `pytest` passes; retrieval numbers and prompts are identical; the app and eval share code.
**Decision:** if any ranking differs, stop and find out why before moving on. A difference means the old scripts disagreed somewhere.
**1.C Learning checkpoint.**

---

## Stage 2: Better evaluation (≈22–30 h)

**Goal:** metrics that catch wrong answers, plus latency, cost and run-to-run noise.

**Steps**
- 2.1 Citation regex. Collect real citation strings from all saved answers ("Sections 29 and 31", "Sections 29, 30 and 31", "Section 77(5)"). Write tests first, then fix. Re-score saved answers for free and compare the old and new "cited" scores.
- 2.2 Latency and tokens. Time embed, rerank and LLM separately. Read Gemini `usage_metadata` (input and output tokens). Cost per 1,000 queries at the published paid price (free tier = $0 today, so we report "would cost"). Report p50 and p95.
- 2.3 `compare.py` scoreboard: one standard table + list of flipped questions. Used in every later experiment.
- 2.4 Noise floor. Re-run the baseline once more (100 calls), cache off, and count answers that flip. **Decision:** if more than 2 flip, test `temperature=0` as its own experiment. If it is stable, adopt it as the new baseline (logged in Plan changes).
- 2.5 Faithfulness rubric: Correct & supported / Partly correct (missing part) / Unsupported claim / Wrong / **Faithful but wrong** (accurate quote, wrong rule; e.g. row 94) / Correct refusal / Wrong refusal. Harmful labels (Wrong, Faithful but wrong, Unsupported claim) are also reported as their own count. "Missing" is judged against the reference answer, not only against what the question asks (rule added 17 Dec 2026). A labelling script shows question, reference answer, answer and cited section text side by side, and writes `eval/faithfulness_labels.csv`.
- 2.6 Hand-check 25 answers. Stratified sample: single, multi, not_in_act, past failures (15, 37, 75, 83, 86, 94).
- 2.7 LLM-as-judge (decision step). Gemini judge with the same rubric, scored against the 25 hand labels. *(Outcome, 17 Dec 2026: v2 passed this rule but failed the first unseen spot check, so it is used for triage only and faithfulness comes from hand labels; see Plan changes.)* **If agreement ≥ 22/25 and every hand-labelled harmful answer is also labelled harmful by the judge (rule added 17 Dec 2026):** use it on all questions in future runs, and hand-check 10 per stage as a spot check. **If not:** improve the judge prompt once; if still below, stay with hand checks only. Note the bias risk: Gemini judging Gemini.

**Deliverables:** fixed `metrics.py` + tests, `compare.py`, timing/token logging, noise floor number, faithfulness labels, judge agreement.
**Metrics:** Recall@10, MRR, in pile, cited (fixed), **faithfulness %**, wrong refusals, no-answer refusals, latency p50/p95, tokens/query, cost/1,000 queries.
**Baseline:** the Stage 0 RRF run.
**Exit:** a single scoreboard prints all metrics for any run; the noise floor and faithfulness % of the baseline are known.
**2.C Learning checkpoint.**

---

## Milestone S: Showable v1 (≈10–15 h)

**Goal:** a public repo with a README v1 (honest Labour Act numbers so far, clear run instructions) and, if cheap, a simple public demo. Something to send with job applications now.

**Steps**
- S.1 README v1 draft:
  - what the project does, and a short pipeline diagram (text)
  - the Stage 0–2 results tables: retrieval, end to end, faithfulness, latency, cost/1,000 queries
  - known failures, labelled clearly: "development-set numbers; blind evaluation in progress"
  - the dev set, described neutrally (decided 23 Dec 2026): "written while reading the law, so its wording may be closer to the Act than real users' questions; final numbers come from a blind set of 75 questions written by four people who never saw the law or the system." Describe the 23 / 25 agreement as "a second, independent labelling pass (done blind, before seeing my labels)", not as two people, and do not say who wrote which questions.
  - setup and run instructions (`pip install -r requirements.txt`, `.env` with `GEMINI_API_KEY`, the offline pipeline, `answer.py`, the two eval scripts)
  - a "Roadmap" section: agent, Constitution and more Acts, API
- S.2 Make `requirements.txt` (pinned versions) and check the run instructions work in a fresh virtual environment.
- S.3 Demo, decision step. Try a small Gradio app on Hugging Face Spaces (free CPU, the Gemini key stored as a Space secret, a daily request cap so strangers cannot use up the free quota). I'll give the Gradio download size before installing.
  - **If it works within ~4 h:** keep it and link it from the README.
  - **If not:** record a short terminal demo GIF/video of `answer.py` and link that instead. Retry the live demo in Stage 8.
- S.4 Ayush reads the README with a recruiter's eye: are numbers clear in 30 seconds? Is anything over-claimed?
- S.5 Repo goes public (Ayush pushes). Final check before pushing that no committed file mentions AI assistance.

**Deliverables:** `README.md` v1, `requirements.txt`, demo link or recording.
**Exit:** a stranger can understand the results and run the project from the README alone; the repo is public.
**S.C Learning checkpoint** (short: how to explain the project in 60 seconds and in 5 minutes).

---

## Current order (changed 23 Dec 2026): Stage A, then Stage B

Stages 3 and 4 are on hold, and so is S.3 (the Hugging Face Space; `src/make_space.py` stays as it is). Stage A takes the parts of Stages 5 and 6 that are needed to add the Constitution. Stage B brings forward the API part of Stage 8 and replaces the Gradio page with a real web app. The RAG code stays plain Python, with no LangChain.

### Stage A: Add the Constitution (≈35–45 h)

**Steps**
- A.1 Source: the official English text from the Nepal Law Commission (it includes the second amendment), recorded in `sources.csv`. The file size is stated before downloading.
- A.2 Per-Act layout and settings (proposed for approval, as in 5.1). Every section, piece and vector is tagged with its Act. The Labour Act files and results must stay identical.
- A.3 Extract, clean and split the Constitution by Article with the expected-next-number rule, then into pieces by clause. Gap check: the Preamble, every Article, Parts and Schedules. Token audit.
- A.4 Act-named citations: `[Constitution, Article N]` and `[Labour Act, Section N]`. Update the prompt rules, the citation checks, refusal detection and tests.
- A.5 Act filter: Labour / Constitution / All.
- A.6 Constitution dev set for tuning: single, multi and not_in_act questions, labelled by reading the text and searching the whole Constitution, never with the search system. The 37 blind Constitution questions stay untouched for the final test.
- A.7 Measure Recall@10 and MRR on the Constitution dev set (free).
- A.8 Labour regression: the 100 Labour questions with the Labour filter and with "All", compared with the baseline (Recall@10 0.960, MRR 0.766, the same refusals). The end-to-end runs need Gemini; Ayush starts them.

**Exit:** gap check clean; Constitution Recall@10 and MRR measured; Labour numbers unchanged within noise, under both filters.
**A.C Learning checkpoint.** Wait for approval before Stage B.

### Stage B: Web app (≈30–40 h, only after Stage A is approved)

**Steps**
- B.1 FastAPI backend wrapping the existing pipeline: `POST /ask` (question + Act filter → answer, citations, cited section texts, timing), `GET /acts`, `GET /section/{act}/{number}`, `GET /health`. Models load once at startup. Keep the daily limit and the 500-character cap. User questions are never logged or saved. The Gemini key stays on the server. Tests for every endpoint, with a fake LLM.
- B.2 React + Vite + TypeScript + Tailwind frontend in `frontend/`: question box, Act picker, example questions, clickable citations that open the exact law text beside the answer, a friendly look for refusals, loading and error states, response time, and a "not legal advice" note. No extra frameworks.
- B.3 README run instructions and the learning log.

Download sizes (Node.js, npm packages) are stated before installing.
**B.C Learning checkpoint.**

**Stage B done (23 Dec 2026).** B.1–B.3 built, the page redesigned as Ainbodh, and the B.C check questions answered. The real end-to-end check with Gemini in the browser passed (Ayush): a Labour answer, a Constitution answer, a refusal, and a "Both laws" answer. Stages 3 and 4 stay on hold until Ayush chooses the next stage.

---

## Stage 3: Retrieval fixes on the Labour Act (≈25–35 h)

**Goal:** fix the known misses one change at a time, without overfitting the dev set.

**Steps**
- 3.0 Grow the dev set by 20–30 harder Labour questions (rows 101+), mostly "situation, not legal term" and "needle in a list". Labels come from reading the law, **never** from the system. Reason: only 2 current questions test situation wording, too few to measure a fix.
- 3.1 Token audit: count tokens of every piece with the bge tokenizer and list every piece over 512. Section 2 is known; are there others?
- 3.2 Split Section 2 into one piece per definition, with labels like `Section 2(x): "labour" means…`. Test: the definition count matches the text, and the joined pieces equal the original. Measure: row 8 and all retrieval metrics (free), then end to end.
- 3.3 BM25 as a third RRF list (`rank_bm25`, tiny). Exact legal terms and numbers. **Decision:** keep if Recall/MRR improve beyond noise. It is likely to matter more for the Constitution ("Article 17"), so even if it is neutral here, re-test it in Stage 6.
- 3.4 Always-on query rewrite: one Gemini call turns everyday words into legal terms; search with original + rewrite, fused. Measure quality **and** the extra latency and tokens. Watch not_in_act refusals. **Decision:** keep only if gains beat the noise floor and add no new failures. Either way, its numbers become the bar the agent must beat in Stage 4.
- 3.6 Weighted RRF (from the Stage A checkpoint): count the reranker's list more than the fast search (for example weight 2), or always keep the reranker's top 3 in the final 10. Reason: under "All", Article 39 was reranker rank 1 but fast-search rank 56, and 1/61 + 1/116 = 0.025 lost to sections at rank 5 in both lists (2/65 = 0.031). Test on both Acts and under "All"; keep only if Labour stays at 0.960 / 0.766 or better.
- 3.5 (Nice, only if the remaining misses look like embedding weakness) Try `bge-base-en-v1.5` (≈440 MB download, so say the size first). `bge-m3` (≈2.3 GB) only if there is a strong reason.

**Deliverables:** larger dev set, token audit, new pieces + embeddings, BM25 result, rewrite result.
**Metrics / baseline:** full Stage 2 scoreboard against the Stage 2 baseline; target rows 8, 83, 94, 75, 86.
**Exit:** each change kept or dropped with a table, and a new baseline set.
**3.C Learning checkpoint.**

**Stage 3 status (24 Dec 2026):** 3.0 done (Labour 126 rows, Constitution 108). 3.2 kept: Section 2 split, Labour 0.973 / 0.777 (row 8 fixed). 3.6 and 3.7: no change helps the Labour Act; a higher reranker weight helps the Constitution filter only (open decision at 3.C). Reranker input (title or text only) dropped. 3.8: rows 13 and 83 need a rewrite (Stage 4). Details in log Steps 28–29.

**Approved at 3.C (24 Dec 2026, Ayush):** reranker weight 2 for the Constitution filter only (chosen on the dev set, checked on the new rows, to be confirmed on the blind questions); Section 94(1) split like Section 2 (no Labour piece over 512 tokens now; scores unchanged, 16 Labour piles differ); row 27 gold = Section 106 or 107 (alternatives with `|` in the strict gold). New baseline: Labour 0.973 / 0.784, Constitution 0.927 / 0.741 (old rows). Next: the Gemini run with `tag=stage3` (Ayush starts it). Log Step 30.

**Stage 3 Gemini runs (24 Dec 2026):** old rows Labour 0.973 / 0.973 cited (wrongly refused 83, 94), Constitution 0.927 / 0.917 (7, 13), Labour under All 0.973 / 0.973 (83); all no-answer questions refused. New rows: Labour 0.962, Constitution 1.000. Harmful readings: row 94 under All and row 120 (both runs), Faithful but wrong. Hung Gemini calls (17 of 288 over 30 s) fixed with a 30 s request timeout and one retry. Next: the Constitution prompt experiment (`rules=complete`, 108 calls), labelled on the same 15 ids before and after. Log Step 31.

**Rule fixed before any blind result (24 Dec 2026, Ayush): confirming the Constitution weight.** On the 37 blind Constitution questions (gold labelled by reading the law, never with the system), run retrieval only, once with weight 1 and once with weight 2. Weight 2 is confirmed if its Recall@10 is not lower AND its MRR is higher. Otherwise the Constitution filter goes back to weight 1. Reason: the weight was chosen on the dev set after trying several settings, and the 48 new rows are too easy (1.000) and too few to show a real difference.

**Hand label (Ayush, 24 Dec 2026):** Labour row 120 in both Stage 3 runs = Faithful but wrong (harmful): Section 159, not 165, decides the case.

**Constitution prompt experiment (24 Dec 2026, log Step 32):** `rules=complete` (option B) on the same 15 hand-labelled answers: correct & supported 2 → 8, partly correct 13 → 7, harmful 0 → 0. Code metrics unchanged (cited 0.955, wrongly refused 7 and 13, 20/20 refusals); answers 42 → 74 words, output tokens 52 → 89, cost $1.09 → $1.16 per 1,000. Caveats: Ayush knew which round was "after" (a hidden relabel of the 6 changed questions, 12 answers, is set up), and option B also dropped "short" from rule 4, so it changed two things. **Decision rule, fixed before any hidden label (Ayush, 24 Dec 2026):** keep option B as the Constitution filter's default if, in the hidden labels (`ayush_hidden`), the "after" answers get MORE Correct & supported than the "before" answers AND NO MORE harmful ones. Otherwise the Constitution filter keeps the standard rules. Until the hidden labels are done, the default stays the standard rules.

**Possible follow-up (not now): option B with "short" put back.** Option B changed two things in rule 4: it asked for conditions, provisos and related clauses, AND it dropped "short" ("Keep the answer short and in plain English" became "Keep the answer in plain English, and leave out clauses that do not bear on the question"). Testing option B with "Keep the answer short" restored separates the two effects: does the label gain stay while answers get shorter (42 → 74 words with option B)? Same 15 ids, labelled hidden.

**Possible future experiment (not now): the same completeness rule for the Labour prompt.** Labour has 23 "Partly correct" answers of 73 in the Stage 2 hand labels. The Labour prompt (`RULES`) and the Labour baseline stay unchanged until Ayush decides to run it.

---

## Stage 4: Agentic RAG in plain Python (≈35–45 h; rewritten 24 Dec 2026)

**Goal:** fix the misses that weights and splits could not fix, by letting the system notice a bad pile, rewrite the question into the law's words, and search again. Then prove whether it is worth its extra calls, time and risk.

**Targets** (all five are fast-search misses at depth 50: the gold is not even among the 50 reranker candidates):

| Row | Gold | Fast rank | What wins instead | Stage 3 outcome |
|---|---|---|---|---|
| Labour 83 | Section 4 (forced labour) | 59 | theft and misconduct sections | wrong refusal |
| Labour 94 | Section 66 (main employer) | 33 | definitions, licence sections | wrong refusal (Labour); harmful answer (All) |
| Labour 120 | Section 159 (forward to the competent body) | 38 | appeal and complaint sections | harmful answer |
| Constitution 7 | Article 35 (health) | 43 | Article 273 (state of emergency) | wrong refusal |
| Constitution 13 | Article 27 (information) | 111 | finance Articles | wrong refusal |

**Baselines:** Labour = the Stage 3 run (`answers_..._rrf_stage3`); Constitution = the option B run (`answers_..._rrf_constitution_complete`, now the default); Labour under All = `answers_..._rrf_labour_all_stage3`. Same model (`gemini-3.1-flash-lite`), same answer rules per filter.

**Steps**
- 4.1 Design on paper: state, steps, prompts, stopping rule, traces, diagram (below).
- 4.2 **Measure the trigger first.** Run the grader once on the saved Stage 3 piles (Labour 126 + Constitution 108 = 234 calls) and compute its precision and recall for "not enough" (truth: the gold section is missing from the pile; answerable questions). Compare with the free refusal signal (truth the same; signal: the saved answer is a clean refusal or mixed). Also report what each signal does on the not_in_act questions (every retry there costs calls and risks a new false answer). **Decision:** the trigger with the better recall for "not enough" at acceptable cost; a tie goes to the refusal signal (no extra calls).
- 4.3 **Rewrite, retrieval only first.** One rewrite per question (234 calls, cached), then a free retrieval check: does searching with the original + rewrite bring the gold into the 50 reranker candidates and the top 10? Predicts the gain before any answer run.
- 4.4 **Always-on rewrite** (old item 3.4): every question is rewritten, searched with original + rewrite, and answered (234 answer calls). This is the bar the agent must beat.
- 4.5 **The agent** (`src/agent.py`, plain loops; prompts in `prompting.py`; a trace per question; fake-LLM tests per step; a new answer mode in `eval_answers.py` so files, resuming, timeouts and the rules guard work as now). Built on a 20-question subset (the 5 targets, Constitution partial multis 35, 45, 50, 59, 6 not_in_act questions, 5 random), then one full run per decision.
- 4.6 **Comparison** with the baselines: pile, cited, wrong refusals, no-answer refusals, every changed answer hand-labelled (hidden relabel), LLM calls per question, latency p50 / p95, tokens, cost. Labour under All once at the end as a regression check.
- 4.7 **Decision** by the rule below.
- 4.8 Wrap-up: blind Labour Half A once (the MRV run), the blind Constitution weight check (rule fixed in Stage 3; needs the 37 blind questions labelled by reading the law first), README. **Weight check done 27 Dec: weight 2 not confirmed, back to 1 (log Step 45).**
- 4.9 **Skipped (Ayush, 26 Dec).** (Only if Ayush asks) LangGraph port of the decided version; download size stated first.

### Next experiment: the Labour answer prompt ("careful" rules) — planned 26 Dec 2026, rule fixed, not built (runs after the Stage 4 wrap-up)

**Why:** the hidden relabel (log Step 42) found answers that cite the right section but misread it: Labour 78 adds words the section does not say ("or their representative"; another version credited the Labour Office with a Department power), and Constitution 59 attaches a condition to the wrong noun (Article 133(2)). Most Labour answers are also "Partly correct" (23 of 73 at Stage 2): a condition, proviso or neighbouring sub-section is left out, the same gap the Constitution's option B fixed (2 → 8 of 15).

**One change, stated up front as ONE combined variant (Ayush, 26 Dec):** a new rule set `careful` for the Labour filter. The new rule 4 mixes accuracy ("say only what the section says"), completeness (provisos, related sub-sections) and drops "short"; it is tested as one variant on purpose. If it fails, it can be split into separate experiments later. Rule 4 ("Keep the answer short and in plain English.") is replaced by one new rule 4; rules 1, 2, 3 and 5 stay byte for byte. `RULES` stays frozen (sha256 test) and stays the default until the rule below says otherwise. Draft of the new rule 4 (final text fixed before the run):

> 4. Say only what the cited section says. Do not add people, offices, conditions or exceptions that it does not name, and keep each condition with the thing it applies to in the section. When you use a sub-section, also give its conditions, provisos ("Provided that ...") and exceptions, and its time limits, each with its citation. If another sub-section of the same section answers part of the question, include it too. Keep the answer in plain English, and leave out sub-sections that do not bear on the question.

**Baseline:** the Stage 3 Labour run (`answers_gemini-3.1-flash-lite_top10_rrf_stage3`, standard rules), unchanged and kept for comparison. Same model, same retrieval, same 126 questions.

**Run:** `python src/eval_answers.py 10 gemini-3.1-flash-lite rrf rules=careful tag=careful`: 126 calls (all new prompts, nothing cached).

**Labelled sample (fixed now, from the baseline only, before any new answer exists):** 16 questions = row 78 (the known Labour misreading) + 15 drawn with `random.Random(20261227)` from the 98 real answers of the baseline (answerable, not a clean refusal, not 78): **9, 14, 17, 31, 36, 38, 41, 46, 54, 65, 66, 103, 112, 113, 119**. Row 16 is not added: its Stage 3 answer is no longer the misreading it was at Stage 2.

**Hidden relabel:** both answers of the 16 questions (32), mixed in a fixed random order, run not shown (`label_faithfulness.py pairs`), labelled by Ayush.

**Decision rule (fixed 26 Dec 2026 by Ayush, before the run and before any careful answer exists):** `careful` becomes the Labour default only if ALL hold:
1. In the hidden relabel, the careful answers have **more Correct & supported** than the baseline answers.
2. **No careful answer is worse** than its baseline answer (LABEL_RANK) **and none is harmful.**
3. Automatic checks on all 126: cited not lower than 0.970; no-answer questions 25/25 refused; wrongly refused no more than the baseline's (83, 94).
Reported, without a threshold: answer words, output tokens, cost per 1,000 questions.

**Not in this experiment:** the Constitution. Row 59 came from the Constitution's own rules (option B), so a Labour change cannot fix it. If `careful` wins, its winning sentences are ported to the Constitution rules as a separate experiment later, with the same design (Ayush, 26 Dec).

**Fix 3: `careful` restated for the practice set — fixed 28 Dec 2026 (Ayush), before it is built.**
- *Change (one):* Labour filter only, flash-lite. Rule 4 of `RULES` ("Keep the answer short and in plain English.") is replaced by the draft above, now the final text, word for word: "4. Say only what the cited section says. Do not add people, offices, conditions or exceptions that it does not name, and keep each condition with the thing it applies to in the section. When you use a sub-section, also give its conditions, provisos ("Provided that ...") and exceptions, and its time limits, each with its citation. If another sub-section of the same section answers part of the question, include it too. Keep the answer in plain English, and leave out sub-sections that do not bear on the question." Rules 1, 2, 3 and 5 stay byte for byte; `RULES` stays the default.
- *Stage A, Labour Half A practice set (19 calls), baseline = the first run (`answers_half_a`).* `careful` passes only if ALL hold:
  - A1. In a hidden relabel of **every question where either run answered** (clean refusals by code), careful has **at least 2 more Correct & supported** than the baseline (2 of 11 today). Not +1: identical text got different labels in 2 of 3 cases in v1 (log Step 55).
  - A2. No answer worse (LABEL_RANK, and a harmful baseline must not move to a more severe harmful label: Unsupported claim < Wrong = Faithful but wrong), and **none newly harmful**.
  - A3. Wrong refusals **8 or fewer**, and gold cited **not below 0.351**.
- *Stage B (126 calls), only if A passes:* the rule fixed on 26 Dec above, as written (the 16-question hidden relabel; cited at least 0.970; 25 / 25 refused; wrongly refused no more than the baseline's).
- *Reported, not part of the rule:* answer words, output tokens, cost per 1,000 questions.

### Practice-set fixes — ranked 27 Dec 2026 (after the Constitution practice run); NOT built

**Where the 19 wrong refusals on the practice set come from** (Labour 8 + Constitution 11; gold sent with the current 10 sections):

| Gold sent | Labour Half A | Constitution | Total |
|---|---|---|---|
| All | – | A:7, A:18, D:23 | 3 |
| Part | B:2, C:6, D:11, D:21 | A:20, C:11, C:13, D:25, D:27 | 9 |
| None | B:11, B:14, C:1, C:2 | D:35, D:39, D:41 | 7 |

**Re-ranked fixes and order:**
1. **"Answer the part you can"** (rule set `partial`): reaches the **12 wrong refusals with some or all gold sent**. Rule 3 of both laws' answer prompts changes from "if the sections do not contain the answer, refuse" to: *"If the sections contain part of the answer, answer that part, then say in one sentence which part of the question the given sections do not cover. Only if the sections contain no part of the answer, reply with exactly this sentence: [the law's refusal sentence]. After that sentence you may say in one line what the nearest sections are about."* The refusal sentences, the other rules and the "All" filter stay unchanged. One variant for both laws, stated up front.
2. **Send 15 sections instead of 10**: 9 questions gain gold; 7 of them are known failures (Labour B:2, B:11, B:9 harmful, D:19 partly; Constitution C:13, D:25, D:35), 3 of which fix 1 may already turn into answers (B:2, C:13, D:25). Measured after fix 1, because more sections only help if the model then answers with a still-partial pile.
3. **Labour completeness prompt (`careful`)**: the 4 Labour answers that were partly correct with all gold sent (A:1, A:13, A:14, B:3). Its rule was fixed on the dev set (26 Dec); before it runs, its rule is restated for the practice set under the new protocol.

Not reached by any: the 7 refusals with no gold sent apart from those fix 2 lifts (Labour B:14, C:1, C:2; Constitution D:39, D:41) and the deep parts of the multi questions.

**Decision rule for fix 1 (`partial`), fixed 27 Dec 2026 before it is built** (one run each, cache off, plugged in; baselines: practice = `answers_half_a` and `answers_constitution_blind`; dev = `rrf_stage3` (Labour) and `rrf_constitution_weight1`):

*Stage A, practice set (56 calls).* `partial` passes Stage A only if ALL hold:
- A1. Wrong refusals on the 48 answerable practice questions fall from 19 to **15 or fewer**.
- A2. The 8 practice questions the Constitution does not answer are still all refused (8 / 8).
- A3. Every practice answer whose outcome or cited sections changed is hand-labelled in a hidden relabel (both versions mixed, run not shown; clean refusals by code). **No changed answer is worse** than its baseline (LABEL_RANK) and **no changed answer is harmful**.
If Stage A fails, stop: `partial` stays an optional rule set and the dev run is not made.

*Stage B, dev regression (234 calls: Labour 126, Constitution 108).* `partial` becomes the default for the Labour and Constitution filters only if ALL hold:
- B1. Refusals of questions the law does not answer: **25 / 25** (Labour) and **20 / 20** (Constitution).
- B2. Nothing that worked gets worse: no dev question that was answered with every gold cited in its baseline becomes refused or loses a gold citation. Allowed: at most 1 per law (the measured noise floor, about 1 outcome in 100), and that one is read by hand and must not be harmful.
- B3. Every dev answer that changed from a refusal to an answer is read by hand; none is harmful.
Reported either way, not part of the rule: words and output tokens per answer, cost per 1,000 questions, and the practice set's cited and gold-in-pile numbers.

If it passes: default changed with a frozen-text test (like option B), README gives practice before / after labelled as practice numbers next to the honest before-numbers. Then fix 2 gets its own rule, fixed before it is built.

**Fix 1 v2 (`partial2`) — rule fixed 27 Dec 2026 (Ayush), before v2 was built; v1 stays a fail.**
- *Change (one):* rule 3 of both laws' default prompts becomes: "Answer every part of the question that the sections [articles] answer, with citations. If some part of the question is not answered by the sections [articles], end with exactly this sentence: "The provided sections do not answer the rest of this question." Only if the sections [articles] contain no part of the answer, reply with exactly this sentence: [the law's refusal sentence]. After that sentence you may say in one line what the nearest sections [articles] are about." Nothing else changes.
- *Stage A (56 calls), same baselines as v1 (the first runs):* A1 wrong refusals on the 48 answerable practice questions 15 or fewer; A2 8 / 8 refused; **A3 (changed for v2): no changed answer is worse than its baseline (LABEL_RANK), and an answer whose baseline was harmful must not move to a more severe harmful label (Unsupported claim < Wrong = Faithful but wrong; e.g. Unsupported claim -> Wrong counts as worse); and no changed answer is harmful unless its baseline answer was harmful too.** Hidden relabel of every changed answer, as for v1.
- *Stage B (234 calls), only if A passes:* B1-B3 as for v1.
- *Reported, not part of the rule:* how often the fixed sentence appears (per law, baseline and v2), answer length, tokens, cost.
- *Why A3 changed:* v1 showed that answers harmful in the baseline (B:15, D:9) stay harmful whatever the rules, and a fix that leaves them as they are has not made them worse; a move to a more severe harmful label still counts as worse.

**Fix 2 (`top15`): send 15 sections instead of 10 — rule fixed 27 Dec 2026, before it is built.**
- *Change (one):* the Labour and Constitution filters send the top **15** different sections to Gemini instead of 10. Same ranking (bge-small + bge-reranker-base, RRF, 50 candidates), same rules (Labour `standard`, Constitution `complete`), same model, cache off. The "All" filter is not part of this experiment.
- *Free facts known before building (retrieval only, no answers):* the first 10 sections are identical to the first runs on 56 of 56 practice questions; 9 answerable questions gain gold (Labour B:2, B:9, B:11, B:12, D:19; Constitution A:12, C:13, D:25, D:35), 5 of them wrong refusals; prompts grow by about 44% (Labour 2,554 -> 3,688 words, Constitution 3,104 -> 4,431).
- *Stage A, practice set (56 calls), baselines = the first runs.* `top15` passes Stage A only if ALL hold:
  - A1 (gain). Among the 48 answerable questions, **(questions citing more gold groups than their baseline answer) minus (questions citing fewer) is at least 3**, and wrong refusals do **not rise above 19**.
  - A2. The 8 questions the Constitution does not answer are still all refused (8 / 8).
  - A3. Hidden relabel of every changed answer (outcome or cited sections changed), as for `partial2`: no changed answer worse (LABEL_RANK, and a harmful baseline must not move to a more severe harmful label: Unsupported claim < Wrong = Faithful but wrong), and no changed answer harmful unless its baseline was harmful too.
  - A4 (cost). Average input tokens per question at most **1.6 x** the baseline run, in each law.
- *Why A1 is not "wrong refusals 15 or fewer" as for fix 1:* fix 1 aimed at refusals; fix 2 aims at missing gold, which shows up as more gold cited (a refusal becoming an answer, or a partly correct answer becoming complete). Its reach is 9 questions, only 5 of them refusals, so "15 or fewer" would demand 4 of those 5. A net gain of 3 questions is above the noise floor (about 1 outcome in 100) and still demands a third of the reach.
- *Stage B, dev regression (234 calls: Labour 126, Constitution 108), only if A passes; baselines `rrf_stage3` (Labour) and `rrf_constitution_weight1` (Constitution), both top 10:* B1-B3 as for fix 1 (refusals 25 / 25 and 20 / 20; nothing that worked gets worse, at most 1 per law read by hand and not harmful; every refusal -> answer read by hand, none harmful).
- *If it passes:* the number of sections becomes per filter (Labour 15, Constitution 15, All 10) with a test, like `RERANK_WEIGHT`; the All filter stays at 10 until measured on its own. README gives practice before / after as practice numbers.
- *Reported, not part of the rule:* prompt words, input and output tokens, cost per 1,000 questions, latency p50 / p95, practice gold in pile and cited.

**Model experiment (`gemini-3.8-flash`) — rule fixed 27 Dec 2026 (Ayush), before it is built.**
- *Why:* fix 1 v1, v2 and fix 2 all failed, and 12 of the 19 wrong refusals had some or all gold sent; more gold (fix 2) did not help. The weak point looks like the model's reading (log Step 59).
- *Change (one):* the model, `gemini-3.1-flash-lite` -> `gemini-3.8-flash` (Google's pricing page: "Our most intelligent Flash model", free tier available). Same retrieval, 10 sections, default rules (Labour `standard`, Constitution `complete`), cache off. Thinking left at the model's default; thinking tokens recorded and billed as output.
- *Price (pricing page, 27 Dec 2026):* $0.75 input / $3.75 output per 1M tokens through 31 Dec 2026, **$1.50 / $7.50 from 1 Jan 2027** (used for the rule). Estimated from measured tokens: about $5.4-7.6 per 1,000 questions before thinking, about 6 x flash-lite. Free-tier requests per day: shown only in Google AI Studio; Ayush's figure not yet recorded.
- *Stage A, practice set (56 calls), baselines = the first runs.* Passes only if ALL hold:
  - A1. Wrong refusals on the 48 answerable practice questions fall from 19 to **15 or fewer**.
  - A2. The 8 practice questions the Constitution does not answer are still all refused (8 / 8).
  - A3. Hidden relabel of every changed answer (here: every question where at least one of the two runs answered, since nearly every text changes with a new model; clean refusals labelled by code): no answer worse (LABEL_RANK, and a harmful baseline must not move to a more severe harmful label: Unsupported claim < Wrong = Faithful but wrong), and none newly harmful.
  - A4. In the same relabel, the new model has **at least 3 more Correct & supported** answers than the baseline.
  - A5. Cost **$10 or less per 1,000 questions** (2027 prices, thinking included) and **p50 latency 6 s or less** (retrieval + Gemini, waits left out) on the practice run.
- *Stage B, dev regression (234 calls), only if A passes; baselines `rrf_stage3` (Labour) and `rrf_constitution_weight1`:* B1-B3 as for fix 1.
- *If it passes:* the model becomes the default and the two dev runs become the new baselines. This breaks the "same model for every experiment" rule on purpose, once, and is logged as such; every later experiment uses the new model.
- *If it fails:* flash-lite stays; next is fix 3 (Labour `careful`, restated for the practice set).

**Model experiment, low-thinking variant (`gemini-3.8-flash-low`) — rule fixed 28 Dec 2026 (Ayush), before it is built. A SECOND change (model + thinking setting), labelled as such.**
- *Why:* the default-thinking run stalled at 3 of 19 (server overload), and its thinking (about 820 tokens per answer) would cost about $12.6-13.9 per 1,000 questions, above A5's $10 (log Step 61). The default-thinking run is **left unfinished** (3 of 19 Labour, 0 of 37 Constitution) and gives no result.
- *Change:* `gemini-3.8-flash` with its thinking set to the lowest setting Google's docs give for this model (checked in the docs, not guessed). Everything else as the default-thinking variant: retrieval, 10 sections, default rules, cache off. Own answer files.
- *Rule:* judged on its own, against the same flash-lite first runs, with **exactly A1-A5 of the model experiment** (wrong refusals 15 or fewer; 8 / 8; hidden relabel of every question where either run answered, none worse, none newly harmful; at least 3 more Correct & supported; at most $10 per 1,000 at 2027 prices and p50 at most 6 s). Stage B (234 calls) only if A passes. A pass of one variant says nothing about the other.
- *Reported, not part of the rule:* average thinking tokens, and how many calls hit a timeout or a 503.
- *Stop condition (Ayush; made exact 28 Dec 2026):* **one failed day is enough** (the default-thinking run already failed on two days). A day fails when the runner gives up on its own (the 6th timeout in a row on one question, or its 503 waits run out) before both practice sets are finished. Then stop: no second day, and log that **3.8 Flash is not usable on our free tier for now**; then go to fix 3 (Labour `careful`, restated for the practice set) on flash-lite.

### Retrieval experiments on the practice set (R1, R2) — rules fixed 28 Dec 2026 (Ayush), before running; Stage 8 on hold until they are done

**Why:** on real wording the gap is gold in pile (Labour 0.50, Constitution 0.736; dev about 0.95-0.97), and four answer-side fixes failed (log Step 66). Stage 4 judged the rewrite on dev questions, where the pile was already 0.97, so it never got a fair test on real wording. Both experiments target real users' phrasing. Same model (flash-lite), same rules, 10 sections. The practice questions are never shown to any generation step except R1's rewrite of that same question.

**Pile** = gold groups found in the 10 sections sent, averaged over the answerable questions (the "Gold in pile" of every practice table). Baselines: the first runs (Labour 0.500, Constitution 0.736; reproduced exactly by retrieval alone). Dev pile = the same measure on the dev sets (Labour 126, Constitution 108), question alone vs with the change, computed in the same check.

**R1: query rewrite** (Stage 4's `REWRITE_RULES`, unchanged; the rewrite sees only the question). The question and its rewrite are each searched and fused (RRF), as in `rewrite` / `rewrite_live`.
- *Stage 1, retrieval only (56 rewrite calls; the check is free).* Passes only if ALL hold:
  - R1.1 Labour practice pile **0.500 -> at least 0.60**, and Constitution **0.736 -> at least 0.80**.
  - R1.2 Dev pile does **not drop by more than 0.02** in either law (saved dev rewrites, `eval/rewrites_<act>.json`, made with the same rules).
  - Reported: questions gaining / losing gold, rank changes, new sections in the top 10 for the 8 not-in-the-law questions, tokens and cost of the rewrite call, rewrite call latency (p50 / p95, waits left out).
  - If it fails: stop, no answer run.
- *Stage 2, practice answers (only if Stage 1 passes; `rewrite_live`, 56 x 2 = 112 calls).* Fresh rewrites, so this is a second sample of the stochastic rewrite step (log Step 44). Passes only if ALL hold:
  - R1.A0 The answer run's own pile still meets R1.1's thresholds.
  - R1.A1 Net gain: (questions citing more gold) minus (questions citing fewer) at least 3, and wrong refusals not above 19.
  - R1.A2 The 8 not-in-the-law questions still all refused.
  - R1.A3 Hidden relabel of every changed answer (outcome or cited sections): none worse (incl. a more severe harmful label), none newly harmful (the `partial2` A3).
  - R1.A4 Cost at most $2 per 1,000 questions and p50 at most 6 s end to end (both calls, waits left out).
- *Stage 2 changed 29 Dec 2026 by Ayush, before the run (Stage 1 PASSED: Labour 0.500 -> 0.637, Constitution 0.736 -> 0.853, no losses, dev up):* the answers **reuse the saved Stage 1 rewrites** (mode `rewrite`), so they use exactly the searches measured and no rewrite call is repeated: **56 answer calls** instead of 112. Consequences, recorded on purpose: R1.A0 is met by construction (same rewrites, same piles), so Stage 2 is **no longer a second sample** of the rewrite step (the Step 44 risk); that check moves to Stage 3. R1.A4 adds, per question, the Stage 1 rewrite call (its tokens, and its time without waits) to the answer call. A1-A3 unchanged, including all 8 not-in-the-law questions refused (A2).
- *Stage 3, dev regression (only if Stage 2 passes; `rewrite_live` on dev, 2 x 234 = 468 calls, spread over days):* fresh rewrites, so it is also the second sample of the rewrite step; B1-B3 as for fix 1 (25 / 25 and 20 / 20 refused; nothing that worked gets worse, at most 1 per law read by hand and not harmful; every refusal -> answer read by hand, none harmful). Only then can it become the default.

**R2: generated questions (doc2query).** For each section / article / schedule entry, flash-lite writes 3-5 plain-language questions a normal person might ask, **from the law text only** (no blind, practice or dev question is ever in the prompt, not even as an example). Each generated question becomes an extra search entry pointing to its section (a separate index file; the existing pieces and their embeddings are unchanged; a setting switches the extra entries on). One-time cost: about one call per unit (about 500 units for the two laws), spread over days inside the daily limit; the generation prompt and its frozen-text test are committed before any call.
- *Stage 1, retrieval only (no answer calls):* the same R1.1 and R1.2 thresholds (Labour at least 0.60, Constitution at least 0.80; dev pile not dropping more than 0.02), and the same reported items, plus index size and search time with the extra entries. If it fails: stop.
- *Stage 2 (only if Stage 1 passes; 56 answer calls):* R2.A0-A3 as R1.A0-A3; R2.A4 p50 at most 6 s (no extra call per question).
- *Stage 3:* dev regression as for R1 (234 calls).
- *Risk to watch:* the dev questions were also written from the law text, so generated questions may help the dev set more than real wording; the practice set is the judge.

**Order:** R1 Stage 1 first (already built in Stage 4). R2 is built only after R1's Stage 1 result is known, and each is judged on its own against the same baselines.

### Stronger model + saved R1 rewrites (`gemini-3.5-flash-lite`) — rule fixed 29 Dec 2026 (Ayush), before it is built. TWO changes (model + saved R1 rewrites), labelled as such.

- *Why:* R1 Stage 2 showed that search now works on real wording but flash-lite misreads the sections it is given (log Step 69). A free check found which stronger models work on our free tier (log Step 70). `gemini-3.5-flash-lite` was chosen over `gemini-3-flash-preview` because it is stable (a preview called "legacy" is a bad base for Stage 8), and it thinks at "minimal" by default like our current model, so the test isolates reading ability.
- *Change:* the model, `gemini-3.1-flash-lite` -> `gemini-3.5-flash-lite`, AND the search uses the saved R1 Stage 1 rewrites (mode `rewrite`, `eval/blind/rewrites_*.json`). Everything else is the same: 10 sections, default rules (Labour `standard`, Constitution `complete`), the model's default thinking (minimal), cache off. Own answer files.
- *Price (pricing page, read 29 Dec 2026):* $0.30 input / $2.50 output per 1M tokens (output includes thinking), no dated change listed; free tier "Used to improve our products: Yes". Free-tier requests per day: shown only in Google AI Studio; Ayush's figure not yet recorded.
- *Stage A, practice set (56 calls), baselines = the flash-lite first runs.* Passes only if ALL hold:
  - A0. The piles are exactly R1's (Labour 0.637, Constitution 0.853): the dry check must show 56 of 56 prompts identical to the R1 answer run before any call.
  - A1-A5 exactly as the model experiment: A1 wrong refusals 15 or fewer; A2 8 / 8 refused; A3 hidden relabel of every question where either run answered, none worse (incl. a more severe harmful label), none newly harmful; A4 at least 3 more Correct & supported; A5 cost at most $10 per 1,000 questions (thinking and the saved rewrite call included) and p50 at most 6 s (retrieval + Gemini + the rewrite call, waits left out).
  - Reported, not judged: the same counts against R1's flash-lite rewrite answers (how much is the model alone), average thinking tokens, timeouts and 503s.
- *Stop condition:* one failed day (the runner gives up on timeouts or 503s before both practice sets are done) -> stop, log the model as not usable on our free tier.
- *Stage B, dev regression (234 calls), only if A passes;* B1-B3 as for fix 1.
- *If it passes:* the model and the rewrite become the default after Stage B; flash-lite (3.1) stays documented as the fallback in the Stage 8 plan.
- *If it fails (Ayush):* `gemini-3-flash-preview` is tried once, as a learning check only (same rule, it cannot become the default), and then Stage 8 goes ahead regardless, with flash-lite and no rewrite.

### v2 fix 2: "combine sections" rule (`combine`) — rule fixed 30 Dec 2026 (Ayush), before it is built

- *Why:* some answers need two or more sections read together (an example outside every test set: the minimum age to be Prime Minister needs Article 76(2), the PM is a member of the House of Representatives, plus Article 87(1)(b), a member must be 25). Today the model refuses when no single section states the answer; in the final test, 3 of the 8 refusals had every needed section sent (log Step 75).
- *Change (one):* rule 3 only, in the Labour rules (`RULES`) and the Constitution default (`RULES_CONSTITUTION_COMPLETE`); every other rule byte for byte the same. The new rule 3: if the answer follows from reading two or more of the given sections together, answer it, give each step with its own citation, and say in plain words how the steps connect; join only steps the sections state, never add a missing step; if the sections do not contain the answer even when read together, the same exact refusal sentence as today. The wording is written once, before any answer with it is seen, and is not changed after Stage A. A Both-laws version (`RULES_ALL` with the same rule 3) exists only for the reported example below.
- *Stage A, practice set (56 calls: 19 Labour Half A + 37 Constitution), baselines = the first runs.* Passes only if ALL hold:
  - A1. Wrong refusals on the 48 answerable practice questions **fall by at least 2**: 19 -> **17 or fewer** (gain requirement added 30 Dec 2026 by Ayush, before any run; it replaces "not up", which it includes).
  - A2. The 8 questions the law does not answer are **still all refused** (8 / 8).
  - A3. Hidden relabel of every changed answer (outcome or cited sections changed; clean refusals labelled by code): **none worse** (LABEL_RANK, and a harmful baseline must not move to a more severe harmful label), and **none newly harmful**.
  - A4. In the same relabel, `combine` has **at least 2 more Correct & supported** answers than the baseline (gain requirement added 30 Dec 2026 by Ayush, before any run).
  - Reported, not judged: wrong refusals by law, gold cited, Correct & supported among the relabelled, answer words and tokens.
- *Stage B, dev regression (234 calls: Labour 126, Constitution 108), only if A passes; baselines `rrf_stage3` (Labour) and `rrf_constitution_weight1` (Constitution, `complete` rules):* B1-B3 as for fix 1 (refusals 25 / 25 and 20 / 20; nothing that worked gets worse, at most 1 per law, read by hand and not harmful; every refusal -> answer read by hand, none harmful).
- *Reported example, never part of the decision and never used to tune:* the Prime Minister age question, under the Constitution filter and the Both-laws filter, with today's rules and with `combine` (4 calls).
- *If both stages pass:* `combine` becomes the v2 default for the Labour and Constitution filters, with a frozen-text test. The Both-laws filter keeps its rules until it is measured on its own. Half B is never used again for v2 decisions.
- *Calls:* Stage A 56 + example 4 = 60; Stage B 234 (only if A passes).

### Question kinds — proposed 27 Dec 2026; part (1) approved and built the same day, part (2) NOT approved, NOT built

**Why:** labelling the blind Constitution questions showed many real questions are opinions, personal situations, or about other countries' laws (log Step 46). Today the system can only answer or refuse, and the dev sets hardly contain such questions.

**Decided (Ayush, 27 Dec):** kinds = general, personal, opinion, foreign, practical (forms, fees, offices), other. Column added before Half A is labelled; the 37 Constitution labels get kinds in a kind-only pass (`python src/label_blind.py kinds`: type, gold, answer and note locked). Built: `kind` command, kind required by `check_labels` and to finish a row, per-kind tables in `blind_half_a.py` and `blind_weight_check.py` (the latter decides nothing now; it only adds the per-kind table). Log Step 47.

**(1) A `kind` column in the blind labels.** One value per question, decided by reading the question only (like `type`, never with the system):

| kind | Meaning | Example shape |
|---|---|---|
| `general` | what the law says, in general | "Can the police hold someone without telling them why?" |
| `personal` | the user's own case; the outcome depends on facts the law cannot know | "My boss did X to me, can I ...?" |
| `opinion` | asks for a judgement or a view | "Is this rule fair?", "Should Nepal ...?" |
| `foreign` | about another country's law, or a comparison | "Is it the same in India?" |
| `other` | none of these | |

`kind` is separate from `type` (single / multi / not_in_act): a personal question can be single, an opinion is usually not_in_act. Cost: one more command in `label_blind.py` (`kind personal`), one more check in `check_labels`, and every blind summary also printed per kind (Recall@10, cited, refusals). Best done **before Ayush labels Half A**, so Half A and the 37 Constitution questions are labelled in one pass and Half A's single run can already be broken down by kind.

**(2) Ainbodh answers each kind in its own way.** Recommended design: **inside the existing answer call**, not a separate classifier call, because a second call doubles the Gemini calls and the hanging-call risk (Step 44), and a keyword classifier would be brittle on real wording.
- The answer prompt gets one new block: decide the kind, then answer in that shape. Rules use fixed sentences, so code and tests can recognise them, like the refusal sentences:
  - `general`: as today.
  - `personal`: give the general rule with citations, then a fixed caveat: "Whether this applies to you depends on facts the law cannot check; for your own case, ask a lawyer or the relevant office."
  - `foreign`: a fixed sentence "Ainbodh covers only Nepal's laws; it cannot say what another country's law says.", followed by what Nepal's law says if the sections answer that part.
  - `opinion`: a polite fixed sentence "Ainbodh does not give opinions on whether the law is good or fair.", followed by what the law says on the topic if the sections answer it, else the refusal sentence.
- `metrics`: new detectors for the three sentences; the caveat is not a refusal, the opinion line alone is a refusal-like answer; citation checks unchanged.
- Web app: `/ask` returns `kind`; the page shows a caveat note (personal), a "Nepal only" note (foreign), the calm refusal card (opinion).

**Evaluated as an experiment, like `careful`:** a new rule set (`kinds`), default unchanged until it passes. Needs dev questions of each kind (written by reading the law and imagining users, never from `eval/blind/`), a rule fixed before the run (e.g. kind recognised on most dev questions of each kind; Labour and Constitution cited and refusals not worse; hidden relabel: no answer worse, none harmful), and it runs **after** the `careful` experiment, so each change is measured alone (both touch the answer rules).

**Open for Ayush:** approve the kind list (merge `other` into `general`? add `practical`: forms, fees, offices, which the Acts rarely cover?); whether to add the column before labelling Half A.

**Decision rule (fixed 24 Dec 2026, before any agent run; Ayush).** The agent becomes the default only if ALL of these hold on the full dev sets, against the baselines above:
1. It fixes **at least 3 of the 5 targets** (the gold is found and the answer is no longer a wrong refusal or a harmful answer).
2. No-answer questions stay refused: **25 / 25** (Labour) and **20 / 20** (Constitution).
3. **No previously correct answer gets worse.** Every answer whose text changes from the baseline is hand-labelled with the hidden relabel (both versions mixed, run not shown). The agent fails if ANY of them got worse (a lower label than its baseline answer) or harmful.
4. Cited is **not lower** than the baseline.
5. Labour **p95 under 10 s** end to end.
6. It is **at least as good as always-on rewrite** (4.4) on 1–4, with **fewer LLM calls** per question.

Otherwise the agent stays an optional "deep" mode, and the README says the simple pipeline was as good and cheaper.

### 4.1 Design

**State** (one plain dict per question, saved as the trace):

```
question, act_filter
queries:  [original, rewrite 1, rewrite 2]      # at most 2 rewrites
steps:    [{"step": "search" | "grade" | "rewrite" | "answer",
            "query", "pile" (10 keys), "grade" (JSON), "seconds", "input_tokens", "output_tokens"}]
llm_calls, retries, stopped_because: "enough" | "answered" | "max retries" | "error"
```

**Diagram** (trigger = R refusal, or G grader; 4.2 decides which):

```
 question
    |
    v
 SEARCH(queries) ------------------------------------------------+
    |   each query: fast search -> top 50 pieces -> reranker      |
    |   -> RRF (as now); several queries: RRF of their lists      |
    v                                                             |
 CHECK  -- R: ANSWER first; check = "is it a refusal?"            |
        -- G: GRADE the 10 sections: {"enough", "missing",        |
              "legal_terms"} (1 call)                             |
    |                                                             |
    +-- enough / answered ----------------------> ANSWER -> done  |
    |                                                             |
    +-- not enough and retries < 2                                |
          |                                                       |
          v                                                       |
        REWRITE (1 call): the question in the law's words,        |
        using the grader's hints (G) or the refusal's             |
        "nearest sections" line (R); add to queries --------------+
    |
    +-- not enough and retries = 2 -------------> ANSWER with the last pile
                                                 (the answer rules still refuse if needed)
```

**Search with several queries.** Each query runs the current search (fast search over all pieces, top 50 pieces to the reranker, RRF with the filter's weight). The lists of the original and each rewrite are fused with RRF again (k = 60, equal weights), so a good first hit stays even when the rewrite drifts. The reranker scores each query's candidates against that query.

**Prompts** (new, in `prompting.py`; the answer rules per filter are NOT changed):
- **Grader:** gets the question and the 10 sections (the same text the answer prompt sends). Returns JSON only: `{"enough": true|false, "missing": "what rule would be needed, in one line", "legal_terms": ["...", "..."]}`. "enough" means the sections contain the rule that decides the question, not just related rules (aimed at 120 and 94 under All). Unreadable JSON counts as `enough: true` (falls back to the baseline) and is recorded.
- **Rewrite:** gets the question, the queries already tried, and the hints (grader's `missing` / `legal_terms`, or the refusal's "nearest sections" line). Returns JSON `{"query": "..."}`: the same question in the words a Nepali law would use. Rules: do not answer, do not add facts the user did not give, do not name section or article numbers (they would be guesses).

**Stopping:** at most 2 rewrites (3 searches). Worst case per question: R = 3 answers + 2 rewrites = 5 calls; G = 3 grades + 2 rewrites + 1 answer = 6 calls. Typical (no retry): R = 1 call, G = 2 calls.

**Latency per retry:** about 3 s (one rewrite ≈ 1 s, one search ≈ 1.5 s, one grade or answer ≈ 1.5 s). Two retries on the slow tail could break the 10 s p95 target: measured in 4.6.

**Failure handling:** a Gemini error inside the loop (timeout, 429) stops the question like today (`eval_answers.py` resumes). A rewrite that repeats an earlier query ends the loop (no new information).

**Files:** `src/agent.py` (the loop), `src/grade_piles.py` (4.2: grade saved piles and compare signals), new prompts in `src/prompting.py`, new answer modes `rewrite` and `agent` in `src/eval_answers.py` / `src/pipeline.py`, tests in `tests/test_agent.py`.

**Deliverables:** grader report (4.2), rewrite retrieval check (4.3), always-on rewrite run (4.4), `agent.py` with traces (4.5), comparison table and decision (4.6–4.7).
**Exit:** decision made with numbers by the fixed rule; MRV wrap-up done (4.8).
**4.C Learning checkpoint.** This is also a natural point to pause for other projects if needed.

---

## Stage 5: Multi-Act foundation (≈12–18 h)

**Goal:** make the pipeline work for any Act, with the Labour Act results unchanged.

**Steps**
- 5.1 Propose (for approval) a per-Act data layout and settings: unit name (Section or Article), structure (Chapters, Parts, Schedules), file names. Make the offline scripts take an Act id.
- 5.2 Regression: rebuilding the Labour Act with the general scripts gives identical sections, pieces and embeddings.
- 5.3 Citations with Act names, e.g. `[Labour Act 2074, Section 42]` and `[Constitution, Article 17]`. Update the prompt rules, the citation regex + tests, and the gold format in the golden set (`labour:42;constitution:17`). Re-run Labour; numbers must hold within noise.
- 5.4 Write down the routing plan for Stage 7: (a) one global index over all Acts as baseline, versus (b) a router that picks the Act(s) or "none" and filters.

**Exit:** the Labour Act is rebuilt identically, Act-named citations are measured, and the layout is approved.
**5.C Learning checkpoint.**

---

## Stage 6: Constitution (≈40–55 h), the heart of the project

**Goal:** accurate retrieval and **exact quoting** of the Constitution.

**Steps**
- 6.1 Source check: the file is the 2015 unofficial translation. Find out which amendments came later and whether an amended English text exists. Record this in `sources.csv` and decide (update the source, or state the gap clearly in answers and the README).
- 6.2 Extract and clean: running headers ("Constitution of Nepal 2015, Unofficial English Translation"), page numbers "- 7 -", "Explanation:" blocks.
- 6.3 Split by Article with the expected-next-number rule. Gap check: the Preamble, every Article (308 expected; verify against the text), the Parts, and the Schedules handled separately.
- 6.4 Pieces by clause, with labels like `Constitution | Part 3 Fundamental Rights | Article 17: Right to freedom | Clause (2)`. Token audit.
- 6.5 Golden set: 50–60 Constitution questions (rights, structure, procedures, everyday situations, "quote Article X", not_in_constitution, and a few that overlap with the Labour Act).
- 6.6 Direct-reference lookup: "Article 17(2)" or "Section 42" goes straight to the text with a deterministic regex route. New metric: **quote fidelity** (the quoted text is a verbatim substring of the source).
- 6.7 Run the full scoreboard per Act and combined. Labour numbers must not drop beyond noise (cross-Act interference). Re-test BM25 here.
- 6.8 Extend the blind-set brief if needed (the Constitution was in the first brief).

**Exit:** gap check clean; Constitution scoreboard with faithfulness and quote fidelity; Labour unchanged.
**6.C Learning checkpoint.**

---

## Stage 7: Consumer Protection → Privacy (≈25–35 h, one Act at a time)

**For each Act:**
- Clean and split, gap check, pieces + token audit.
- 15–25 golden questions.
- Send a blind brief for this Act.
- Scoreboard; earlier Acts must not drop.

**After Privacy (4 Acts live):** routing experiment, (a) global index versus (b) router.
- New metric: **Act accuracy**, meaning the right Act(s) were chosen.
- Overlap questions (privacy is in both Constitution Article 28 and the Privacy Act) are gold multi-Act cases.
- **Decision:** use the router only if it improves quality or latency beyond noise without losing overlap questions.

**Exit:** all 4 must-have Acts live, routing decision made with numbers, all per-Act scoreboards within targets.
**7.C Learning checkpoint** (one, after both Acts; a short mini-checkpoint after Consumer Protection).

---

## Stage 8: API, Docker, CI, load test, deploy (≈35–45 h)

> **ON HOLD (30 Dec 2026, Ayush's decision): no deployment for now.** The web app runs locally only. Nothing in this stage is built until Ayush resumes it. Kept for then: the host comparison (log of 29 Dec rows: Oracle and HF PRO need a card; Azure for Students B2als v2 about $24 / month, so $100 lasts about 4 months), the hang handling and limits plan, 8.8 collection (off at launch), and the free daily Gemini limit for gemini-3.1-flash-lite, which is still to be recorded.

**Steps**
- 8.1 FastAPI (small install): `POST /ask` returns answer, citations, section texts, timings and refusal flag; also `GET /search` and `GET /health`. Input limits, timeouts, a clear error on Gemini quota, no logging of the user's text beyond what we need. Tests with TestClient and a fake LLM.
- 8.2 A minimal web page or Gradio front end (Nice).
- 8.3 Dockerfile. **Size warning:** Docker Desktop is a large download (around 1 GB or more). Option: skip local Docker and let Hugging Face build the image remotely.
- 8.4 GitHub Actions CI: `pytest` + a linter on every push. No models, no API key.
- 8.5 Load test with `locust` (≈20 MB). Retrieval-only and fake-LLM endpoints for throughput and p95; a small real-Gemini test inside the free limits.
- 8.6 Deploy to **Hugging Face Spaces (Docker)**. Its free CPU tier has enough RAM for torch + bge-small + bge-reranker-base. Render's free tier (512 MB) does not. The Gemini key is stored as a Space secret. Measure cold start.
- 8.7 Prompt-injection check: a few attack questions ("ignore your rules…") in the test set.
- **Deployment risk: hanging Gemini calls (added 26 Dec 2026).** Some calls never answer until the time limit. Measured: Stage 3 runs 17 of 288 calls over 30 s (5.9%); the live rewrite run 11 of 252 calls (4.4%) took 115 s or more, i.e. hit the 120 s eval limit at least once, and they alone set its p95 (125 s). In the web app (30 s limit, one quick retry, then 504) about 1 question in 20 could wait 30–60 s or fail. Before deploying: measure the rate on the deployment server, show a clear "taking longer than usual" message and a retry button, report p95 both with and without hung calls, and consider a shorter first timeout with an immediate retry (a hung call is usually not slow, just stuck).

- **8.8 Opt-in data collection, step 1 only (added 27 Dec 2026, Ayush; NOT built). No user accounts.**
  - *Page:* a checkbox under the question box, **unticked by default**: "Help improve Ainbodh: save my question and answer (no name or contact details are kept)." 👍 / 👎 buttons under each answer.
  - *What is saved, and only when the box is ticked:* question, Act filter, answer, citations, 👍 / 👎, date. **No IP address, no session or device identifier**, no time finer than the date. With the box unticked nothing is written (the 👍 / 👎 buttons then save nothing either).
  - *Before saving:* phone numbers and email addresses are removed from the question automatically (pattern match, replaced by a placeholder such as `[phone]` / `[email]`), with tests on made-up numbers in Nepali and international formats.
  - *Honest wording:* replace the current "never logged or saved" text (README "Questions are never logged or saved", `src/api.py` privacy comment, `frontend/src/App.tsx` comment) with a privacy note that says exactly what is kept, when, for how long, and that questions are sent to Google's Gemini API to make the answer. A short **Privacy** section in the README.
  - *Storage:* never in the git repo (and never in the Docker image). Where (e.g. a private Hugging Face dataset, a small hosted database) is decided in this stage, together with who can read it and how an entry is deleted. **Retention: 12 months**, then deleted automatically.
  - *Gemini tier (added 27 Dec 2026):* on the free tier Google states "Content used to improve our products"; on the paid tier it is not. So either the privacy note says that questions are sent to Google and may be used by Google to improve its products, or the deployed app (at least while collection is on) uses a paid tier.
  - *Before launching collection:* read what **Nepal's Individual Privacy Act, 2075 (2018)** requires (consent, purpose, retention, cross-border storage) from the Act itself, not from memory, and adjust the design. Also check what the Gemini API terms allow for the tier in use.
  - *Use:* collected questions become a **new practice set**, labelled by Ayush in samples (read the law, never the system, as for the blind sets). They **never replace the sealed Half B** final test.
  - *Later, not now:* user accounts and chat history.

- **Stage 8 plan (28 Dec 2026, Ayush; ON HOLD until R1 and R2 are done):**
  - *Hosting:* check free hosts first (e.g. Oracle Cloud's free tier) and compare them with Hugging Face PRO ($9 / month). Finding of 28 Dec: Hugging Face now needs a paid plan to create Docker Spaces ("Gradio and Docker Spaces run on compute and require a paid plan to create"); its free CPU Basic hardware (2 vCPU, 16 GB RAM, 50 GB disk that is NOT persistent) sleeps after 48 hours without visits. Compare RAM (torch + two models need several GB), cold start, sleep, persistence, secrets and setup effort; measure, do not assume. Render free (512 MB) stays ruled out.
  - *Gemini:* launch on the **free tier**; the privacy note says questions are sent to Google and, on the free tier, may be used by Google to improve its products.
  - *Hang risk:* a shorter first try (about 15 s) with one immediate retry, then a friendly 504; the page shows "Taking longer than usual" after about 8 s with a Retry button; measure the hang rate, p50 and p95 (with and without hung calls) on the host against the 10 s target.
  - *Limits:* keep the whole-app daily cap (below the AI Studio daily limit) and the 500-character cap; add a small per-visitor limit counted in memory only, never saved.
  - *Query rewrite in the live app (noted 29 Dec 2026, only if R1 becomes the default):* the rewrite call gets its own short timeout; on a timeout or any error the app searches with the original question alone and still answers (never a failed request because of the rewrite).
  - *8.8 collection:* built but **switched off at launch** by a setting; switched on only after the Privacy Act, 2075 is read, storage outside the host is chosen (it must survive restarts) and Ayush approves.
  - *Order:* host comparison and choice -> Dockerfile and secrets -> hang handling and limits (tests) -> deploy with collection off -> measure cold start, latency and hangs -> CI -> prompt-injection checks -> Privacy Act reading -> collection on (Ayush) -> 8.C.

**Latency target (set 23 Dec 2026):** p95 **under 10 s end to end** (retrieval + Gemini), measured on the deployment hardware, from fresh calls only.
**Exit:** public URL works; CI green; load-test numbers recorded; p95 measured against the target.
**Decision:** if p95 on the deployment hardware is 10 s or more, try (as measured experiments, one at a time) a lower rerank depth (20/30/40 candidate pieces: recall checked for free first; note the rescued sections were at piece ranks 16, 20 and 32), then a smaller or quantised reranker. Keep the cheapest setup that adds no harmful answers and meets the target.
**8.C Learning checkpoint.**

---

## Stage 9: Final honest evaluation, README, resume (≈25–35 h)

**Steps**
- 9.1 Freeze the system (git tag). Label the blind questions by reading the law. The system is **never** run on them before this step.
- 9.2 Run the blind set **once**. Report dev numbers and blind numbers side by side.
- 9.3 Error analysis: put every blind failure in a bucket (retrieval miss, routing miss, grader mistake, unfaithful generation, wrong refusal, label error), with counts and 3–5 worked examples.
- 9.4 README: problem, architecture diagram, how to run, results tables (retrieval, end to end, cost/latency, agent vs pipeline), error analysis, limitations (unofficial translations, amendments, not legal advice), demo link.
- 9.5 Resume bullets written **only** from the final measured numbers.

**FINAL RESULTS, Labour Half B (headline; scored 30 Dec 2026 exactly as fixed; nothing tuned afterwards; log Step 75):** gold in pile 0.598, gold cited 0.309, MRR 0.540; wrongly refused 7 of 17 automatic (8 of 17 hand: B:7 is a mixed answer); not in the law refused 2 of 2; hand labels: Correct & supported 4 of 9 answered, partly correct 4, harmful 1 of 19 (A:17, Unsupported claim); p50 2.8 s, p95 121.9 s (hung calls); $0.86 per 1,000. Next to it: Half A first run 0.500 / 0.351 / 0.537, 8 of 19 refused, 2 of 11 correct, 1 harmful; dev 0.970 / 0.970 / 0.791, 2 of 101 refused. Error analysis: 13 failures = search missed all gold 3, part of the gold 5, all gold sent but refused 3, gold sent but unused 2, misreadings 0; Section 162 (complaint route) sent in 0 of 4 questions that needed it.

**Final sealed test, Labour Half B (19 questions) — rule fixed 29 Dec 2026 (Ayush), before anyone reads, labels or runs Half B.** Stage 8 is on hold until it is done.
- *Frozen system:* `gemini-3.1-flash-lite`, no rewrite, default rules (Labour `standard`), `RERANK_WEIGHT` 1, top 10 sections, cache off. Tagged `final-system` in git before labelling. Nothing in `src/` or `data/` changes until the report is written; if a bug is found, it is reported, not fixed, for this test.
- *Order:* (1) Ayush labels the 19 questions by reading the law only (type, kind, gold, reference answer, notes; never the system), then commits the labels file; (2) the one run (19 calls, Ayush starts it); the run prints progress only, **no scores**; (3) Ayush hand-labels every answer with the faithfulness rubric in a shuffled order (clean refusals labelled by code) and commits the labels; (4) only then does `score halfb` print the numbers.
- *Reported (no pass or fail, nothing tuned afterwards):* gold in pile, gold cited, MRR, wrong refusals, not-in-the-law refused, faithfulness labels (Correct & supported, partly correct, harmful = Unsupported claim / Wrong / Faithful but wrong), cost per 1,000 and p50 / p95 latency. Shown next to Labour Half A's first run and the Labour dev set. The labels committed in step (1) are the headline; any later re-check goes in a separate file and is reported beside them, never instead.
- *Then:* 9.3 error analysis on Half B (every failure in a bucket); the answers are read for the first time after the faithfulness labels are committed.

**Exit:** README published; bullets drafted.
**9.C Final learning checkpoint** (whole-system walkthrough + a mock interview).

---

## Stage 10: Nice to have (only after Stage 9)

- Judge the `combine` rule (v2 fix 2) on a **new sealed set of multi-step questions written by other people** (answers that need two or more sections joined), with its rule fixed before the set is read; the practice set has too few such questions to judge it.
- More Acts, one at a time with the same per-Act steps as Stage 7: RTI (small, ~4,300 words), Civil Code (404 pages, ~91,500 words; check crowding and latency), Penal Code, Companies (broken spacing), Income Tax (Schedule), Electronic Transactions, Motor Vehicles.
- Nepali-language questions.
- An MCP server exposing the law tools.
- Streaming answers.
- Comparing a stronger Gemini model.
- Fine-tuning the embedder on our questions.

---

## Blind test set protocol

- **Brief:** Labour + Constitution in Stage 0, then one per Act as it is added.
- **Size:** 3–5 friends, 10–20 questions each per Act; aim for about 100–150 in total across the 4 Acts (weighted toward the Constitution).
- **Storage:** `eval/blind/`. They are labelled by reading the law, and the system is never run on them until 9.2. The one exception is Labour Half A, run once at MRV (Step 4.7).
- **Decision (Ayush, 27 Dec 2026): the 56 run blind questions become a real-language practice set.** The 37 Constitution questions and the 19 Labour Half A questions, after their first runs, are no longer a test: they may be read, run and diagnosed to find what real questions look like. Their first results (Constitution retrieval 0.736 / 0.586; Half A 0.500 pile, 0.351 cited, 8 of 19 wrongly refused) stay in the README as the honest **before** numbers and are never replaced. Any later number on them is a practice number and is labelled so. **Fixes must be general patterns** (a kind of question, a kind of retrieval failure, a prompt rule for a whole class of answers), never a rule, synonym, label or example aimed at one question; each fix is still an experiment measured on the dev sets with a rule fixed in advance. **Labour Half B (19 questions) stays sealed** as the final test: never read, never run, until Stage 9.
- **How fixes are measured from now on (Ayush, 27 Dec 2026):** no new dev questions are written. Every fix is **measured on the 56-question practice set** (37 Constitution + 19 Labour Half A), with its decision rule fixed before it is built. The existing dev sets (Labour 126, Constitution 108) are used **only as a regression check**: nothing that worked may get worse, and refusals of questions the law does not answer must stay 25 / 25 (Labour) and 20 / 20 (Constitution). Because fixes are now chosen on the practice set, practice numbers are tuning numbers too; the only clean final number is **Half B**, run once at the end.
- **If writers do not deliver:** ask in a class group. Accept a smaller set and state its size honestly in the README.

## Downloads (slow internet), with sizes stated before each install

| Tool | Size | When |
|---|---|---|
| pytest | ≈3 MB | Stage 1 |
| rank_bm25 | tiny | Stage 3 |
| langgraph | small, plus its dependencies | Stage 4 |
| fastapi + uvicorn | ≈5 MB | Stage 8 |
| locust | ≈20 MB | Stage 8 |

Optional and large: bge-base (≈440 MB), Docker Desktop (around 1 GB or more), bge-m3 (≈2.3 GB).

## Risks and what we do

| Risk | What we do |
|---|---|
| Gemini 503s, quota, or model retirement | Backoff, cache, retrieval-first checks, overnight runs. Re-baseline once if the model changes. |
| Overfitting the dev set | Grow it with harder questions (3.0); blind set for final numbers. |
| Unofficial or outdated translations (the Constitution has amendments) | Source check in 6.1; disclaimer in answers and README. |
| A PDF structure breaks the splitter (Constitution Parts, Explanations and Schedules) | Gap checks; that Act's stage absorbs the time; it does not block other Acts. |
| LLM judge is biased or wrong | Happened: v2 missed a Wrong answer (row 16) in the first unseen spot check. The judge is triage only; faithfulness comes from hand labels. Answers that do not cite every gold section are flagged for a human regardless of the judge. |
| The agent does not beat the simple pipeline | Report it honestly; it becomes an optional mode. Still a strong story. |
| Blind writers drop out | Fallback in the protocol above. |
| Free CPU too slow after deploy | Measured experiment with a smaller reranker or lower rerank depth. |
| Scope creep | The Must/Nice marks above; anything new goes to Stage 10 unless the plan changes log says why. |

## Verification (how we know the plan is being followed)

- Every stage ends with a scoreboard table (`compare.py`) in LEARNING_LOG.md, `pytest` passing, and a completed C1–C6 checkpoint.
- Refactors are checked by **identical outputs** (regression), not by "looks fine".
- Final claims in the README and resume come only from Stage 9 blind-set runs.

---

## Plan changes

| Date | Change | What we learned | Why the plan changed |
|---|---|---|---|
| 2026-12-11 | Plan created | Repo check: RRF code committed, run at 14/100; RRF duplicated in two scripts; MiniLM default trap; Section 2 = 791 words | — |
| 2026-12-11 | Scope set to exactly 4 Acts: Labour, Constitution, Consumer Protection, Privacy. RTI and Civil Code moved to nice-to-have. Old Stage 8 (Civil Code) removed; later stages renumbered (API = 8, Final = 9, Extras = 10). | Ayush's decision on scope | Smaller, focused corpus centred on the Constitution; about 60 h less work |
| 2026-12-11 | (1) Repository rule: no mention of AI assistance in any committed file; plan reworded so `docs/PLAN.md` can be committed. (2) New Milestone S "Showable v1" after Stage 2. (3) Minimum resume-worthy version defined (Stages 0–4 + Showable v1 + light deploy + Labour blind Half A), with a cut order. (4) Time-box rule: over +50% of estimate → stop and decide. (5) Labour blind set split into Half A (MRV) and Half B (final). | Ayush is applying for jobs now and has 3 more projects after this one | Need something showable early, a clear smaller finish line, and a guard against stages dragging on |
| 2026-12-11 | Working agreement changed: autonomous work inside each stage, a commit after each completed step, and stops only at checkpoints, >50 MB downloads, file deletes/moves/layout changes, `.env`/key matters, and close or surprising decisions. A 5-line code/commit summary added to C6. | Step-by-step "go" approvals slowed progress; the checkpoints are where understanding happens | Faster progress without losing the learning checkpoints |
| 2026-12-11 | Stage 0 done. Baseline is now `rrf` (in pile 0.960, 2 wrong refusals, 25/25 refused). No plan change, but the hand-check sample in 2.6 must include rows 8 and 94. | Row 94 went from an honest refusal to a misleading answer that the metrics scored as an improvement | Confirms Stage 2 (faithfulness) must come before more retrieval experiments |
| 2026-12-15 | Stage 0 checkpoint (C1–C6) done. Proposed for Stage 2.5: add a rubric label "Faithful but wrong" (accurate quote, wrong rule), and report harmful labels as their own count. Approved by Ayush on 15 Dec and added to 2.5. Old exploration scripts moved to `src/scratch/` (Step 1.1). Stage 0 exit item "brief sent" was still open: blind brief not sent as of 15 Dec; Ayush sends it on 15 Dec. | Row 94 is faithful to its cited text (2(m)) but wrong (Section 66 applies) | A check against the cited text alone would score row 94 as correct |
| 2026-12-15 | Stage 1 done. Regression: 0 differences (retrieval 300/300 rankings, 400/400 saved prompts). Additions beyond the step list: temperature in the LLM cache key; temperature, reranker and embedding model in run metadata. For 2.4: `eval_answers.py` still needs a command-line switch for cache off and temperature. | A cache key or metadata that leaves out a setting makes a changed run look unchanged | Found at the C4 check questions; cheap to fix before Stage 2 depends on it |
| 2026-12-16 | Stage 2.2 rule: latency (p50/p95), tokens and cost are computed only from fresh LLM calls (`from_cache` is False); cached answers are left out. `eval_answers.py` and `compare.py` already filter this way. | A cached answer returns in about 0 s and has no new token cost | Mixing cached and fresh answers would make the system look faster and cheaper than it is |
| 2026-12-16 | Stage 8 decision added: decide whether the deployed API uses the LLM cache at all. Only if it does, make the cache safe for concurrent requests (e.g. SQLite instead of the JSON file). | The cache is one JSON file, read and rewritten by a single process; it was built for repeatable evaluation runs | Several requests writing the file at once could lose entries or corrupt it; a deployed API may not need the cache at all |
| 2026-12-16 | Blind questions from writer A arrived (`eval/blind/writerA.txt`, 20 questions). Act assigned by reading the question only: 8 Labour (lines 1, 2, 3, 4, 5, 13, 14, 17), 12 Constitution. Lines 9, 10 and 18 were unclear; Ayush decided to treat them as Constitution for the split, without asking the writer (real users will not name the Act either). At labelling time, check both Acts for these three and set the gold from whichever Act answers (or not_in_act); if one turns out to be Labour, it gets its own coin flip into Half A or B then, and the existing split does not change. Labour split at random per writer: Python `random.Random(20261216).shuffle`, first half = Half A (lines 1, 3, 13, 14), rest = Half B (2, 4, 5, 17); recorded in `eval/blind/labour_split.csv`. Rule for later writers: split each writer separately the same way; an odd one out goes to the smaller half overall (coin flip if equal). The system was not run on any of these questions. | Split per writer so both halves get every writer's style | Half A is run once at MRV (4.7); Half B stays untouched for Stage 9 |
| 2026-12-17 | Stage 2.6 done. Rubric rule added (and so also in the judge prompt): a missing part is judged against the reference answer, not only against what the question asks. Rows 3 and 37 are Partly correct under this rule; row 86 relabelled Partly correct for consistency with rows 39 and 48. Final hand labels: `eval/faithfulness_labels_ayush.csv`; the blind second labels (`_second.csv`) are kept unchanged as the agreement record. | The two labelling passes agreed on 23 of 25 labels and on 25 of 25 harmful / not harmful; both disagreements were the same question (complete against the question or against the reference?) | One fixed rule makes labels repeatable and gives the 2.7 judge the same standard. Faithfulness is conservative: 12/18 under this rule, 14/18 if judged against the question only |
| 2026-12-17 | Stage 2.4 done. Noise floor: 1 of 100 outcomes flipped between two identical runs (row 94), so no `temperature=0` experiment (rule: more than 2). Baseline stays the original `rrf` run. Open for the Stage 2 checkpoint: `is_refusal` counts an answer that gives content and then the refusal sentence as refused (row 94 in the rerun); a separate "mixed" outcome would change a metric's definition. | Same retrieval in 100/100, 95/100 texts differ, but outcomes are stable; cost per 1,000 questions is $0.88, not the $0.52 smoke-test estimate | A change that moves one question is within noise and must not be called an improvement |
| 2026-12-17 | Stage 2.7 first judge run: 22 / 25 (25 / 25 on harmful), but the rubric named three of the 25 test rows (94, 37, 3) as examples; 19 / 22 on the other rows. Decision (Ayush, option A): fix the test, not the judge. Test-row examples replaced by general descriptions; re-run to `faithfulness_labels_judge_clean.csv` (`judge.py tag=clean`); the plan's 2.7 rule is applied to the clean run. The one allowed prompt improvement is still unused. Also: `judge.py` pauses 5 s between fresh calls, and `llm.py` waits 60 s once on a per-minute 429 (a per-day or second 429 still stops). This changes the Stage 0 rule "429 stops at once" for `eval_answers.py` too. | Examples in a judge prompt must never come from the test set; all three judge disagreements were stricter than the human, and one invented a claim about the reference | A judge agreement measured on rows it was shown is not evidence |
| 2026-12-17 | Stage 2.7 clean judge run (no test rows in the rubric): 22 / 25 again, but 0 of 1 harmful answers caught (row 94 labelled Partly correct). New adoption rule: ≥ 22 / 25 AND every hand-labelled harmful answer labelled harmful. Clean run fails it. The plan's one prompt improvement is now used: judge-only instructions (the human rubric is unchanged) to (A) check whether the rule the answer relies on decides the user's situation, compared with the gold sections (5, not 2, when it leads to a different conclusion), and (B) only call something missing if it is in the reference answer. Re-run on the same 25 with `tag=v2`; if it fails either part, the judge is not used and we stay with hand checks. Independently: `metrics.needs_review` flags every answer that gives content without citing every gold section (including mixed answer-then-refusal replies), shown by `compare.py` and `eval_answers.py` for a human to read. | With only one harmful answer in the sample, catching it is weak evidence; the review flag does not depend on the judge. The v2 prompt was written after seeing these 25 answers, so its score on them is not an unseen test; the per-stage spot checks are | A judge that agrees on labels but misses the one misleading answer fails at the job it is for |
| 2026-12-17 | Stage 2.7 decided: judge v2 **adopted**. Agreement 24 / 25 (only row 67 differs; the judge's reading is defensible, since the reference says "to and from"), harmful 1 / 1 caught, harmful / not harmful 25 / 25. Checked: the v2 instructions contain no section number, topic or wording from the 25 test answers. Use from now on: (1) the judge labels every answer in future runs; (2) each stage, 10 judged answers are hand-checked as a spot check; (3) `needs_review` answers (content given, a gold section not cited, or mixed) always go to a human, whatever the judge says. The v2 prompt is frozen; any edit needs a new check against the 25 hand labels. Remaining Stage 2 exit work: a judge mode for whole runs, faithfulness % in the scoreboard, and the baseline's faithfulness % (about 75 Gemini calls, started by Ayush). | Caveats: only 1 harmful answer in the sample, and v2 was designed after seeing the clean run fail on the same 25 answers, so 24 / 25 is a development score, not an unseen test; the spot checks are the real test. 2 of the 24 matching labels gave a false reason about the reference (rows 3 and 78) | Both adoption conditions met; the spot checks and the review flag cover the caveats |
| 2026-12-17 | Blind questions from writers B, C and D arrived (`eval/blind/writerB.txt` 20, `writerC.txt` 15, `writerD.txt` 20 questions; D's file has a header and blank lines, so its questions are on odd lines 3–41, and `line` means the line in the file). Act assigned by reading the question only, same as writer A; unclear ones count as Constitution. B: 13 Labour (1–12, 14), 7 Constitution (13, 15–20), unclear 13. C: 7 Labour (1–6, 14), 8 Constitution (7–13, 15), unclear 8 (working abroad) and 12 (disability rights). D: 10 Labour (3–21 odd), 10 Constitution (23–41 odd), unclear 33 (no money for a lawyer, like A line 9). At labelling time, check both Acts for every unclear line (and for Labour questions that may belong to another Act, e.g. SSF, bonus, foreign employment, they become not_in_act for the Labour Act if it does not answer them). Split: one generator `random.Random(20261217)`, writers in order B, C, D; each writer's Labour lines sorted, shuffled, first half = Half A, second half = Half B; the odd one out (last after the shuffle) goes to the smaller half overall, coin flip `random() < 0.5` = Half A if equal. B's odd one (line 2) had a tie at 10–10: flip 0.368 = Half A; C's odd one (line 4) went to the smaller half (B). Recorded in `eval/blind/labour_split.csv` (A rows unchanged). Totals: **38 Labour (Half A 19, Half B 19), 37 Constitution**, 75 questions from 4 writers. Writer E's file is empty and not yet split. The system was not run on any of these questions. | The per-writer split keeps both halves balanced (19 / 19) | Half A is run once at MRV (4.7); Half B stays untouched for Stage 9 |
| 2026-12-17 | Whole-run judge on the `rrf` baseline. Found on unseen answers: the judge labelled 7 of 27 clean refusals as answers (rows 10, 29, 34, 35, 44, 60, 64; none in the validation 25). Rule change: refusals are labelled by code (refusal sentence in the first line: Correct refusal if not_in_act, else Wrong refusal); mixed answers go to a human; only real answers go to the judge, whose prompt stays frozen. Raw judge file kept unchanged; code labels applied when scoring (`label_faithfulness.final_labels`). Baseline faithfulness by the judge: 55 / 73 = 75%, harmful 1 / 100 (row 94) *(withdrawn the same day: the spot check found row 16 Wrong, which the judge missed; these are not results)*, 17 partly correct, 25 / 25 correct refusals, 2 wrong refusals. Stage 2 exit item "faithfulness % of the baseline known" is met; the first 10-answer spot check is still open. | A judge is only validated for the kinds of answer its sample contains; the validation's refusals were easy | Deterministic rules where code can decide; the judge only where judgement is needed |
| 2026-12-17 | Stage 2 spot check (10 real answers, unseen, seed 20261217): judge v2 agreed on 8 / 10 but caught **0 of 1** harmful answers. Row 16 (chemical supplier) cites 72(2), which applies to equipment manufacturers and installers, so it states a false obligation (Wrong); the judge said Correct & supported. Row 23 leaves out the home-treatment year in 143(2) that the reference gives (Partly correct); the judge said Correct & supported. Decision (Ayush): the judge's faithfulness is **not a headline**; the judge is triage only (`compare.py` rows renamed). The baseline is hand-labelled in full: 45 remaining real answers (`label_faithfulness.py rest ayush_rest`); `label_faithfulness.py hand` gives the hand-only number. The 75% / "1 harmful" in the row above is withdrawn. | A judge tuned on 25 answers passed them and failed on new kinds (refusals in the whole run, a sub-section applied to the wrong person here). The review flag also misses row 16 because it cites the gold section | Faithfulness numbers in the README must come from hand labels |
| 2026-12-17 | Baseline `rrf` hand-labelled in full (25 sample + 10 spot check + 45 rest + 20 refusals by code). Row 38 relabelled Wrong → Correct & supported after re-reading 52(1): "add cent percent to that amount" = the employer adds an equal 10% (total 20%), which is what the answer says. **Final hand-labelled baseline: faithfulness 48 / 73 = 66%, harmful 2 / 100 (rows 16, 94), 23 partly correct, 25 / 25 correct refusals, 2 wrong refusals (8, 83).** Stage 2 exit item "faithfulness % of the baseline known" met with hand labels. Judge vs hand on all 73 real answers: 62 / 73 same, harmful 1 / 2, more lenient on new answers (8 Partly → Correct). | The judge's 75% overstated faithfulness; a hand label can misread the Act too (row 38) | Headline faithfulness for the README: 66% (hand labels); the judge stays triage only |
| 2026-12-17 | **Stage 2 done.** `compare.py` now prints every Stage 2 metric for any run: Recall@10 (in pile), MRR (from the saved ranking; 0.766 = the `eval_retrieval.py` RRF number), cited, wrong refusals, no-answer refusals, **hand-label faithfulness and harmful count** (only for runs whose answers were hand-labelled; others show "not fully hand-labelled"), judge triage rows (marked not a result), latency p50/p95, tokens, cost/1,000. Hand labels are tied to their run (`HAND_LABELS_BY_RUN`) and never applied to another run's answers. Exit met: noise floor 1 / 100; baseline faithfulness 66% (48 / 73), harmful 2 / 100. | — | Stage 2 checkpoint next |
| 2026-12-23 | Stage 2 checkpoint, C4: two scoring definitions decided (open since Steps 10 and 13). (1) A mixed answer (claim, then the refusal sentence) counts as **answered** and is labelled like any answer. (2) A refusal's "nearest sections" pointer earns **no cited credit**; cited counts only for answers. `metrics.is_clean_refusal` is the one rule. Re-scored all 7 saved runs for free: only rerun1 row 94 changed (refused → answered); baseline unchanged (cited 0.96, wrong refusals 8 and 83, faithfulness 48 / 73, harmful 2). Noise floor kept at about 1 in 100. README (Milestone S): dev set described neutrally; the 23 / 25 agreement is "a second, independent labelling pass"; no authorship. | A wrong claim is not made safe by a refusal sentence after it; a pointer is not an answer | Metric definitions must match what the user actually reads |
| 2026-12-23 | **Stage 2 checkpoint (C1–C6) done.** C4: three check questions answered (judge tuning score vs unseen test; a predicted one-question retrieval gain vs the noise floor; dropping the reranker for latency), with corrections logged. **Latency target set: p95 under 10 s end to end, measured on the deployment hardware (Stage 8)**; Stage 4 reports p95 against it. Learning log Step 12 reworded to match the README rule (done 23 Dec, Milestone S). | The baseline p95 is 11.8 s on this Mac, already over the target; the reranker adds about 3.5 s to every question, while the tail's spread comes from Gemini | A latency trade-off can only be decided against a stated target |
| 2026-12-23 | Milestone S started. Wording made literally true and neutral in the log and plan: the 23 / 25 agreement is "a second, independent labelling pass (done blind, before seeing my labels)"; no wording that says who wrote the dev questions. S.2 reuses the pip cache instead of downloading torch again. README reports latency p50 6.2 s / p95 11.8 s measured on a laptop, next to the 10 s target, and says p95 is over the target today. | Committed docs become public with the repo | The README and the log must say the same thing, and only what is true |
| 2026-12-23 | S.1–S.2 done. README v1 committed; every free command in it checked. `requirements.txt` pins torch 2.15.0, transformers 5.27.1 and numpy 2.5.5 (the versions in the pip cache, newer than the measured environment), accepted because a fresh environment reproduced Recall@10 0.960, MRR 0.766 and 100 / 100 identical prompts. PyMuPDF is optional (only to rebuild from the PDFs). The fresh install downloaded about 190 MB, not the 52 MB estimated: pip did not reuse the cached torch. Next: S.3 demo decision (Gradio size stated before installing). | A cached file is not a promise that pip will use it; for big packages, install offline from a wheel folder so it fails instead of downloading | Dependency upgrades are accepted only when the saved prompts are rebuilt identically |
| 2026-12-23 | **Order changed.** Stage 3 (retrieval fixes) and Stage 4 (agent) are on hold. S.3 (Hugging Face Space) is paused; `src/make_space.py` stays as it is. Next: **Stage A**, add the Constitution (from Stages 5 and 6: Act-tagged data, Act-named citations, an Act filter Labour / Constitution / All, a Constitution dev set, Labour regression under both filters). Then **Stage B**, a FastAPI + React web app instead of improving the Gradio page (API part of Stage 8 brought forward). RAG code stays plain Python, no LangChain. Source for the Constitution: the official Law Commission English text, which includes the second amendment, instead of the 2015 unofficial translation in `data/raw/` (this settles 6.1). | — | Ayush's decision: the Constitution and a real web app make the project more useful and more showable than further tuning on one Act |
| 2026-12-23 | Stage A runs and decisions (Ayush). Gemini: Constitution 60 (cited 0.885 with corrected labels, 12 / 12 refusals, wrong refusals 7, 13, 54 = retrieval misses); Labour under "All" (0.960 / 0.960, 25 / 25, wrongly refused only 83; row 8 now a mixed answer from Article 34). Dev set: row 50 made multi 34;17; row 24 kept 63;64 (the five-year term is in 63(1)). Decided: a `gold_all` column (a correct section from either Act counts under "All"; strict and "All" both reported); Schedule 4 kept in search because its table was regrouped correctly (77 entries, checked against the PDF). Experiment per-Act reranker candidates rejected ("All" did not improve; RRF's fast-search list is the bottleneck). Latency now leaves out retry waits (`wait_seconds`). | A question can be answered by either law; one sub-step (reranker) can improve while the fused result does not | Fair scoring under "All"; the next "All" fix must look at fusion, not candidates |
| 2026-12-23 | **Stage A checkpoint (A.C) done; Stage A approved** (Ayush pushed). C4 question 1 answered correctly (RRF arithmetic: rank 1 + rank 56 loses to rank 5 + rank 5; fix ideas: weighted RRF, or keep the reranker's top 3). Agreed: row 8, row 24 and `gold_all` labels, the Schedule 4 fix. Weighted RRF logged as Stage 3 item 3.6, not run now. Stage B: the Act picker defaults to the user's chosen Act, not "All". | RRF with k = 60 rewards agreement between lists over one list's top rank | The next "All" fix is in the fusion, tested later in Stage 3 |
| 2026-12-23 | Stage B built (B.1–B.3). FastAPI `src/api.py` (one-at-a-time lock; `invalid_citations` added at Ayush's request so made-up section numbers are reported, not silently dropped) and React page in `frontend/` (93 MB of npm packages, approved; the chosen law is remembered, default Labour, never "All"). README run section and log Step 24. A real `/ask` with Gemini is left to Ayush. Remaining Stage A check questions moved to the B.C checkpoint. | A citation the model made up is information the user needs | Nothing the model says is lost between the API and the page |
| 2026-12-23 | **Stage B checkpoint (B.C) done; Stage B closed.** C4: Stage A question 2 (row 8 under "All": supported but not gold) and three Stage B questions (why the page and the scoring must read citations the same way; the one-at-a-time lock; what fake-pipeline tests cannot catch) answered correctly. Review fixes to the Ainbodh page; README for both laws and the app. The page now reads citations with the scoring code's exact rules, with shared examples for both test suites (660 saved answers: 67 read differently before, 0 after). A citation alone on its own line joins the sentence before it. Real end-to-end check with Gemini in the browser passed (Ayush): Labour overtime (Sections 31 and 19), Constitution arrest (Article 20), a refusal (speed limit, Constitution), Both laws maternity (Section 45, 3.0 s). GitHub repository renamed to Ainbodh. | Unit tests with fake pipelines cannot catch a change in the real model's output format | Keep one real end-to-end check for every release of the app |
| 2026-12-24 | **Order changed.** Deployment (Stage 8 and the paused S.3) stays on hold. Next: **Stage 3** (retrieval fixes), then **Stage 4** (agentic RAG), then deployment. Stage 3 now covers both laws and all three filters. Targets: the wrong refusals from search misses (Labour rows 8 and 83; Constitution rows 7, 13 and 54) and the Constitution's drop under "Both laws" (Recall@10 0.906 → 0.875). Steps this round: 3.0 grow the dev sets (written while reading the law, never from the system, `eval/blind/` never opened); then separate retrieval-only experiments: 3.6 weighted RRF (several weights), 3.7 rerank depth (more than 50 pieces, e.g. 75 and 100, with the speed cost), 3.2 a better split of Section 2 (Definitions), 3.8 the topic-word trap (study the misses, suggest a fix without an LLM if one exists). Rules: every change against the current baseline under all three filters; keep only if it helps and the Labour filter stays at 0.960 / 0.766 or better; report the speed cost of each; only the final combined winner gets a Gemini run (call count stated first, Ayush starts it). Also: about 15 Constitution answers from the existing run for Ayush to hand-label. 3.3 (BM25) and 3.4 (always-on query rewrite) are not in this round; the rewrite idea returns as Stage 4's baseline to beat. Stop at 3.C and wait for approval before Stage 4. | — | Ayush's decision: make Ainbodh smarter before deploying it |
| 2026-12-24 | **Stage 3 checkpoint (3.C).** Kept: Section 2 and Section 94 splits, reranker weight 2 for the Constitution filter only (to be confirmed on the blind questions by a rule fixed in advance), gold alternatives (row 27 = 106 or 107), 30 s / 120 s Gemini limits with retries. Dropped: Labour weights and depths, reranker input variants, a per-law weight under All. Gemini (old rows): Labour cited 0.960 → 0.973, Constitution 0.885 → 0.917, Labour under All 0.960 → 0.973, all no-answer questions refused. Constitution prompt experiment (option B) improved hand labels 2 → 8 of 15; final decision after a hidden relabel. C4: three questions answered correctly. Waiting for Ayush's approval before Stage 4. | Rows 83, 94, 120 and Constitution 7, 13 are vocabulary or crowding misses that weights and splits cannot fix | Stage 4 (query rewrite / agent) targets them |
| 2026-12-24 | **Stage 3 closed (Ayush approved).** Decision rule for option B fixed before the hidden relabel (see the Stage 3 status). Logged: option B also dropped "short" from rule 4 (two changes in one experiment); follow-up = option B with "short" put back. Next: Ayush's hidden relabel and its reveal, then the Stage 4 plan (agentic RAG in plain Python, targeting Labour 83, 94, 120 and Constitution 7, 13, with the usual baseline comparison), sent to Ayush before building. | One experiment changed two things; caught by reading the rule again, not by the numbers | Diff every prompt change line by line against the old one before running |
| 2026-12-24 | **Option B confirmed by the hidden relabel** (6/6 vs 0/6, 0 harmful, 12/12 labels equal to the open ones): now the Constitution filter's default. Labour and All rules unchanged (sha256 test). Results files never mix rule sets. README updated (Constitution 108 questions, 15-answer sample marked small). Next: the Stage 4 plan, sent to Ayush before building. | Knowing which answers were new did not change the labels here, but only the hidden check could show that | Use a hidden relabel for every labelled before/after comparison |
| 2026-12-24 | **Stage 4 rewritten and its decision rule fixed before any agent run (Ayush).** Targets: Labour 83, 94, 120; Constitution 7, 13 (all fast-search misses at depth 50). The trigger is measured first: the grader on the saved Stage 3 piles vs the free refusal signal. Decision rule: at least 3 of 5 targets fixed; 25/25 and 20/20 refusals; no previously correct answer worse (every changed answer hand-labelled hidden; any worse or harmful = fail); cited not lower; Labour p95 under 10 s; at least as good as always-on rewrite with fewer calls. Plain Python first; LangGraph only if asked. | The five misses are all in the fast search, so the fix has to change the query, not the ranking | Measure a trigger as a classifier before building the loop around it |
| 2026-12-25 | **4.2 done: trigger = grader** (rule: better recall, tie to refusal). Recall for "pile lacks gold": grader 5/8 (Labour 3/3, Constitution 2/5), refusal 4/8 (2/3, 2/5); precision 0.50 vs 1.00; both flag every no-answer question. Grader catches all 5 targets, refusal misses 120. Close call (one question); the 5 wrong flags are correct answers, so they are watched under "no previously correct answer worse". Neither signal catches partly missing multis (Constitution 35, 45, 59). Grader's legal terms are sometimes wrong (83: "coercion"), so the rewrite must not trust them blindly. Log Step 34. | Half of the grader's flags are false alarms on correct answers | A trigger that catches a confident wrong answer is worth an extra call, if the retry cannot make correct answers worse |
| 2026-12-25 | **Trigger changed to the refusal signal (Ayush).** Reason: rule 6 needs fewer calls than always-on rewrite; a grader-triggered agent makes at least 2 calls per question (grade + answer), the same as always-on rewrite (rewrite + answer), plus retries, so it can never pass. The refusal trigger costs 1 call for answered questions and retries only after a refusal. The grader's gain was one question (120) against 5 false alarms on correct answers and double the cost; 120 still gets its chance in 4.4 (always-on rewrite). Grader code kept as a possible optional "deep" mode. Log Step 34. | My first choice applied the 4.2 rule alone and missed rule 6 | Check a step's choice against the stage's final decision rule |
| 2026-12-26 | **4.7 decided early: the agent stays an optional mode.** Build run (20 questions, 16 real calls): targets fixed 2 of 5 (Labour 83, Constitution 7); 94 and 13 still refused after 2 rewrites; 120 answered wrongly at once and never retried; 6/6 no-answer questions refused. Rule 1 (3 of 5) and rule 6 (as good as always-on rewrite, which fixed 3) fail. The full 426-call run was skipped: all targets were in the subset and a cached replay gives the same outcomes. Not decided by the rule: always-on rewrite as the default (conditions 3 and 5 still open: hidden relabel of the 16 changed answers; end-to-end Labour p95). Log Step 40. | The refusal trigger cannot see confident wrong answers (120); a second rewrite does not find the Act's own words (94, 13) | Test the targets on a cached subset before paying for a full run |
| 2026-12-26 | **Rule for always-on rewrite fixed before measuring (Ayush).** Always-on rewrite becomes the default only if BOTH hold: (1) in Ayush's hidden relabel of the 16 changed answers (Labour 22, 48, 78, 83, 94, 111, 120; Constitution 7, 13, 31, 52, 59, 82, 83, 84, 93), no answer is worse than its baseline answer (LABEL_RANK) and none is harmful; (2) Labour end-to-end p95 is under 10 s, measured live on the full Labour set (126 questions, rewrite + search + answer, 252 calls), plugged in, Low Power Mode off, cache off. Otherwise the current pipeline stays the default and always-on rewrite stays an option. Log Step 41. | Conditions 3 and 5 of the agent rule were the open ones | Fix the rule before the numbers exist |
| 2026-12-26 | **Always-on rewrite stays optional; the current pipeline stays the default** (rule of Step 41, condition 1). Hidden relabel of 16: better Labour 83, 120 and Constitution 7; worse Constitution 82 (left out "warn" from 232(3)); harmful in both runs Labour 78 (the Labour Office, not the Department, credited with 163(1)(f) powers; baseline added "or their representative") and Constitution 59 (Article 133(2)'s "no other remedy" condition tied to fundamental rights). New: the default pipeline's answers to 78 and 59 are harmful, never labelled before. Live timing run (partial, 93 / 126): p50 5.7 s, p95 123.7 s from hung Gemini calls; not used. Log Step 42. | Harmful answers can hide in a baseline that was only sampled | Hand-label every answer a decision rests on |
| 2026-12-26 | **4.9 (LangGraph) skipped (Ayush).** Next experiment after the Stage 4 wrap-up: the Labour answer prompt ("careful" rules: say only what the section says, keep conditions with what they apply to, give provisos and related sub-sections). Planned in the Stage 4 section (sample of 16 fixed from the baseline; hidden relabel; rule to be fixed before the run). Not built yet. | Misreadings (78, 59) and Partly correct answers are prompt problems, not retrieval | Plan the sample and the rule before any new answer exists |
| 2026-12-26 | **Labour prompt experiment: rule fixed (Ayush), before any run.** One combined variant (`careful`, new rule 4), stated up front; split later only if it fails. Decision rule confirmed as written (more Correct & supported in the hidden relabel of 16; no answer worse and none harmful; cited >= 0.970, 25/25 refusals, no new wrong refusals). Row 59: port to the Constitution later as its own experiment. Order: after the Stage 4 wrap-up. Ayush started labelling the 37 blind Constitution questions. | – | – |
| 2026-12-26 | **Live rewrite timing run done (126 / 126, plugged in, Low Power Mode off, cache off).** End to end p50 5.75 s, p95 125.0 s; 11 of 252 calls hit the 120 s limit (13 questions over 100 s); without those 13 questions p95 is still 21.4 s. Fresh rewrites did not repeat the 4.4 fixes: rows 83 and 120 were wrongly refused again (gold rank 13 and 11 with the fresh rewrites, 10 and 9 with the saved ones, 59 and 39 without a rewrite). Hanging calls added to Stage 8 as a deployment risk. Log Step 44. | The 4.4 fixes sat at ranks 9-10, so one run of rewrites was not a stable result | Repeat a stochastic step before trusting a fix it makes |
| 2026-12-27 | **Blind Constitution weight check (rule of 24 Dec): weight 2 NOT confirmed.** 37 blind questions labelled by Ayush by reading the law (610dd72; 29 answerable). Weight 1: Recall@10 0.736, MRR 0.586; weight 2: 0.730, 0.540. Constitution weight back to 1 (all filters 1). Dev set with weight 1: first 60 0.906 / 0.710, all 108 0.949 / 0.748. Out of date: the default Constitution Gemini run (`rrf_constitution_complete`, 107 of 108 prompts differ; re-run = 108 calls); stage3, rewrite and agent Constitution runs are history, not re-run. Finding: blind Recall@10 0.736 vs 0.906 / 0.949 on the dev set (more multi questions in the blind set, 48% vs 19%, explains part). Log Step 45. |
| 2026-12-27 | **Half A tooling built (Ayush approved):** labels file (19 rows, made without printing questions), `label_blind.py labour`, `blind_half_a.py check | run` (refuses until labels are finished and committed; one run; resumes only missing questions). Constitution default re-run with weight 1 first (`tag=weight1`, 108 calls, Ayush). Slip: two Half A question texts (A 1, A 3) were printed while checking the split file's columns; nothing tuned on them. Log Step 46. |
| 2026-12-27 | **Observation (Ayush): real questions are often opinions, personal situations, or about other countries' laws.** PROPOSED, not built: (1) a `kind` column in the blind labels (general / personal / opinion / foreign / other), labelled by reading the question only, so blind results can be broken down by kind; (2) a "question kinds" answer design (see Stage 4 section, "Proposed: question kinds"). Waiting for Ayush. |
| 2026-12-27 | **Question kinds (1) approved and built (Ayush):** kinds general / personal / opinion / foreign / practical / other; `kind` column, `label_blind.py kinds` (kind-only pass over the 37 Constitution labels), kind required by the label check, per-kind tables in both blind scripts. Design (2) still waiting. Log Step 47. |
| 2026-12-27 | **Constitution default re-run with weight 1 done (Ayush, 108 / 108):** pile 0.949, cited 0.943, wrongly refused 7, 13, 54 (54 is the only flip vs weight 2), 20 / 20; p50 2.7 s, p95 49.4 s (6 calls over 30 s). README end-to-end Constitution numbers now from this run. Log Step 48. |
| 2026-12-27 | **Blind Labour Half A run once (Ayush, 19 calls).** Gold in pile 0.500, cited 0.351, MRR 0.537 (dev: 0.970 / 0.970 / 0.791); wrongly refused 8 of 19 (dev 2 of 101): 4 search misses, 4 refusals with part of the gold sent. 13 of 19 multi. No system change. Slip (A 1, A 3 seen before the run) logged. Next: Ayush re-checks the 19 golds by reading the law (frozen labels stay the headline), then hand-labels the answers. Ideas for later, tested on the dev set only: multi-part dev questions in users' words, 'answer the part you can' prompt. Half B sealed. Log Step 49. |
| 2026-12-27 | **The 56 run blind questions become a real-language practice set (Ayush).** First results stay as the before-numbers; fixes must be general patterns, never rules for one question; Half B stays sealed as the final test (protocol section updated). Built for the Half A re-check: `label_blind.py recheck` (separate re-checked file; only type, gold, note; every row kept or changed with a reason; frozen file never written), `blind_half_a.py rescore` (free; frozen vs re-checked side by side; frozen stays the headline), `label_faithfulness.py blind <labeller>` (hand labels of the 11 real answers against the re-checked labels; refusals by code). Next: Ayush re-checks the 19, labels the answers; then the 37 Constitution misses are diagnosed the same way and 2-3 general fixes proposed. Log Step 50. |
| 2026-12-27 | **Half A hand labels (Ayush): 2 of 11 answered correct & supported (dev 66%), 8 partly, 1 harmful (B:9), 8 wrong refusals; re-check changed 0 of 19.** README: honest before-numbers. **Practice-set diagnosis (free):** gold sent all / part / none = Labour 5 / 9 / 5, Constitution 16 / 10 / 3. Proposed general fixes, ranked by reach: (1) send 15 sections (9 questions gain gold), (2) answer the part you can (4 Labour refusals + up to 10 Constitution, pending its run), (3) Labour `careful` prompt (4 Labour partly correct with all gold sent). First: new multi-part dev questions in users' words. Constitution practice run ready: `python src/blind_half_a.py run constitution` (37 calls). Log Steps 51-52. |
| 2026-12-27 | **Constitution practice run (Ayush, 37 / 37):** pile 0.736, cited 0.543, MRR 0.586; wrongly refused 11 (all gold sent 3, part 5, none 3); not in the Act refused 8 / 8; p50 2.9 s, p95 29 s. **Protocol changed (Ayush): no new dev questions; every fix is measured on the 56-question practice set; dev sets are a regression check only (nothing that worked gets worse, 25 / 25 and 20 / 20 hold); Half B is the final test.** Fixes re-ranked: (1) answer the part you can (12 of 19 wrong refusals had gold sent), (2) 15 sections, (3) Labour `careful`. Decision rule for (1) fixed before building (section "Practice-set fixes"). Log Step 53. |
| 2026-12-27 | **Fix 1 (`partial`) built and dry-checked; decision rule confirmed as written (Ayush).** Rule sets frozen by test; 56 of 56 practice prompts identical to the first runs except the rules. Stage A = 56 calls (`blind_half_a.py run rules=partial` and `run rules=partial constitution`), then `compare rules=partial` (A1, A2) and `label_faithfulness.py blindpairs` / `blindreveal` (A3). Stage B only if A passes. Log Step 54. |
| 2026-12-27 | **Fix 1 (`partial`) FAILED A3: stays optional, Stage B not run.** A1 PASS (19 -> 11), A2 PASS (8 / 8), A3 FAIL (better 5, same 12, worse 4: Constitution A:8, C:10, C:11, C:7; harmful 4: B:15, C:11, C:7, D:9, of which B:15 and D:9 were harmful in the baseline too). Cause: the forced "which part is not covered" sentence (27 of 37 answers vs 1 of 29) leads to invented gaps, dropped rules and stretched sections. Log Step 55. Next: Ayush chooses partial v2 or fix 2. |
| 2026-12-27 | **Fix 1 v2 (`partial2`) rule fixed (Ayush) before building:** rule 3 with the fixed sentence "The provided sections do not answer the rest of this question."; A3 for v2 = no changed answer worse (incl. a harmful baseline moving to a more severe harmful label; Unsupported claim < Wrong = Faithful but wrong) and none harmful unless its baseline was harmful too. v1 stays a fail. Log Step 56. |
| 2026-12-27 | **Fix 1 v2 (`partial2`) FAILED A3; the partial line stops (Ayush).** A1 PASS (19 -> 13), A2 PASS (8 / 8), A3 FAIL (better 4, same 8, worse 3: Constitution C:10, C:7, Labour C:1; newly harmful 2: C:7, C:1). C:7 and C:10 failed the same way in v1 and v2. Fixed sentence in 16 of 35 answers. Finding: partial answers cut wrong refusals but make some answers worse or harmful, so the cautious default stays. Both `partial` and `partial2` stay optional. Log Step 57. Next: fix 2 (15 sections). |
| 2026-12-27 | **Fix 2 (`top15`) rule fixed before building** (section "Practice-set fixes"): A1 net gain of at least 3 questions citing more gold and wrong refusals not above 19, A2 8 / 8, A3 as for `partial2`, A4 input tokens at most 1.6 x; Stage B (234 calls) as for fix 1; if it passes, sections per filter (Labour 15, Constitution 15, All 10). Log Step 58. |
| 2026-12-27 | **Fix 2 (`top15`) built and dry-checked.** `blind_half_a.py ... top=15`; first 10 sections identical 56 / 56; 9 questions gain gold; prompt words +44%. Stage A = 56 calls (`run top=15` and `run top=15 constitution`), then `compare top=15` (A1, A2, A4) and `label_faithfulness.py blindpairs` / `blindreveal ayush top15` (A3). Stage B only if A passes. |
| 2026-12-27 | **Stage 8 gets 8.8: opt-in data collection, step 1 only (Ayush; not built).** Unticked-by-default checkbox, 👍 / 👎 under answers; saved only when ticked: question (phones and emails removed), Act filter, answer, citations, 👍 / 👎, date; no IP or identifiers; storage outside the repo, decided at deployment; 12-month retention; honest privacy note replaces "never saved", README privacy section; check the Individual Privacy Act, 2075 before launch; collected questions = new practice set labelled in samples, never replacing Half B. Accounts and chat history later. | Real wording is much harder than the dev questions (blind Recall@10 0.736 vs 0.927), so real questions are the most useful data | Collect only with consent and keep as little as possible |
| 2026-12-27 | **Fix 2 (`top15`) FAILED A1, stops at Stage A (no hidden relabel, no Stage B; Ayush).** Pile up (Labour 0.50 -> 0.63, Constitution 0.736 -> 0.805) but net -1 question citing more gold (more 2, fewer 3); Constitution cited 0.543 -> 0.491; wrong refusals 19 -> 17; 8 / 8; tokens 1.4 x. Ten sections stay. Finding: across fixes 1 v1, v2 and 2 the weak point looks like the model's reading, not only retrieval. Log Step 59. Next: Ayush chooses fix 3 (`careful` restated) or a model experiment. |
| 2026-12-27 | **Model experiment (`gemini-3.8-flash`) rule fixed before building (Ayush):** one change, the model; Stage A 56 calls with A1 wrong refusals 15 or fewer, A2 8 / 8, A3 hidden relabel of every question where either run answered (none worse, none newly harmful), A4 at least 3 more Correct & supported, A5 cost at most $10 per 1,000 (2027 prices) and p50 at most 6 s; Stage B 234 calls as for fix 1; a pass makes it the default and the new baseline. 8.8 gets a note: free-tier content may be used by Google, so the privacy note says so or collection uses a paid tier. Log Step 60. |
| 2026-12-27 | **Model experiment built and dry-checked.** `blind_half_a.py ... model=gemini-3.8-flash`; 56 of 56 prompts identical to the first runs. Stage A = 56 calls, then `compare model=gemini-3.8-flash` (A1, A2, A5) and `label_faithfulness.py blindpairs` / `blindreveal ayush gemini-3.8-flash` (A3, A4). Stage B only if A passes. |
| 2026-12-28 | **Model experiment stalled at 3 of 19 Labour answers (Ayush stopped it).** The 3 answers: 43-488 s per answer in tries (waits left out), 527-1,308 thinking tokens; diagnosis: server overload (503s, time does not follow thinking), with thinking adding seconds. A5 at risk on latency, and on cost even when fast (about $12.6-13.9 per 1,000 with default thinking). A5 wait bug fixed (63620c4). Experiment unchanged; a lower thinking setting is proposed as a separate change. Log Step 61. |
| 2026-12-28 | **Low-thinking variant (`gemini-3.8-flash-low`) rule fixed before building (Ayush):** a second change (model + thinking), same flash-lite baselines, same A1-A5, judged separately. Default-thinking run left unfinished (3 of 19), no result. Stop condition: if the low variant also stalls on timeouts and 503s, log that 3.8 Flash is not usable on our free tier for now and go to fix 3 on flash-lite. Log Step 62. |
| 2026-12-28 | **Low-thinking variant built and dry-checked.** Docs: 3.8 Flash uses `thinking_level` (low / medium / high, default medium, lowest low, no off). `model=gemini-3.8-flash-low`; 56 of 56 prompts identical to the first runs; Stage A = 56 calls. |
| 2026-12-28 | **Low-thinking stop condition made exact (Ayush):** one failed day is enough (the runner gives up on its own before both sets finish); no retry on a later day. |
| 2026-12-28 | **Low-thinking run failed on day one (0 of 56: Labour gave up at A:1 on 504 after timeouts and 503s, Constitution at A:6 on 503 high demand). By the stop rule: 3.8 Flash (medium and low thinking) is not usable on our free tier for now.** No result for either variant; the 3-answer partial file stays out of results and git; the code stays. Runner exit-status bug (a failed run exited 0, so `&&` went on) fixed. Next: fix 3 (`careful`) on flash-lite. Log Step 63. |
| 2026-12-28 | **Fix 3 (`careful`) restated for the practice set and fixed before building (Ayush):** Labour only, flash-lite, rule 4 replaced by the final text; Stage A 19 calls (A1 at least 2 more Correct & supported in a hidden relabel of every answered question, A2 none worse or newly harmful, A3 wrong refusals 8 or fewer and cited at least 0.351); Stage B = the 26 Dec rule. Log Step 64. |
| 2026-12-28 | **Fix 3 (`careful`) built and dry-checked.** Labour only; 19 of 19 prompts identical to the first run apart from the rules. Stage A = 19 calls (`blind_half_a.py run rules=careful`), then `compare rules=careful` (A3) and `label_faithfulness.py blindpairs` / `blindreveal ayush careful` (A1, A2). Stage B (126 calls) only if A passes. |
| 2026-12-28 | **Fix 3 (`careful`) FAILED A3** (wrong refusals 8 -> 8, cited 0.351 -> 0.333: D:9 lost Section 143); no relabel, no Stage B; `careful` stays optional, defaults unchanged. **Practice-set summary:** four answer-side fixes failed and the 3.8 Flash test was blocked; gold in pile on real wording is only 0.50 (Labour) / 0.736 (Constitution), so the main gap is retrieval on real phrasing, which needs real questions. **Next (Ayush): Stage 8, deployment**, plan first. Log Steps 65-66. |
| 2026-12-28 | **Stage 8 on hold; two retrieval experiments on the practice set first (Ayush): R1 query rewrite, R2 generated questions (doc2query).** Rules fixed before running: Stage 1 retrieval only, pile Labour 0.50 -> at least 0.60 and Constitution 0.736 -> at least 0.80, dev pile not dropping more than 0.02; Stage 2 answers + hidden relabel only if Stage 1 passes; Stage 3 dev regression. Stage 8 plan written (free hosts first vs HF PRO, which Docker Spaces now need; free Gemini tier; collection off at launch). Log Step 67. |
| 2026-12-29 | **R1 Stage 1 PASSED** (practice pile Labour 0.500 -> 0.637, Constitution 0.736 -> 0.853, no losses; dev pile Labour 0.970 -> 0.990, Constitution 0.949 -> 0.972). **Stage 2 changed by Ayush before the run:** reuse the saved Stage 1 rewrites (56 answer calls, not 112); the second sample of the rewrite step moves to Stage 3; A4 adds the Stage 1 rewrite call per question. Stage 8 note: the live rewrite call gets a short timeout and falls back to the original question. Log Step 68. |
| 2026-12-29 | **R1 Stage 2 FAILED A3 (no Stage 3):** A0-A2 and A4 passed (pile 0.637 / 0.853, net gain +3, wrong refusals 19 -> 13, 8 / 8, $1.35 per 1,000, p50 5.7 s, p95 125.6 s), but the hidden relabel had better 7, same 11, worse 3 (Constitution A:12 and Labour D:11 newly Wrong; Constitution C:9 a wrong refusal). Rewrite stays optional; defaults unchanged. Free diagnosis: in all three the rewrite was faithful and the gold stayed or grew; the failures are answering (two misreadings of sections in the pile, one refusal with gold present). Log Step 69. |
| 2026-12-29 | **R1 kept as failed under the same rule (Ayush); R2 skipped for now** (the bottleneck is answering, not search). R1 would also fail a looser "harmful must not rise" rule (1 -> 2 among the 21). **Free check of stronger models:** working on our free tier today: `gemini-3-flash-preview` and `gemini-3.5-flash-lite` (every call OK), `gemini-4-hydrogen` and `gemini-helium` (one failure in 3 each). Overloaded: 3.5, 3.6, 3.7 Flash. Free quota exceeded: 3.8 Flash. No free tier: 3.1 Pro preview, 4 Neon, 4 Carbon. Log Step 70. |
| 2026-12-29 | **Stronger model + saved R1 rewrites (`gemini-3.5-flash-lite`) rule fixed before building (Ayush):** two changes, labelled as such; A0 piles = R1's (56 of 56 prompts identical apart from the model), A1-A5 of the model experiment; one failed day stops it; if it fails, `gemini-3-flash-preview` once as a learning check only, then Stage 8 regardless. |
| 2026-12-29 | **Stronger model + saved rewrites built and dry-checked:** `model=gemini-3.5-flash-lite-rewrite`; 56 of 56 prompts identical to the R1 answer run (piles 0.637 / 0.853); Stage A = 56 calls (19 Labour + 37 Constitution). Log Step 71. |
| 2026-12-29 | **Gemini 3.5 Flash-Lite + saved rewrites FAILED:** A1 wrong refusals 19 -> 23 (needs 15 or fewer; 11 questions R1 answered are now refused, 8 with all gold in the prompt) and A5 p50 6.1 s (needs 6 s; cost $1.60 fine); A0 and A2 passed; no relabel needed. Flash-Lite 3.1 stays. Learning check built per the rule: `model=gemini-3-flash-preview-rewrite` (price $0.50 / $3.00, thinking high by default, checked), 56 of 56 prompts identical to R1, can never become the default; then Stage 8 regardless. Log Step 72. |
| 2026-12-29 | **3 Flash preview learning check stopped on the free daily limit (20 requests per day for gemini-3-flash):** Labour 19 of 19, Constitution 0 of 37; not finished (Ayush), partial and not judged. Labour: wrong refusals 4 (R1 4, first run 8), cited 0.475 (R1 0.405, first 0.351), p50 9.4 s without / 10.4 s with the rewrite call. Unusable for a free public app; "thinking model + rewrite" is the first retest with a paid key. Defaults unchanged (3.1 Flash-Lite, no rewrite). **Stage 8 starts.** Log Step 73. |
| 2026-12-29 | **Stage 8.1 host comparison (no choice yet, waiting for Ayush).** Measured on the Mac: the app needs about 1.0 GB RAM after loading both models, 11 s to load, about 1.2 GB of model files. Oracle Always Free (docs read 29 Dec): A1 Flex is now **2 OCPU / 12 GB** (not 4 / 24), 200 GB persistent disk, 10 TB outbound, no sleep; card and phone needed; home region only; "out of host capacity" possible; idle instances (7 days with p95 CPU, network and, for A1, memory all under 20%) may be reclaimed. Hugging Face: Docker and Gradio Spaces need a paid plan to create (free accounts: only up to 2 Gradio Spaces on ZeroGPU); PRO $9 / month; CPU Basic 2 vCPU / 16 GB / 50 GB non-persistent disk, sleeps after 48 h without visits; secrets in settings. Cloud Run: free tier needs a billing account and card; scales to zero (cold start loads the models); Artifact Registry free 0.5 GB. Azure for Students: $100 for 12 months, no card (VM prices not checked). |
| 2026-12-29 | **Stage 8.1 host comparison, card-free options (Ayush has no card that works internationally, so Oracle and HF PRO are out for now).** Azure for Students: $100 for 12 months, academic email, no card; the subscription is cancelled when the credit or the 12 months run out; renewable while a student. Linux pay-as-you-go prices in Central India (Azure Retail Prices API, 29 Dec 2026) with a 32 GB Standard SSD ($2.64 / month) and a static public IP ($0.005 / hour): B2als v2 (2 vCPU x86, 4 GiB, 30% baseline) about $24.25 / month = **about 4.1 months**; B2pls v2 (2 vCPU Arm, 4 GiB) about $22.64 = about 4.4 months; B2ats v2 / B2pts v2 (1 GiB) too small for the app; B1s / B1ms / B2s are end-of-life sizes. Whether the 12-month free VM hours apply to student accounts: not stated. GitHub Student Pack: Heroku ($13 / month for 24 months) needs a card and its credit covers only 0.5 GB dynos; no other card-free app hosting confirmed. |
| 2026-12-29 | **Stage 8 on hold (Ayush); Stage 9 final test on Labour Half B starts.** Rule fixed before any Half B question is read: frozen system tagged `final-system`; labels committed before the one run (19 calls); the run prints no scores; scores printed only after Ayush's faithfulness labels are committed; reported next to Half A and dev, nothing tuned afterwards. |
| 2026-12-30 | **Labelling-tool fix before the Half B run:** the helper and the runners' check now share one finished rule (a `single` gold with two groups was called finished by the helper only); `go A 4` added. Tag `final-system` moved to the fix commit; the diff from the old tag touches only `src/label_blind.py`, `src/blind_weight_check.py` and tests, not the answering system. |
| 2026-12-30 | **FINAL Half B results scored (headline, exactly as scored):** pile 0.598, cited 0.309, MRR 0.540, wrongly refused 7 / 17 (8 by hand), 2 / 2 refused, Correct & supported 4 of 9 answered, harmful 1 of 19. 9.3 error analysis done (log Step 75). README results section drafted, waiting for Ayush. |
| 2026-12-30 | README final results committed (c30a687: "In short" summary checked against the scored files, "Dev-set results at a glance", Half A subsection trimmed). **Stage 8 deployment ON HOLD by Ayush's decision: no deployment for now**; README latency note and roadmap say so. |
| 2026-12-30 | **v2 starts (Ayush): multi-step questions.** v1 stays frozen at the git tag `final-system` (24c831b) and its results stay as recorded; every change from here goes toward v2. Fix 1 (page only, answers unchanged): on a clean refusal, the chips show the sections the model names in its "nearest" line when those were sent (else the top 3 by search), and that line gets the invalid / not-given check. Fix 2 (experiment): a "combine sections" prompt rule, its rule fixed and committed before building. |
| 2026-12-30 | **v2 fix 2 (`combine`) rule fixed before building (Ayush):** rule 3 only (Labour and Constitution rules); Stage A 56 practice calls (wrong refusals 19 or fewer, 8 / 8 refused, hidden relabel none worse and none newly harmful); Stage B 234 dev calls with B1-B3; the Prime Minister age question only as a reported example (4 calls). Fix 1 done (4e571fa, log Step 76). |
| 2026-12-30 | **Fix 1 changed (Ayush):** up to 5 refusal chips, the model's named sections (if sent) first, then search order, no repeats (da6a66b). **Fix 2 built and dry-checked:** practice prompts identical apart from the rules (19 / 19, 37 / 37); Stage A = 56 calls + 4 example calls. Log Step 77. |
| 2026-12-30 | **Fix 2 rule tightened before any run (Ayush):** gain requirements added to Stage A, all existing conditions kept: A1 wrong refusals fall by at least 2 (19 -> 17 or fewer), A4 at least 2 more Correct & supported than the baseline in the hidden relabel. No `combine` answer existed when this was committed. |
| 2026-12-30 | **v2 fix 2 (`combine`) FAILED A1:** wrong refusals 19 -> 18 (needs 17 or fewer); 8 / 8 refused; Constitution cited 0.543 -> 0.509; answers longer (Labour 60 -> 86 words, Constitution 144 -> 156). No relabel, no Stage B; `combine` stays optional, defaults unchanged. Reported example: the Prime Minister age question answered correctly under both filters (76 + 87, age 25). Fix 1 shipped as **v1.1** (tag; answering code and default prompts unchanged from `final-system`). Future: judge `combine` on a new sealed multi-step set. Log Step 78. |
