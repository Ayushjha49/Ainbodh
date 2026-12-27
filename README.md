# Ainbodh: cited answers from Nepal's laws

**Ainbodh** (ऐन *ain*, "Act" + बोध *bodh*, "understanding") lets you ask a plain-English question about two of Nepal's laws: the **Labour Act 2074 (2017)** and the **Constitution of Nepal 2072 (2015)**. It finds the relevant sections or Articles, and Gemini answers **only from that text**, with a citation after each fact. If the law does not answer the question, it says so instead of guessing.

![Ainbodh: an answer about who counts as the employer, with the cited definition, Section 2(m), highlighted in the law panel beside the answer](docs/screenshot.png)

Built from scratch in plain Python (no RAG framework), with a FastAPI backend and a React page. Every design choice below was measured.

> **Status: development-set numbers; blind evaluation in progress.** Every number below is measured on development sets that were also used for tuning, unless it says "blind". The first blind results are much lower than the dev set: Constitution retrieval Recall@10 **0.736** vs 0.906 (see [Blind check](#blind-check-the-dev-set-flatters-the-system)), and on 19 blind Labour questions the right section reached the model for **0.50** of gold sections vs 0.97 on the dev set (see [Blind check: Labour Act](#blind-check-labour-act-half-a-19-questions-run-once)). The **Labour Act** numbers are the main results. The **Constitution** was added later: its numbers come from a separate dev set and are a work in progress; only 15 of its answers are hand-labelled (a small sample). Final numbers will come from a blind set (see [Evaluation data](#evaluation-data)).

## Results at a glance: Labour Act

| What | Result (100 dev questions: 75 answerable, 25 not answered by the Act) |
|---|---|
| Right section among the 10 sent to the LLM (Recall@10) | **0.96** |
| Answers fully correct and supported (hand-labelled) | **48 of 73 answered = 66%** |
| Answers that could mislead a user (hand-labelled) | **2 of 100** |
| Questions the Act does not answer, correctly refused | **25 of 25** |
| Answerable questions wrongly refused | 2 of 75 |
| Latency per question, p50 / p95 | **3.0 s / 6.2 s** in the Stage 3 run (126 questions, laptop plugged in, Low Power Mode off): under the 10 s p95 target on this laptop. The earlier Stage 2 run gave 6.2 s / 11.8 s (100 questions, same laptop, power state not recorded). |
| Cost per 1,000 questions | $0.88 at the published paid price (runs on the free tier today) |

### Blind check: Labour Act, Half A (19 questions, run once)

19 of the 38 blind Labour questions, written by people who never saw the law or the system, were run once through the current system. The other 19 (Half B) stay sealed for the final evaluation. Nothing was changed because of these results.

| Labour Act, end to end | Dev set (126 questions, 101 answerable) | **Blind Half A (19, all answerable)** |
|---|---|---|
| Right section among the 10 sent (gold in pile) | 0.970 | **0.500** |
| Right section cited in the answer | 0.970 | **0.351** |
| MRR | 0.791 | **0.537** |
| Answerable questions wrongly refused | 2 of 101 | **8 of 19** |
| **Answers fully correct and supported (hand-labelled)** | 48 of 73 answered = **66%** (100-question run) | **2 of 11 answered = 18%** |
| Partly correct (true, but a key part missing) | 23 of 73 | **8 of 11** |
| Answers that could mislead a user (hand-labelled) | 2 of 100 | **1 of 19** |
| Latency p50 / p95 | 3.0 s / 6.2 s | 2.9 s / 6.2 s |

**These blind numbers are the honest before-numbers.** They come from the first and only run on these questions, labelled before and after it by reading the law (a re-check of all 19 labels after the run changed none). They are kept as they are; the questions are now used as a practice set for real wording, and any later number on them will be marked as a practice number. Final numbers will come from the other 19 Labour questions (Half B), which stay sealed.

- **The dev numbers do not describe real use.** On real questions only half of the needed sections reach the model, the model refuses 8 of 19, and only 2 of the 11 answers are complete.
- **Why the answers are only partly correct:** in 4 of the 8, every needed section was sent and cited, but the answer left out a key part (a prompt problem, like the one fixed for the Constitution); in the other 4, one needed section never reached the model (a search problem). The one misleading answer was built on a section that does not decide the case, because none of the 5 needed sections was sent.
- **Where the 8 refusals come from** (gold ranks checked without the LLM): in 4, no gold section reached the 10 sections sent (search misses, one of them just outside at rank 15); in the other 4, at least one gold section was sent but not all of them, and the model refused rather than answer in part.
- **The mix is harder:** 13 of the 19 are multi-section questions (8% of the dev set's answerable questions), many needing 3 to 6 sections; by question kind, gold in pile was 0.481 for general questions, 0.405 for personal ones and 0.778 for practical ones.
- **Caveats:** 19 questions is a small sample (one question moves a rate by about 0.05), labelled by one person. The text of 2 of the 19 questions was seen while building the run's tools; nothing was tuned on them.

The Constitution's numbers (dev set, in progress) are in [Constitution](#constitution-dev-set-in-progress).

## Examples (real answers from the evaluation runs)

**Q:** Can my employer move me from a full-time job to part-time work without asking me?
**A:** No, an employer may not employ a full-time worker in part-time work without his or her consent [Section 19].
This is information, not legal advice.

**Q:** Does my company have to provide a daycare or creche for workers' children?
**A:** The provided sections of the Labour Act do not answer this question.
The nearest sections are those regarding leave and general employer obligations, but they do not mention daycare or creche facilities.
This is information, not legal advice.

**Q (Constitution):** How soon must the police take someone they arrested in front of a judge?
**A:** Any person who is arrested must be produced before the adjudicating authority within twenty-four hours of the arrest, excluding the time necessary for the journey to such authority [Article 20].
This is information, not legal advice.

## How it works

Built without a RAG framework, so every step (chunking, retrieval, fusion, prompting, evaluation) is visible and measurable. The diagram shows the Labour Act; the Constitution goes through the same steps (Preamble, 308 Articles and 9 Schedules, split by Article and clause into 1,130 pieces).

```
Offline (run once)
  PDF ──> text per page ──> cleaned lines ──> 183 sections ──> 588 sub-section pieces ──> embeddings
          (PyMuPDF)         (site lines,      (a section       (labelled "Labour Act 2074 |
                             page numbers      starts only      Chapter | Section N: Title | Part k of n")
                             removed)          at "N+1.")

Per question
  question
    ──> fast search: bge-small-en-v1.5, dot product over 588 pieces ──> top 50 pieces
    ──> reranker: bge-reranker-base (cross-encoder) re-scores those 50
    ──> Reciprocal Rank Fusion of the two rankings ──> 10 different sections
    ──> gemini-3.1-flash-lite gets the full text of those 10 sections and the rules:
        use only these sections, cite [Section N], refuse with the exact sentence
        "The provided sections of the Labour Act do not answer this question."
    ──> answer with citations, or the refusal
```

**Which law is searched.** The user picks the Labour Act, the Constitution, or both. Each filter has its own citation style and refusal sentence:

| Filter | Citations | Refusal sentence |
|---|---|---|
| Labour Act | `[Section 42]` | "The provided sections of the Labour Act do not answer this question." |
| Constitution | `[Article 17]`, `[Schedule 5]`, `[Preamble]` | "The provided sections of the Constitution do not answer this question." |
| Both laws | `[Labour Act, Section 42]`, `[Constitution, Article 17]` | "The provided sections of the Labour Act and the Constitution do not answer this question." |

The Labour Act prompt is unchanged from before the Constitution was added: all 100 Labour prompts are text-identical, so the Labour baseline still holds.

Design choices, each measured on the development set:

- **Sub-section pieces for search, whole sections for the LLM.** Small pieces make search precise. But when the LLM saw only a piece, it sometimes saw the wrong half of a section, so it gets each section's full text.
- **One slot per section.** Ten pieces from the same section would waste the prompt on one rule.
- **Fusion instead of choosing.** The fast search and the reranker fail on different questions. Reciprocal Rank Fusion (score = Σ 1 / (60 + rank)) uses only ranks, so the two score scales never need matching.
- **The section text is never changed.** Cleaning and labels apply only to the copy used for search.

## Results in detail: Labour Act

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

Two runs on the same laptop (Apple Silicon Mac, models on its GPU, Gemini free tier). Every call was fresh (none from the cache), and retry waits are left out. Times are p50 / p95:

| Part | Stage 2 run (17 Dec 2026): 100 questions, power state not recorded | Stage 3 run (24 Dec 2026): 126 questions, plugged in, Low Power Mode off |
|---|---|---|
| Retrieval (fast search + reranker) | 3.0 s / 5.5 s | 1.8 s / 2.1 s |
| Gemini | 3.1 s / 9.1 s | 1.3 s / 4.1 s |
| **Whole question** | **6.2 s / 11.8 s** | **3.0 s / 6.2 s** |

- **Target: p95 under 10 s end to end, on the deployment hardware.** On this laptop the Stage 3 run meets it (6.2 s) and the Stage 2 run did not (11.8 s). The deployment hardware has not been measured yet.
- Part of the speed-up comes from the laptop's power state, not from the code: on battery in Low Power Mode, retrieval alone took about 9 s. Gemini's response times also vary from day to day.
- The reranker is most of the retrieval time (about 3.5 s in the Stage 2 run, 1.7 s in the Stage 3 run); the fast search takes milliseconds. The slow tail comes mostly from Gemini.
- Average prompt: 3,159 input tokens and 58 output tokens (thinking included). At the published paid price for gemini-3.1-flash-lite ($0.25 / 1M input, $1.50 / 1M output tokens, checked 15 Dec 2026), that is **$0.88 per 1,000 questions**. Input tokens are 90% of the cost.

### Known failures

| Question (row) | What goes wrong | Why |
|---|---|---|
| "Who counts as a labour under this law?" (8) | Wrongly refused | Section 2 (Definitions) is one 791-word piece, longer than the 512-token model limit, so most of it is never embedded. |
| "The owner says if I don't keep working for him without pay he will tell the police I stole from him." (83) | Wrongly refused | The user describes a situation; the law names it ("forced labour", Section 4). The search follows other words. |
| "I got this factory job through a manpower agency … the agency has no license. Who is actually my employer?" (94) | **Misleading answer** | Licence sections crowd out Section 66. The answer quotes the definition in 2(m) correctly but misses the rule that decides the case. |
| "Our company sells chemicals to factories. What paperwork must we give the factory owner?" (16) | **Wrong answer** | Cites the right section (72) but applies 72(2), which is about equipment manufacturers and installers, to a chemical supplier. |

Since this run: splitting Section 2 into one piece per definition fixed row 8 (Labour Recall@10 0.960 → 0.973 on the same 100 questions; with Gemini, wrongly refused 8, 83 → 83, 94: row 94 now refuses instead of misleading). Rows 83 and 94 needed the question rewritten into legal terms: see [Rewriting the question, and an agent](#rewriting-the-question-and-an-agent). The tables above are kept as the hand-labelled run.

## Constitution (dev set, in progress)

A separate development set of 108 questions (`eval/golden_constitution.csv`): 88 answerable (one or more gold Articles) and 20 the Constitution does not answer. Same pipeline and model. The first 60 questions are the original set; rows 61–108 were added later while reading the law, and turned out easier (Recall@10 1.000), so the first 60 are shown separately.

| Setting | Recall@10 / MRR, first 60 | All 108 |
|---|---|---|
| Fast search only | 0.812 / 0.661 | – |
| **Fusion, both lists counted equally (used)** | **0.906 / 0.710** | **0.949 / 0.748** |
| Fusion, reranker counted twice (tried, not kept) | 0.927 / 0.741 | 0.960 / 0.780 |

### Blind check: the dev set flatters the system

Counting the reranker twice looked better on this dev set (one more question found), so it was used for a while, with a rule fixed in advance: keep it only if, on the 37 blind Constitution questions, Recall@10 is not lower and MRR is higher. The blind questions were labelled by reading the law, and only retrieval was run on them (no Gemini).

| Blind Constitution questions (29 answerable) | Recall@10 | MRR |
|---|---|---|
| **Both lists counted equally (used)** | **0.736** | **0.586** |
| Reranker counted twice | 0.730 | 0.540 |

- **End to end on the same 37 blind questions** (first run, the honest before-numbers): the answers cite 0.543 of the gold Articles (dev set: 0.943), 11 of 29 answerable questions are wrongly refused (dev: 3 of 88), and 8 of 8 questions the Constitution does not answer are refused. In 8 of the 11 refusals, some or all of the needed Articles had been sent: the model refuses when the Articles answer only part of the question.
- **The weight of 2 was overfitted to the dev set.** It was picked after trying several weights on the questions it was scored on. On unseen questions it was worse, so every filter now counts both lists equally.
- **Real wording is much harder than the dev questions.** On the blind questions the right Article is in the 10 sections sent for **0.736** of gold Articles, against 0.906 on the first 60 dev questions and 0.949 on all 108. The dev questions were written while reading the law; the blind writers never saw it. Part of the gap is the mix (48% of the blind answerable questions need several Articles, against 19% in the first 60 dev questions), and 29 questions is a small sample (one question ≈ 0.03). **For real users, expect about 1 in 4 needed Articles to be missed**, which the model then has to refuse or answer without.

End to end with Gemini (Constitution filter, all 108, the system as it is now):

| Reranker weight | Gold in the 10 sections | Gold cited | Wrongly refused | Unanswerable, refused |
|---|---|---|---|---|
| **Equal (used)** | **0.949** | **0.943** | 3 of 88 (rows 7, 13, 54) | **20 of 20** |
| Reranker counted twice (dropped) | 0.960 | 0.955 | 2 of 88 (rows 7, 13) | 20 of 20 |

Only one outcome differs: row 54 (Article 45) is no longer found, so it is refused. All three wrong refusals are retrieval misses. Latency (plugged in, cache off): p50 2.7 s, p95 49.4 s; 6 of 108 Gemini calls took over 30 s and set the p95 (the same hanging calls as in the Labour timing run). The hand-labelled sample below was made on the earlier run; 8 of its 15 questions now get a slightly different set of Articles, so it is kept as a sample of that run.

### Answer quality: a small hand-labelled sample

15 answers, picked at random from real (not refused) answers, labelled by hand with the same rubric as the Labour Act. **15 is a small sample: read this as a direction, not a precise rate.**

| Prompt | Fully correct and supported | Partly correct | Harmful |
|---|---|---|---|
| Same rules as the Labour Act (Articles instead of Sections) | 2 of 15 | 13 | 0 |
| **Also asks for each cited clause's conditions, provisos and exceptions, and related clauses of the same Article (used)** | **8 of 15** | 7 | **0** |

- **Why the change:** the first answers were true but incomplete. Gemini answered from the clause that matched and left out its conditions and provisos, for example the right to a lawyer in Article 20(2) or the foreign-father proviso in 11(5). In 11 of 12 such answers the missing text was already among the Articles sent, so the fix was in the prompt, not the search.
- **Confirmed by a hidden relabel:** for the 6 questions whose label changed, both versions of the answer were mixed in random order and labelled again without knowing which prompt wrote them. All 12 labels came out the same: 6 of 6 fully correct with the new prompt, 0 of 6 with the old one.
- **The cost:** answers grew from 42 to 74 words on average, and the cost from $1.09 to $1.16 per 1,000 questions. Citations and refusals did not change. The Labour Act prompt is unchanged.

**Searching both laws** costs little on Labour questions: Recall@10 stays 0.960 (MRR 0.757), and 25 of 25 refusals stay correct. It costs more on Constitution questions (0.906 → 0.865), because the Labour Act's pieces compete in the same fast search and push the right Article down (in one question, from rank 1 to rank 56). Giving each law its own reranker candidates was tried and **rejected**: the reranker then put that Article first, but fusion still gave weight to its low fast-search rank. This is why the page starts on one law, never on both.

## Rewriting the question, and an agent

Five dev questions were missed because the right section never reached the reranker: Labour 83, 94 and 120, Constitution 7 and 13. The person's words and the law's words differ ("he will tell the police I stole" vs "forced labour"). The fix tried here: let Gemini rewrite the question into the law's words, search with both the question and the rewrite, and fuse the two rankings. Two ways of using it were measured against the current pipeline, each with a rule fixed **before** its results were seen.

**Retrieval with the rewrite** (free to check once the rewrites exist; all dev questions):

| Law | Search | Recall@10 | MRR |
|---|---|---|---|
| Labour (101 answerable) | question only (used) | 0.970 | 0.791 |
| | question + rewrite | 0.990 | 0.843 |
| Constitution (88 answerable) | question only (used then: reranker counted twice) | 0.960 | 0.780 |
| | question + rewrite | 0.972 | 0.859 |

No question lost a gold section. For questions the law does not answer, the rewrite assumes an answer exists, and about 3 of the 10 sections sent change.

**End to end with Gemini:**

| | Current pipeline | Always-on rewrite | Agent (rewrite only after a refusal, at most twice) |
|---|---|---|---|
| Target questions fixed (of 5) | – | **3** (Labour 83, 120; Constitution 7), but not stable: see below | 2 (Labour 83; Constitution 7) |
| Gold cited, Labour / Constitution (Constitution with the reranker counted twice, as then) | 0.970 / 0.955 | 0.990 / 0.966 | – (20-question build run only) |
| Questions the law does not answer, refused | 25/25, 20/20 | 25/25, 20/20 | 6 of 6 in the build run |
| Gemini calls per question | 1 | 2 | about 1.8 (predicted from the cache) |
| Labour retrieval time, p50 (plugged in, same session) | 1.7 s | 3.5 s (two searches) | 1.7 s, more after a refusal |

- **The agent stays optional.** Its rule needed at least 3 of the 5 targets. A refusal can only trigger a retry when the model refuses, so a confident answer built on the wrong rule (Labour 120) is never retried; and a second rewrite still did not find the Act's own words for 94 ("main employer", "labour supplier"). All 5 targets were in the 20-question build run, so the full run (about 426 calls) could not change the result and was not made.
- **Always-on rewrite stays optional too.** Its rule: no answer worse than before and none harmful, in a hidden relabel of every answer whose citations or outcome changed (16 questions; both versions mixed in random order, run not shown). Three got better (Labour 83, 120; Constitution 7), but one got worse (Constitution 82 left out one of three options in Article 232(3)), and two were harmful (below). It also costs a second Gemini call and doubles retrieval time.
- **The rewrite's fixes do not repeat reliably.** A second run with freshly made rewrites (all 126 Labour questions) lost the fixes for 83 and 120: the saved rewrites had lifted their gold sections only to ranks 10 and 9, and the fresh ones to 13 and 11, just outside the 10 sections sent. A fix that depends on one draw of an LLM rewrite is not a stable fix.
- **Latency of that live run** (plugged in, Low Power Mode off, cache off): p50 5.75 s, p95 125 s. 11 of 252 Gemini calls (4%) hung until the 120 s limit; they alone set the p95. Without those questions, p95 is 21.4 s, still over the 10 s target.
- **The current pipeline remains the default.** Both modes stay in the code (`eval_answers.py ... rewrite` and `... agent`).

**What the relabel found in the current pipeline:** its answers to **Labour 78** and **Constitution 59** are harmful, although both cite the right section and the automatic metrics scored them as fully cited. Neither had been hand-labelled before (the later runs were only sampled; the "2 of 100" above is the Stage 2 run).
- Labour 78 (an employer slapped a worker): it says assault by "an employer (or their representative)" is an unfair labour practice. Section 92(2)(g) says only "any employer". (The rewrite's answer instead credited the Labour Office with a power that Section 163(1)(f) gives to the Department.)
- Constitution 59 (going straight to the Supreme Court): it says the Court's power applies only "if no other remedy has been provided". In Article 133(2) that condition belongs to "any other legal right", not to fundamental rights.

Both are misreadings of a section that was retrieved correctly, so the next fix belongs in the answer prompt, not in retrieval.

## Evaluation data

- **Labour development set** (`eval/golden_set_draft.csv`): 100 questions in everyday words (26 more were added later; the Labour results above use the first 100): 67 with one gold section, 8 with several, and 25 that the Act does not answer and must be refused. Each label was checked by reading the section and searching the whole Act, never by using the system. The questions were written while reading the law, so their wording may be closer to the Act than real users' questions. Final numbers come from a blind set of 75 questions written by four people who never saw the law or the system.
- **Constitution development set** (`eval/golden_constitution.csv`): 108 questions, labelled the same way against the official text. A `gold_all` column in both sets marks questions the other law also answers, for scoring "both laws".
- **Blind set** (`eval/blind/`): 75 questions, 38 about the Labour Act and 37 about the Constitution. The Labour Act questions are split at random into two halves of 19. One half is run once for an interim result; the other stays untouched until the final evaluation. The system is never run on blind questions during development.
- **Source texts** (see `sources.csv`): the Labour Act 2074 is an unofficial English translation from FAOLEX and may lack later amendments. The Constitution is the official English text from the Nepal Law Commission, with the First (2016) and Second (2020) Amendments.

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

### Web app (Ainbodh)

The web app is a FastAPI server (`src/api.py`) and a React page (`frontend/`, React + Vite + TypeScript + Tailwind). The models load once when the server starts (about 15 s).

What the page does:
- A start screen with the law picker inside the search box and example questions for each law. The page remembers the law you last chose.
- Answers with citation buttons that name the place in the law, like "77(5)" or "Sec. 31", and source cards with the same labels. Clicking one opens the law text in its paragraphs, with the cited sub-section highlighted. On wide screens the law sits beside the answer; on smaller screens it opens over the page.
- Refusals look calm, not like errors. They say the search found no answer (the law may still cover it in another section), show the closest sections it found, and offer to search both laws instead.
- Several questions in one thread (kept in memory only; each question is answered on its own, without the earlier ones), dark mode (starts from your system setting), and a layout for phones.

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

Questions are never logged or saved. They are sent to Google's Gemini API to generate the answer. Questions over 500 characters are refused, and a daily limit (`DEMO_DAILY_LIMIT` in `src/config.py`) protects the Gemini quota. The API key stays on the server.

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
| `python src/rewrite_queries.py check act=labour` | Retrieval with the question alone vs question + saved rewrite (making the rewrites: same command without `check`, 1 call per question) | 0 |
| `python src/eval_answers.py 10 gemini-3.1-flash-lite rewrite` | Always-on rewrite, using the saved rewrites (`rewrite_live` makes them live, to time the whole question) | 1 per question (2 live) |
| `python src/eval_answers.py 10 gemini-3.1-flash-lite agent` | The agent (`subset=build` for its 20 build questions) | 1 to 5 per question |
| `python src/time_retrieval.py act=labour` | Times the normal and the rewrite search without Gemini, and prints the power state | 0 |
| `python -m pytest` | Tests | 0 |

**Legacy (the older Gradio demo, replaced by the web app above):**

| Command | What it does | Gemini calls |
|---|---|---|
| `python src/app.py` | The Gradio demo for the Labour Act (logic in `src/demo.py`; needs `pip install gradio==6.34.0`) | 1 per question |
| `python src/make_space.py` | Builds the folder for that demo's Hugging Face Space (`../nepal-law-rag-space`); the Space is paused | 0 |

**Development tools** (small scripts used while building; no Gemini calls; most read only the Labour Act):

| Command | What it does |
|---|---|
| `python src/where_is_gold.py 15 83 94` | How deep in the fast-search results the right section is, for chosen questions |
| `python src/try_reranker.py 15 75 86` | Where the right section ranks before and after reranking, for chosen questions |
| `python src/peek.py 45` | Prints one Labour Act section with its chapter and pages |
| `python src/random_section.py 5` | Picks random Labour Act sections not yet used in the dev set, for writing new questions |
| `python src/show_answer.py 12` | Prints one answer from an early saved run (top 5 sections) |
| `src/scratch/` | Early one-off scripts kept for the record (first embedding and search tests, model list) |

The processed sections and the embeddings are already in `data/`, so the offline pipeline is only needed to rebuild them:

```bash
python src/extract.py        # PDF -> text per page
python src/clean.py          # remove site lines and page numbers, join split lines
python src/split.py          # 183 sections
python src/prepare.py        # search labels; the original text stays unchanged
python src/make_pieces.py    # 588 pieces (sub-sections; Sections 2 and 94 split per lettered item)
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

1. Fix misreadings in the answer prompt (Labour 78, Constitution 59): the right section is found but a word is added or a condition is attached to the wrong part.
2. Constitution: close the gap between dev and blind retrieval (0.906 vs 0.736) without tuning on the blind questions, hand-label more answers for a faithfulness rate, and fix "both laws" retrieval (the fast search's ranking holds back the right Article).
3. More Acts: the Consumer Protection Act and the Privacy Act.
4. Docker, CI and a public deployment of the web app, with p95 measured against the 10 s target.
5. Final numbers on the blind set.

## Disclaimer

This is information, not legal advice. Ainbodh is not an official government service. The Labour Act answers are based on an unofficial English translation that may not include later amendments.
