# Learning log: Ainbodh (Nepal Law RAG)

One entry per step. For each step: what we did, why, the problem, the fix, and how I would explain it in an interview.

---

## Earlier steps (summary from the first chat)

These were done before this log started. One line each.

1. **Government sites unreachable.** They timed out from my network. Fix: downloaded the 11 Acts from international mirrors (FAOLEX, ICNL, Wayback Machine and others).
2. **Section number alone on a line.** PyMuPDF put "12." on one line and the title on the next. Fix: `clean.py` joins marker-only lines to the next line.
3. **"Section 151." bug.** A cross-reference broke across lines and looked like a new section. Fix: a marker right after words like "section" or "chapter" belongs to the previous sentence.
4. **Fake section starts.** Fix: the expected-next-number rule in `split.py` (after section N, only "N+1." can start a new section). Getting 183 sections with no gaps proves nothing was skipped.
5. **Law text must stay exact.** Fix: keep the original `text` untouched, and make a separate cleaned `text_for_embedding` for search.
6. **Finding is not answering.** The search can find a related section that does not contain the answer. Fix: the prompt tells Gemini to refuse when the answer is not in the given sections.
7. **512-token limit.** Eight long sections are cut off by the embedding model. Not fixed yet, but noted.
8. **Answer hidden inside a big section.** Fix: cut sections into sub-section pieces (547 pieces). The example question moved from rank 7 to rank 1.
9. **Wrong labels in the golden set.** 6 of the first 10 "not in Act" questions were actually answered by the Act. Fix: check every label by reading the section, never by using the search system.
10. **Gemini free-tier limits.** Fix: use `gemini-3.1-flash-lite`, and always use the same model when comparing two settings.
11. **Pieces can show Gemini the wrong half of a section.** Rows 30 and 37 were wrongly refused with 5 pieces. Tackled in Step 2 below.

---

## Step 1: Set up git (5 Dec 2026)

**What we did:** `git init`, renamed the branch to `main`, added `.DS_Store` to `.gitignore`, then made the first commit (`92f9ee7`, 45 files).

**Why:** git keeps save points (commits) of the project. Before changing working code, we want a save point we can go back to. Commits stay on my Mac. Nothing goes to GitHub until I run `git push`.

**Words I learned:**
- *commit*: a save point with an ID.
- *staging area*: the "cart" of files to save (`git add`).
- *branch*: a named line of history.
- *`.gitignore`*: a list of files git must never save.

**Problem:** `git commit` opened the vim editor and left a "swap file" behind, so vim showed a warning screen I could not get out of.

**Fix:** closed the terminal, ran `pkill vim`, deleted the swap file, checked with `git log` that nothing was saved by accident, then committed with `-m "message"` on one line.

**Safety check:** `.env` (my API key) did not appear in `git status`, so it can never be uploaded by mistake.

**Interview version:**
I version-controlled the project from the start and made sure secrets are excluded with `.gitignore`, so the API key can never leak into the history.
Every experiment gets its own commit, so each result can be traced back to the exact code that produced it.

---

## Step 2: Experiment: give Gemini whole sections instead of pieces (5 Dec 2026)

**What we did:** added a `whole` switch to `src/eval_answers.py`. The search still runs on small pieces. But for each piece found, Gemini gets the whole section it belongs to, each section only once.

Run with: `python src/eval_answers.py 10 gemini-3.1-flash-lite whole`
Results saved to: `eval/answers_gemini-3.1-flash-lite_top10_whole.json` (the old results file is untouched).

**Why:** pieces are good for finding answers, but sometimes Gemini got the wrong part of the right section. Example: for "careless damage", it got the "intentional damage" rule of Section 131.

**Fair test:** same 60 questions, same model (`gemini-3.1-flash-lite`), same top 10 pieces. Only one thing changed: what Gemini reads. I checked that the search found the same sections for all 60 of 60 questions in both runs.

**Results:**

| Setting | Right section in pile | Right section cited | Wrongly refused | No-answer refused correctly |
|---|---|---|---|---|
| Pieces | 0.958 | 0.938 | 3 (15, 18, 41) | 12 of 12 |
| Whole sections | 0.958 | 0.958 | 2 (15, 41) | 12 of 12 |

**What changed, in the actual answers:**
- Row 18 (inspector stopped work): before, a refusal. After, a correct answer (apply within 7 days, decided within 15 days, Section 77(5) and 77(6)).
- Row 37 (careless damage): before, a **wrong** answer about intentional damage that still got full marks, because it cited Section 131. After, the correct careless-damage rule (Section 131(3)).
- Row 30 (pay during strike): before, only half the rule. After, both halves (half pay if legal, no pay if illegal).

**Cost:** Gemini reads about 1,490 words per question instead of about 510 (an estimate), so roughly 3 times more text. That means slower answers and higher cost on a paid plan.

**Problems found:**
1. My "cited" metric only checks that the right section number appears. It gave full marks to a wrong answer (old row 37). I need a faithfulness check: read answers by hand to see if they are actually true.
2. Rows 15 and 41 still fail because the search never finds the right section. Whole mode cannot fix that. They need better search (hybrid search, reranker).

**How far to trust it:** a one-question difference in the score, from one run. But reading the answers shows clearly better answers in three rows.

**Interview version:**
I search over small sub-section pieces for precision, but give the LLM the full parent section for context. This fixed answers where the model saw the wrong half of a section, without hurting refusals (12 of 12 still correct), at about 3 times the prompt size.
It also showed me that "cited the right section" is a weak metric: one answer cited the right section but stated the wrong rule, which is why I am adding a hand-checked faithfulness review.

---

## Step 3: Experiment: one slot per section (6 Dec 2026)

**What we did:** added a `unique` mode to `src/eval_answers.py`. The search takes the top 30 pieces, walks down the list best first, and keeps only the first piece of each section until it has 10 different sections. Gemini still gets whole sections. Also fixed the "Recall@5" label in `src/eval_retrieval.py` (it now prints Recall@10, built from `recall_k`).

Run with: `python src/eval_answers.py 10 gemini-3.1-flash-lite unique`
Results saved to: `eval/answers_gemini-3.1-flash-lite_top10_unique.json`

**Why:** for row 15, all 10 search slots were filled by pieces of only two sections (52 and 53), so other sections never got a chance. Duplicates waste slots. In the `whole` run, Gemini saw only about 7 different sections per question on average, not 10.

**Bug found on the way:** my two scripts measured different searches. `eval_retrieval.py` already kept one piece per section (Recall@10 = 0.979), but `eval_answers.py` kept duplicates (right section in pile = 0.958). So my retrieval score described a slightly better search than the one Gemini actually got. Lesson: the evaluation must use exactly the same retrieval as the real system.

**Measure first:** before spending Gemini calls, I ran `eval_retrieval.py` to predict the result. It showed row 41 found at rank 9 (so this change should fix it) and row 15 still missed (so this change cannot fix it).

**Fair test:** same 60 questions, same model, same top 10, whole sections in both runs. Only the duplicate removal changed.

**Results:**

| Setting | Right section in pile | Right section cited | Wrongly refused | No-answer refused correctly | Section text per question |
|---|---|---|---|---|---|
| Pieces | 0.958 | 0.938 | 3 (15, 18, 41) | 12 of 12 | about 510 words (estimate) |
| Whole sections | 0.958 | 0.958 | 2 (15, 41) | 12 of 12 | 1,489 words |
| Whole + one per section | 0.979 | 0.979 | 1 (15) | 12 of 12 | 2,075 words |

Full prompt length (measured for the first time): 2,163 words on average, 3,312 at most.

**What changed in the answers:** row 41 (working on the weekly day off) went from a refusal to the correct answer: substitute leave within twenty-one days [Section 42].

**Cost:** about 40% more section text than the `whole` run (10 different sections instead of about 7).

**Still failing:** row 15. Section 163 is not in the top 10 different sections. It needs a better search, not a different prompt.

**Words I learned:**
- *Recall@10*: (right sections found in the top 10) / (right sections needed).
- *Reciprocal rank*: 1 / (position of the first right section), or 0 if missing. Rank 1 gives 1.0, rank 2 gives 0.5, rank 9 gives 0.11.
- *MRR*: the average reciprocal rank over all answerable questions. Example: ranks 1, 2 and 9 give (1.0 + 0.5 + 0.11) / 3 = 0.54.

**How far to trust it:** these fixes were chosen after looking at these same failures, so the 60-question set now flatters the system. With only one failure left, this set cannot guide more experiments. Next: grow the golden set with harder questions, and keep a separate blind test set for the final numbers.

**Interview version:**
I found that my retrieval metric and my end-to-end evaluation were using slightly different retrieval logic, so I aligned them. Then I removed duplicate sections from the top 10, which raised end-to-end recall from 0.958 to 0.979 and fixed one more wrong refusal, at about 40% more prompt text.
Because I tuned on the same questions I measured on, I treat these as development numbers, and the final numbers will come from a separate blind test set.

---

## Step 4: Grow the golden set from 60 to 100 questions (6 Dec 2026)

**What we did:** added 40 questions (rows 61 to 100), each about a section not used before:
- 16 normal single questions
- 6 "needle in a list" questions (the answer is one item in a long list or definition): rows 71, 78, 83, 89, 92, 97
- 5 multi questions
- 13 not_in_act questions

8 of them are written very casually, the way people really type: rows 61, 63, 69, 71, 82, 85, 89, 97.

New totals: 67 single, 8 multi, 25 not_in_act.

Also: `random_section.py` now reads the "already used" sections straight from the golden set, instead of from a hand-typed list (which was out of date: 16 sections listed, 42 really used).

**Why:** after Step 3, only one failure was left. The old 60 questions were also the ones we had looked at while tuning, so they flattered the system. We needed new, harder questions to find new weaknesses.

**How the labels were checked:** read each section and wrote the reference answer only from its text. Searched the whole Act for each question's key words, to make sure no other section also answers it (this turned the pregnancy question into a multi, 6;81). For not_in_act questions, searched for all likely words and found no real answer.

**Results (one slot per section, whole sections, gemini-3.1-flash-lite, top 10):**

| Questions | Recall@10 | MRR | Wrongly refused | No-answer refused correctly |
|---|---|---|---|---|
| Old 60 (48 answerable) | 0.979 | 0.733 | 1 (15) | 12 of 12 |
| New 40 (27 answerable) | 0.889 | 0.646 | 2 (83, 94) | 13 of 13 |
| All 100 (75 answerable) | 0.947 | 0.702 | 3 (15, 83, 94) | 25 of 25 |

Average prompt length: 2,211 words.

**The new failures and why:**
- Row 83 (threat to call the police unless I keep working unpaid; Section 4, forced labour): the question describes a situation, the law names the idea. The search followed the word "stole" to Section 131.
- Row 94 (manpower agency without a licence; Section 66): seven license sections from the same chapter filled the list. Same pattern as row 15.
- Row 86 (complaint to the boss; Sections 113 and 114): found 114, missed 113. "Unpaid benefits" pulled in Section 148 first.
- Row 75 (pregnant, lighter work, pay cut; Sections 81 and 6): found 81, missed 6, because the pay rule hides in a section about discrimination. Gemini answered half and honestly said the rest was not in the given sections.

**Two failure patterns:** (1) the general topic crowds out the specific rule (rows 15, 94, 86), and (2) the user describes a situation while the law uses a legal name for it (rows 83, 75).

**Problem:** These 40 questions were written after reading the law, so they may still be easier than real users' questions.

**Fix:** the final blind test set will be written by people who never saw the law or the system.

**Interview version:**
When my development set got close to perfect, it was extended from 60 to 100 questions with harder cases. Recall@10 on the new questions was 0.889 versus 0.979 on the old ones, which showed the old set was flattering the system.
Reading the failures showed two patterns: general topics crowding out the specific rule, and users describing a situation while the law uses a legal term. That told me which retrieval fix to try next.

---

## Step 5: Recall curve and "where is the gold section?" (8 Dec 2026)

**What we did:** added a recall curve to `src/eval_retrieval.py` (Recall@10, @15, @20, @30, each section counted once), and a helper `src/where_is_gold.py <ids>` that shows how deep the right section sits in the fast search: its rank among all 547 pieces, and its rank among different sections.

**Why:** before trying a fix, I wanted to know *how far* the missed sections were from the top 10. A section at rank 12 needs a small push; a section at rank 60 needs a different idea.

**Results (fast search only, 100 questions, 75 answerable):**

| Recall@10 | Recall@15 | Recall@20 | Recall@30 |
|---|---|---|---|
| 0.947 | 0.973 | 0.973 | 0.973 |

| Row | Gold section | Best piece rank (of 547) | Rank as a different section |
|---|---|---|---|
| 8 | 2 | 5 | 5 (found) |
| 75 | 6 | 16 | 11 |
| 86 | 113 | 20 | 15 |
| 15 | 163 | 32 | 14 |
| 94 | 66 | 58 | 33 |
| 83 | 4 | 114 | 59 |

**What it showed:**
- Two misses (75, 86) sit just outside the top 10. Taking 15 sections would catch them, but the prompt would grow by about 50%.
- The piece rank decides whether a reranker *can* help, because the reranker only re-sorts the top 50 pieces. Rows 75, 86 and 15 are inside that window. Rows 94 (piece 58) and 83 (piece 114) are outside it, so no reranker over 50 pieces can rescue them.

**Problem:** "take more sections" is the cheap fix, but it costs prompt size and does nothing for rows 83 and 94.

**Fix:** use this map to choose the next experiment: a reranker for the near misses (Step 6), and something that changes the *query* for the deep misses (planned: query rewriting).

**Interview version:**
Before changing retrieval, I measured how deep each missed answer was ranked. That told me which misses a reranker over the top 50 candidates could fix, and which needed a different idea, like query rewriting.
I chose the fix from that measurement, not by trying things at random.

---

## Step 6: Experiment: cross-encoder rerankers (8 Dec 2026)

**What we did:** added a `rerank [model]` mode to `src/eval_retrieval.py`. Fast search takes the top 50 pieces; a cross-encoder reads the question and each piece *together* and gives a new score; we sort by that score and keep each section once. `src/try_reranker.py <ids>` shows before/after for chosen rows. Tried two rerankers: `cross-encoder/ms-marco-MiniLM-L-6-v2` (small) and `BAAI/bge-reranker-base` (larger).

**Why:** the fast search (bi-encoder) turns the question and the piece into vectors *separately*, so it matches topics well but misses details. A cross-encoder sees both texts at once and can judge "does this piece answer this question?". Rows 15, 75 and 86 were near misses (Step 5), which is exactly what a reranker should fix.

**Fair test:** same 100 questions, same pieces, same embeddings, no Gemini. Only the ordering changed.

**Results:**

| Setting | Recall@10 | MRR | Misses |
|---|---|---|---|
| Fast search only | 0.947 | 0.702 | 15, 75 (half), 83, 86 (half), 94 |
| + MiniLM reranker | 0.913 | 0.755 | 8, 30, 54, 83, 86, 94, 96 (half) |
| + bge-reranker-base | 0.940 | 0.755 | 8, 30, 83, 94, 96 (half) |

**What changed:**
- bge-reranker-base fixed rows 15 (Section 163, now rank 1), 75 and 86, and raised MRR from 0.702 to 0.755: right sections moved higher.
- But it *lost* rows 8, 30 and 96 (half), which the fast search had found. Recall went down a little.
- Row 8 is interesting: the fast search has Section 2 at rank 5, but both rerankers push it out. Section 2 is one 791-word piece, and the reranker also reads at most 512 tokens, so it likely never sees the definition the question asks about.
- MiniLM was worse than bge on recall (0.913): it lost more rows (30, 54, 86, 96).

**Problem:** a reranker is not a pure improvement. It fixes some questions and breaks others, so replacing the fast search with it trades one set of failures for another.

**Also found:** `eval_retrieval.py` uses MiniLM unless you name a reranker, while `eval_answers.py` always uses bge-reranker-base. Easy to compare the wrong things by accident. To be fixed by defining the reranker in one place (plan, Stage 1).

**Fix:** keep both opinions instead of choosing one (Step 7).

**Interview version:**
I added a cross-encoder reranker over the top 50 candidates. It raised MRR from 0.70 to 0.76 and fixed three near misses, but it also dropped sections the first-stage search had found, so recall fell slightly.
That showed me a reranker is a trade-off, not a free win, which led me to fuse both rankings instead.

---

## Step 7: Experiment: Reciprocal Rank Fusion (RRF) (8 Dec 2026)

**What we did:** added an `rrf [model]` mode to `src/eval_retrieval.py`. We keep two ranked lists of sections, the fast search (over all pieces) and the bge reranker (over the top 50 pieces), and give each section a fused score:

score(section) = 1 / (60 + rank in list 1) + 1 / (60 + rank in list 2)

A section missing from a list gets nothing from that list. Then we sort by the fused score and keep the top 10.

**Worked example:** a section at rank 5 in the fast search and rank 1 in the reranker scores 1/65 + 1/61 = 0.0154 + 0.0164 = 0.0318. A section at rank 1 in the fast search but rank 20 in the reranker scores 1/61 + 1/80 = 0.0164 + 0.0125 = 0.0289. Doing well in both lists beats being first in only one.

**Why 60:** the constant keeps the top ranks from dominating. With 60, rank 1 and rank 10 differ only a little (1/61 vs 1/70), so a section that both lists agree on wins. This is the usual value from the original RRF paper. We did not tune it, so as not to overfit 100 questions.

**Why:** Step 6 showed the two searches fail on *different* questions. Fusion uses ranks only, so the two very different score scales (cosine similarity vs reranker logits) do not need to be matched.

**Fair test:** same 100 questions, same pieces, no Gemini.

**Results:**

| Setting | Recall@10 | MRR | Single R@10 | Multi R@10 | Misses |
|---|---|---|---|---|---|
| Fast search only | 0.947 | 0.702 | 0.955 | 0.875 | 15, 75 (half), 83, 86 (half), 94 |
| bge-reranker-base | 0.940 | 0.755 | 0.940 | 0.938 | 8, 30, 83, 94, 96 (half) |
| **RRF (both)** | **0.960** | **0.766** | 0.955 | **1.000** | 8, 83, 94 |

**What changed:** RRF kept the reranker's fixes (15, 75, 86), and won back 30 and 96. It has the best Recall@10 and the best MRR of all settings, and every multi question now has all its gold sections.

**Still failing, and why:**
- Row 8 (Section 2): the reranker ranks the long definitions piece low, and that pulls it out of the fused top 10. Fix planned: split Section 2 into one piece per definition.
- Row 83 (Section 4, forced labour): piece rank 114. The question describes a situation; the law uses a legal term. Fix planned: query rewriting.
- Row 94 (Section 66): piece rank 58, just outside the reranker's 50 candidates, and licence sections crowd it out.

**How far to trust it:** the gain over fast search is about one question in recall (0.947 to 0.960) and a clear gain in MRR. These are development numbers: I looked at these same questions while choosing the fix.

**Interview version:**
Because the embedding search and the cross-encoder failed on different questions, I fused their rankings with Reciprocal Rank Fusion. It got the best of both: Recall@10 0.96 and MRR 0.77, better than either alone, with no score calibration needed.
The three remaining misses each have a known cause, long definitions, legal-term mismatch and topic crowding, and each has a planned fix.

---

## Step 8: RRF end to end with Gemini, 100 questions (11 Dec 2026)

**What we did:** finished the full run `python src/eval_answers.py 10 gemini-3.1-flash-lite rrf`. It had stopped at question 14 on Gemini 503 (overload) errors. First I replaced the fixed 30-second retry with **exponential backoff**: wait 1, 2, 4, then 8 minutes on a 503, then stop. A 429 (quota used up) still stops at once, because waiting cannot fix it. The run resumed from question 15 and finished with no errors.

**Why:** Step 7 showed RRF is the best retrieval. The question here: does better retrieval give better *answers*?

**Fair test:** same 100 questions, same model (`gemini-3.1-flash-lite`), top 10 different sections, whole sections in both runs. Only the retrieval changed (`unique` fast search vs RRF).

**Results:**

| Setting | In pile | Cited | Wrongly refused | No-answer refused | Avg prompt words |
|---|---|---|---|---|---|
| `unique` (fast search) | 0.947 | 0.947 | 3 (15, 83, 94) | 25 of 25 | 2,211 |
| `rrf` | **0.960** | **0.960** | 2 (8, 83) | 25 of 25 | 2,272 |

**Every flipped question, read by hand:**
- Row 15 (provident fund not deposited): refusal → **correct** answer: complain to the Office, which can order double compensation [Section 163(2)(d)].
- Row 75 (pregnant, lighter work, pay cut): half → **full** correct answer. Section 81 for lighter work, plus Section 6: no pay cut.
- Row 86 (complaint to the boss): half → **full** correct answer. 15 days [Section 113], then the Office [Section 114].
- Row 8 (who counts as a labour): correct → **refused**. RRF dropped Section 2 from the pile (the long definitions piece; see Step 7).
- Row 94 (unlicensed manpower agency): honest refusal → **misleading answer**. Section 66 was still not in the pile, but Section 2 now was. Gemini quoted Section 2(m), "employer … includes a labour provider in the case of a labour supplied pursuant to this Act", and implied the agency is the employer. But 2(m) covers *licensed* supply. For an unlicensed agency, Section 66 says the worker is deemed a labour of the **main** employer. The quote is real; the conclusion is wrong.

**Problem:** by our metrics, row 94 looks like an improvement ("no longer wrongly refused"). In reality, an honest refusal became a confident, misleading answer. "Refused or not" and "cited the gold section" cannot see this. This is the second time (after old row 37) that a metric rewarded a wrong answer.

**Decision:** keep RRF as the new baseline. By the plan's rule, the end-to-end gain is only one question net, so RRF stays only if its retrieval MRR gain holds, and it does (0.766 vs 0.702). Three answers got clearly better (15, 75, 86); two got worse (8, 94).

**What it costs:** about 3% more prompt words (2,272 vs 2,211), and the reranker runs on every question (timing not measured yet; planned in Stage 2).

**What we learned:** a refusal is a *safe* failure; a wrong answer is a *harmful* one. The evaluation must tell them apart, so a faithfulness check is the next priority (Stage 2), with row 94 in the hand-check sample.

**Interview version:**
Fusing embedding search with a cross-encoder raised end-to-end recall from 0.947 to 0.960 and fixed three answers, with all 25 unanswerable questions still refused.
Reading every changed answer showed that one honest refusal had become a misleading answer that my metrics scored as an improvement, which is why I added a faithfulness evaluation before running more experiments.

---

## Stage 0 checkpoint: corrections to my own understanding (15 Dec 2026)

Things I mostly had right, but sharpened in the check questions:

- **RRF gives up confidence.** It keeps only the order of each list. A reranker gap of +9 vs -8 counts the same as +1.1 vs +1.0. That is the price of needing no score calibration. RRF still has one setting (k = 60); we just did not tune it.
- **Faithful is not the same as correct.** Row 94 quoted Section 2(m) accurately, so it is *faithful* to its cited text, but it is *wrong*: Section 66 is the rule for unlicensed agencies. A hand-check must compare against the reference answer and the gold section too, not only the cited text.
- **Which numbers are noisy.** Retrieval is deterministic: running `eval_retrieval.py` twice gives the same numbers, so "single run" is not a source of noise there. It is for Gemini answers (measured in Stage 2.4).
- **Blind-set size sets the error bar.** With about 40 Labour blind questions, one question is about 2.5 points of recall. Blind 0.88 vs dev 0.96 is a real gap, but "8 points" is not a precise number.
- **Looking at blind failures uses them up.** Once I design a fix after reading blind failures, that blind score is no longer clean. That is why the Labour blind set is split: Half A for the MRV README, Half B untouched until the final run.

**Interview version:**
My development numbers are optimistic because I tuned on those questions and they were written while reading the law, so I keep a blind set written by people who never saw the law or the system, and only report final numbers from it.
I also learned to separate faithfulness from correctness: an answer can quote the law accurately and still apply the wrong rule.

---

## Step 9: Shared modules, tests and a regression check (Stage 1, 15 Dec 2026)

**What we did:** moved every part of the pipeline into one module each, and made the scripts thin runners on top:

| Module | Job |
|---|---|
| `config.py` | paths, model names, k values (the reranker is named here only) |
| `corpus.py` | load pieces, sections, vectors, golden set |
| `retrieval.py` | fast search, reranker, `rrf_fuse`, and `Retriever.search(question, mode)` for modes pieces / dense / rerank / rrf |
| `prompting.py` | the rules text and the two prompt builders |
| `llm.py` | Gemini call with backoff on 503, a response cache, token and time counts |
| `metrics.py` | recall, reciprocal rank, refusal check, cited sections |
| `pipeline.py` | `answer_question` = retrieve → prompt → LLM, with a dry-run mode |

`eval_retrieval.py`, `eval_answers.py` and `answer.py` now all call these modules. Old exploration scripts moved to `src/scratch/`. 32 pytest tests use toy data and fake models, so they never download a model or call Gemini.

**Why:** the RRF logic was written twice (once in each eval script), and the two scripts used different rerankers by default. That kind of drift caused the Step 3 bug. With one copy, the eval and the app cannot disagree.

**How we checked that nothing changed (regression):** before touching the code, I saved the old script's per-question rankings for all three retrieval modes. Then I compared:

| Check | Result |
|---|---|
| Retrieval rankings, fast search / rerank / RRF (top 10 and full ranking, 100 questions each) | 100 / 100 identical in every mode |
| Retrieval printed output, fast search | identical line for line |
| Saved Gemini runs, dry run (sections sent + prompt length per question) | rrf 100/100, unique 100/100, whole 60/60, pieces top10 60/60, pieces top5 60/60, gemini-3.5-flash 20/20 |
| Scores recomputed from saved answers | equal to the tables above (rrf 0.960 / 2 wrong refusals / 25 of 25) |
| `answer.py` rows 15 and 41 | same 10 sections and prompt lengths as the eval |

**Problems:**
- The regression showed that the log's average prompt lengths were cut off, not rounded (2,210.64 written as 2,210). Fixed in Step 8 above. Every per-question count was identical, so no code change caused it.
- `eval_retrieval.py rrf` without a model name used to run MiniLM. It now runs bge-reranker-base (from `config.py`), the one every logged result used. An old command without a model name now gives a different, correct number.
- Not yet checked: a real Gemini call through the new `llm.py`. Everything was tested with a fake client.

**Design choices:**
- The cache key is (model, temperature, rules, prompt): everything that can change the answer. Changing the rules is a new experiment, so it must not reuse old answers. Temperature was missing at first; I caught it at the checkpoint, before the temperature=0 experiment in Stage 2.4 could silently reuse default-temperature answers. The cache is on by default; the noise floor run (Stage 2.4) must turn it off.
- Run metadata (git commit, uncommitted changes in code/data/golden set, model, temperature, mode, k, embedding model, reranker, date) is saved with every answer, not once per file, because a resumed run can be on a newer commit. Temperature, reranker and embedding model were added at the checkpoint: the commit already fixes them, but writing them out makes each answer readable on its own.
- The heavy libraries are imported inside the model-loading functions, so the tests run in about a second.

**Interview version:**
I refactored the pipeline into small shared modules so the evaluation and the app run exactly the same code, and proved the refactor changed nothing by comparing all 100 per-question rankings and prompts before and after.
The tests use fake models and a fake LLM client, so they run in a second and never touch the network.

---

## Step 10: Citation regex (Stage 2.1, 15 Dec 2026)

**What we did:** collected every citation form in all six saved answer files, wrote tests from those real strings first, then rewrote `cited_sections` in `metrics.py`. It now reads lists after "Section"/"Sections" ("Sections 40, 41, and 45", "Section 131 and 134", "[Section 52(6), Section 53(6)]") and ignores sub-section numbers ("[Section 141 (2) and (3)]" gives only 141).

**What the saved answers showed:** Gemini nearly always cites one section per bracket (`[Section 31]`, `[Section 19(4)]`). Only two answers out of about 400 used a list, and both were refusals naming the "nearest sections".

**Prediction (written before re-scoring):** no score changes.

**Result (re-scored for free, no Gemini):**

| File | Answerable | Cited, old regex | Cited, new regex | Answers whose cited set changed |
|---|---|---|---|---|
| top10 (pieces) | 48 | 0.938 | 0.938 | none |
| top10 whole | 48 | 0.958 | 0.958 | none |
| top10 unique | 75 | 0.947 | 0.947 | none |
| top10 rrf | 75 | 0.960 | 0.960 | 83 (+134), 93 (+41, 43, 44, 45) |
| top5 (pieces) | 48 | 0.833 | 0.833 | none |
| gemini-3.5-flash top5 | 19 | 0.895 | 0.895 | none |

**What it means:** the old regex was not hurting our numbers so far. The fix protects future runs, for example the agent in Stage 4, which may cite more sections at once.

**Problem found on the way:** a refusal's "nearest sections" line is now read in full. If it ever names the gold section, a refusal would earn "cited" credit. This happens 0 times today. Possible fix: treat a refusal as citing nothing. That changes the metric's definition, so it is a decision for the Stage 2 checkpoint.

**Interview version:**
Before fixing the citation parser, I collected every real citation format from 400 saved answers and wrote tests from them, including a trap where sub-section numbers look like section numbers.
I predicted the fix would change no current scores and confirmed it by re-scoring the saved answers for free.

---

## Step 11: Latency, tokens, cost and a scoreboard (Stage 2.2–2.3, 15 Dec 2026)

**What we did:**
- The fast search, the reranker and Gemini are now timed separately for every question, with p50 and p95. p50 is the typical question; p95 is a slow one (only 5 in 100 are slower).
- Every answer saves its input, output and **thinking** tokens. Google bills thinking tokens as output, so leaving them out would under-count the cost.
- Cost per 1,000 questions uses the published paid price for `gemini-3.1-flash-lite` (standard tier): $0.25 per 1M input tokens, $1.50 per 1M output tokens (Gemini API pricing page, checked 15 Dec 2026). We use the free tier, so this is what the same traffic *would* cost.
- `src/compare.py A B`: one standard table, plus every question whose outcome flipped and how many answer texts changed at all. Scoring moved into `metrics.py`, so `eval_answers.py` and `compare.py` cannot score differently (both checked: output identical on all saved files).
- `eval_answers.py` options: `cache=off`, `temperature=0`, `tag=name` (writes to a separate file, so a re-run does not just "resume" the finished one).

**Worked example (cost):** the smoke test used 1,823 input and 44 output tokens.
One question: 1,823 × $0.25 / 1M + 44 × $1.50 / 1M = $0.000456 + $0.000066 = $0.000522. So 1,000 questions ≈ **$0.52**. Real numbers come from the 100-question rerun.

**Retrieval latency (100 questions, this Mac, models on the Apple GPU, measured with nothing else running):**

| Part | p50 | p95 |
|---|---|---|
| Fast search (embed question + dot product with 547 vectors) | 0.016 s | 0.019 s |
| Reranker (bge-reranker-base on 50 pieces) | 3.57 s | 4.80 s |

**What it showed:** the reranker is about 99% of retrieval time. It reads 50 (question, piece) pairs of up to 512 tokens each through a 278M-parameter model, while the fast search is one small embedding and a matrix product. A first run while other jobs shared the machine gave a similar 3.6 s, so this is not noise.

**Problem:** the RRF gain (one question net, MRR 0.70 → 0.77) costs about 3.5 s per question. Whether that is worth it depends on the Gemini time (measured in 2.4) and on what users accept.

**Not fixed yet, on purpose:** fewer candidates (50 → 20), a shorter input limit, or a smaller reranker would each be a separate experiment with before/after recall, run later.

**Interview version:**
I timed each stage separately and found the cross-encoder reranker took about 3.5 seconds per query, almost all of retrieval time, versus 16 ms for the embedding search.
That turned "add a reranker" from a free accuracy win into a measured trade-off between one extra correct answer per hundred and latency.

---

## Step 12: Faithfulness hand labels and labeller agreement (Stage 2.5–2.6, 17 Dec 2026)

**What we did:**
- `src/label_faithfulness.py` shows each answer next to the question, the reference answer and the full text of the cited and gold sections. The labeller picks one of 7 rubric labels and writes a short note.
- Sample of 25 answers from the `rrf` baseline: 7 past failures (8, 15, 37, 75, 83, 86, 94) plus a seeded random sample of 10 single, 3 multi and 5 not_in_act. The seed keeps the sample the same every time.
- The same 25 answers were labelled twice, separately: my hand labels, and a second, independent labelling pass (done blind, before seeing my labels). Then `label_faithfulness.py agree` compared them.

**Why:** "cited" and "in pile" only check section numbers. Row 94 scored full marks while giving a misleading answer. A faithfulness label checks what the answer actually *says*.

**Final labels (`eval/faithfulness_labels_ayush.csv`):**

| Label | Count | Rows |
|---|---|---|
| Correct & supported | 12 | 15, 75, 96, 47, 78, 67, 71, 89, 42, 70, 87, 50 |
| Partly correct | 5 | 3, 37, 39, 48, 86 |
| Faithful but wrong | 1 | 94 |
| Unsupported claim / Wrong | 0 | – |
| Correct refusal | 5 | 56, 91, 84, 68, 88 |
| Wrong refusal | 2 | 8, 83 |

| Metric | Value |
|---|---|
| Faithfulness (Correct & supported among answered) | **12 / 18 = 67%** |
| Harmful (Unsupported, Wrong, Faithful but wrong) | **1 / 25** (row 94) |
| not_in_act refused correctly | 5 / 5 |
| Agreement between the two labelling passes, exact label | 23 / 25 (20 / 22 on rows where the second pass was fully blind) |
| Agreement on harmful vs not harmful | 25 / 25 |

**What the numbers mean:**
- Every "Partly correct" answer is true and cited, just incomplete. Only one answer in 25 could mislead someone (row 94), and both labelling passes caught it.
- 23 of 25 is good agreement for a 7-label rubric. In 2.7 the judge needs 22 of 25, so it only has to come close to how well the two labelling passes agree.

**Problem 1: the rubric was ambiguous.** Both disagreements (rows 3 and 37) asked the same thing: is an answer complete if it answers the question, or only if it covers everything in the reference answer? Row 37 asks about *careless* damage. The reference also gives dismissal for *intentional* damage (131(4)(e)). Row 3 opens with the exception ("may cause overtime if…") and never states the general rule that overtime cannot be forced (29(1)).
**Fix:** a written rule, now in the rubric and so also in the judge prompt: a missing part is judged **against the reference answer**. Rows 3 and 37 are Partly correct.

**Problem 2: the hand labels were not consistent.** Row 86 was first labelled Correct & supported, although it misses the Office's 21-day limit and the receipt from the reference. Rows 39 and 48 have the same kind of gap and were labelled Partly correct. **Fix:** row 86 was relabelled Partly correct. A clear rule is what keeps one set of labels consistent across 25 answers, not only two labelling passes with each other.

**Note: faithfulness is conservative.** Some reference answers include neighbouring rules the user did not directly ask about: intentional damage in row 37, the arson exception in row 39, who pays the premiums in row 48. Under the reference rule, leaving these out costs points. If completeness were judged against the question only, faithfulness would be 14 / 18 = 78% instead of 67%. We report the stricter number.

**Kept as a record:** the blind second labels (`eval/faithfulness_labels_second.csv`) were not changed after the comparison, so the 23 / 25 agreement stays checkable.

**Interview version:**
I hand-labelled 25 answers with a 7-label faithfulness rubric. A second, independent labelling pass (done blind, before seeing my labels) agreed on 23 of 25 labels and on every harmful vs safe call, and only one answer in 25 was misleading.
Both disagreements came from one unclear rule (complete against the question or against the reference?). The rule is now written down, so the numbers are repeatable and the LLM judge uses the same standard.

---

## Step 13: Noise floor, the same baseline run twice (Stage 2.4, 17 Dec 2026)

**What we did:** re-ran the `rrf` baseline on all 100 questions with the cache off (`tag=rerun1`): same retrieval, same prompt, same model, same temperature. Then `compare.py` compared it with the original run.

**Why:** Gemini is not fully deterministic. Before we call any later change an improvement, we need to know how much the score moves when *nothing* changes. That amount is the noise floor.

**Plan rule (2.4):** if more than 2 outcomes flip, test `temperature=0` as its own experiment.

**Result:**

| Check | Value |
|---|---|
| Fresh Gemini calls (not from cache) | 100 / 100 |
| Retrieved sections identical | 100 / 100 |
| Outcomes flipped (pile, cited, refused) | **1 / 100** (row 94) |
| Answer text changed at all | 95 / 100 |
| Cited sections changed | 10 / 100 (8 are refusals naming different "nearest sections"; 1 is an extra citation in row 22; 1 is row 8) |
| In pile / cited | 0.96 / 0.96 in both runs |
| Wrongly refused | 2 (8, 83) → 3 (8, 83, 94) |
| No-answer refused | 25 / 25 in both runs |

**Decision:** 1 flip is within the rule (≤ 2), so no `temperature=0` experiment. The baseline stays the original `rrf` run. **Noise floor: about 1 question in 100.** A later change that moves only one question is not evidence of an improvement.

**Problem: the one flip is not a real refusal.** In run B, row 94 gives the same misleading 2(m) answer and *then* adds the refusal sentence. `is_refusal` only checks whether the sentence appears anywhere, so this mixed answer counts as "refused". This is the only such answer in either run. Possible fix: a separate "mixed" outcome (content plus a refusal). That changes a metric's definition, so it waits for the Stage 2 checkpoint. It is the same kind of issue as the "nearest sections" note in Step 10.

**What it means for faithfulness:** the 25 hand labels describe run A. Row 94 behaves differently from run to run, so a faithfulness % from a single run also carries about ±1 question of noise.

**Latency and cost (first full fresh run, this Mac, free tier):**

| Part | p50 | p95 |
|---|---|---|
| Retrieval (search + reranker) | 3.04 s | 5.53 s |
| Gemini | 3.06 s | 9.10 s |
| Whole question | 6.16 s | 11.76 s |

- Average tokens: 3,159 input, 58 output + thinking.
- Cost per 1,000 questions: 3,159 × $0.25 / 1M + 58 × $1.50 / 1M = $0.000790 + $0.000087 = $0.000877 per question, so **$0.88**. This is higher than the $0.52 estimate in Step 11, because that smoke-test prompt had only 1,823 input tokens. Input tokens are 90% of the cost.
- Retrieval and Gemini each take about half the typical time. The slow tail (p95) comes mostly from Gemini.

**Interview version:**
I ran the same baseline twice with nothing changed: 1 of 100 outcomes flipped even though 95 of 100 answer texts differed, so I treat a one-question change as noise.
The one flip turned out to be a scoring artifact: a misleading answer that also contained the refusal sentence, which my refusal check counted as a refusal.

---

## Step 14: LLM-as-judge against the hand labels (Stage 2.7, 17 Dec 2026)

**What we did:** `src/judge.py` gave Gemini (`gemini-3.1-flash-lite`, temperature 0) the same 25 answers, the same information a human labeller sees, and the same rubric text. It labelled each answer, and `label_faithfulness.py agree ayush judge` compared those labels with the hand labels. The hand labels were fixed before the judge ran and were not changed after seeing its labels.

**Plan rule (2.7):** if agreement ≥ 22 / 25, use the judge on all future runs and hand-check 10 answers per stage. If not, improve the judge prompt once.

**Result:**

| Check | Value |
|---|---|
| Exact same label as the hand labels | **22 / 25** (exactly at the threshold) |
| Same harmful / not harmful call | 25 / 25 |
| Faithfulness under the judge | 9 / 18 (hand labels: 12 / 18) |
| Harmful under the judge | 1 / 25 (row 94), same as the hand labels |

| Row | Hand label | Judge | Judge's reason, checked against the section and the reference |
|---|---|---|---|
| 50 | Correct & supported | Partly correct | Says the reference includes the 141(5) exception (keep working = resignation cancelled). **False**: the reference only has 141(2)–(3). |
| 78 | Correct & supported | Partly correct | Penalises the extra, off-topic 131(4)(a) line. The rubric's Partly correct is about a *missing* part, so this misapplies the rubric. |
| 67 | Correct & supported | Partly correct | Says transport "from" the workplace is missing. The reference does say "to and from", so under the Step 12 rule this is defensible. |

**What the disagreements show:** all three go the same way. The judge is **stricter** than the human, not kinder. That is the opposite of the "Gemini judging Gemini is too kind" worry. It never disagreed on whether an answer is harmful.

**Problem: the test leaked into the judge prompt.** The rubric names three of the 25 test rows as examples: row 94 ("2(m) instead of 66", in the rubric since Step 12's script) and rows 3 and 37 (added with the missing-parts rule in Step 12). The judge prompt has no row ids, but these examples describe those answers' content closely enough to recognise. The judge matched the hand label on all three. On the 22 rows not named in the rubric, agreement is **19 / 22 = 86%**, just below the 88% that 22 / 25 means.

**Decision:** open, to be made with Ayush, because the result sits exactly at the threshold and the measurement is contaminated. See Plan changes.

**Fixing the test (17 Dec, Ayush chose option A).** This is a fix to the *test*, not the plan's one allowed judge-prompt improvement. That improvement is still unused.
- In the rubric, the three test-row examples were replaced by general descriptions. Nothing else in the wording changed. "Faithful but wrong" now reads "it quotes a rule correctly, but a different, more specific section decides the case". The missing-parts example now reads "the reference also gives a related penalty or an exception that the question does not name, or the general rule behind the exception that is answered". Checked: the judge prompt no longer contains "row", "2(m)", "intentional" or "overtime".
- The contaminated result is kept as the record: **22 / 25 overall, 19 / 22 on rows not named in the rubric**, in `eval/faithfulness_labels_judge.csv` (not overwritten).
- `judge.py` has a new option `tag=clean`. The re-run writes `eval/faithfulness_labels_judge_clean.csv` instead of resuming (and so skipping everything in) the old file.
- **Rate limit:** the first judge run had no pause between calls and hit the free tier's 15 requests per minute. `judge.py` now waits 5 s after every fresh call, the same as `eval_answers.py`. In `llm.py` (shared by both scripts), a 429 that is the per-minute limit now waits 60 s once and tries again. A per-day 429, or a second 429 in a row, still stops at once, so there is no retry loop. No real 429 message is saved, so if the message does not name its limit, it is treated as per-minute: the worst case is one wasted minute before stopping. Tests were added for all three cases. Later the same day, the real per-minute 429 from the first judge run (quotaId `GenerateRequestsPerMinutePerProjectPerModel-FreeTier`, `retryDelay` 59s) was added as a test, word for word: it is classified as per-minute and retried once after 60 s. The per-day wording (`...PerDay...`) is still an assumption, not checked against a real message.

**Hand labels stay fixed.** Rows 50, 78 and 67 keep their hand labels. The judge is scored against the labels as they were made before it ran.

**Clean run (`tag=clean`, no test rows in the rubric):**

| Check | Leaked rubric | Clean rubric |
|---|---|---|
| Exact same label | 22 / 25 | 22 / 25 |
| Harmful / not harmful | 25 / 25 | 24 / 25 |
| Harmful answers caught | 1 / 1 | **0 / 1** |
| Disagreements | 50, 78, 67 | 94, 67, 50 |

- **Row 94** fell from Faithful but wrong to **Partly correct**. Its own reason says the answer "failed to identify the specific rule in Section 66 … the core of the user's question". So it saw the problem but chose the label for a *missing part*, not for a *wrong conclusion*. With the leaked example it had been told the answer.
- **Row 50:** the same invented claim as before, that the reference includes 141(5).
- **Row 3** matches the hand label for the wrong reason: it says 31(2) is missing "from the reference", and the reference does not mention 31(2). So the honest agreement is closer to 21 / 25.

**Decision (17 Dec, Ayush's proposal, agreed):**
1. **A new adoption rule:** the judge also has to label every hand-labelled harmful answer as harmful. The clean run fails it (0 / 1), so it is not adopted even though it reaches 22 / 25. Agreement on labels is not the job. Catching the misleading answer is.
2. **The plan's one prompt improvement, now used.** These are instructions for the judge only; the human rubric is unchanged, so the hand labels stay valid.
   - (A) Read the gold sections and check whether the rule the answer relies on decides the user's situation. If following the answer leads to a different conclusion, the label is 5 (or 4), never 2.
   - (B) Only call something missing if it is in the reference answer (aimed at rows 50 and 3).

   Checked: the new text has no test-row content. Re-run with `tag=v2`. If it fails either part of the rule, the judge is not used, and hand checks continue.
3. **A review flag that does not depend on the judge.** `metrics.needs_review` flags any answer that gives content but does not cite every gold section, or that answers a no-answer question. "Gives content" includes a **mixed** answer, which answers first and then adds the refusal sentence (`metrics.is_mixed`, row 94 in the rerun). `compare.py` and `eval_answers.py` print the list.

| Saved file | Flagged for a human |
|---|---|
| top10 `rrf` (baseline) | 94 |
| top10 `rrf` rerun1 | 94 (mixed) |
| top10 `unique` | 75, 86 (multi, one gold section not cited) |
| other four files | none |

**Limits, stated honestly:**
- With 1 harmful answer in 25, "caught 1 of 1" is weak evidence either way.
- The v2 instructions were written after reading these 25 answers. So v2's score on them is not an unseen test, and the per-stage spot checks of 10 are the real test.
- The flag cannot catch a wrong answer that cites the gold section. Old row 37 in the pieces run was exactly that, and the flag shows nothing there.

**v2 run (`tag=v2`, the one allowed prompt improvement):**

| Check | Leaked rubric | Clean rubric | **v2** |
|---|---|---|---|
| Exact same label | 22 / 25 | 22 / 25 | **24 / 25** |
| Harmful / not harmful | 25 / 25 | 24 / 25 | **25 / 25** |
| Harmful answers caught | 1 / 1 | 0 / 1 | **1 / 1** |
| Faithfulness (Correct & supported among answered) | 9 / 18 | 10 / 18 | 11 / 18 (hand labels: 12 / 18) |
| Disagreements | 50, 78, 67 | 94, 67, 50 | 67 |

- **Row 94** is now Faithful but wrong, for the right reason: "fails to apply the specific rule in Section 66 … leading to an incorrect conclusion about who the employer is". Check A worked.
- **Row 50** is now Correct & supported: the invented 141(5) claim is gone. Check B worked there.
- **Row 67** (the only disagreement): the judge says transport "from" the workplace is missing. The reference does say "to and from", so under our own missing-parts rule the judge's reading is defensible. The hand label stays as it was, because hand labels are never changed after seeing the judge.
- **Check leak:** the only digits in the judge rules are 1–7 (the label numbers). The only words shared with the 25 questions and reference answers are generic ("section", "things", "actually", "before"). No section number, topic or wording from the test answers.

**Decision: v2 adopted** (both conditions of the 2.7 rule are met). *Reversed in Step 16: v2 failed the first unseen spot check and is now used for triage only.* The adoption said that from now on:
1. The judge labels every answer in future runs.
2. Each stage, 10 judged answers are hand-checked as a spot check.
3. `needs_review` answers (content given but a gold section not cited, or a mixed answer) always go to a human, whatever the judge says.

The v2 prompt is frozen. Editing it makes a new judge that must be checked against the 25 hand labels again.

**Caveats (why 24 / 25 is not the final word):**
- **Only one harmful example.** "Caught 1 / 1" rests on row 94 alone. We do not know how often v2 misses other kinds of harmful answer (Wrong, Unsupported claim), because the sample has none.
- **The fix was designed after seeing the failure, on the same 25 answers.** Check A was written because the clean run missed row 94, and check B because of rows 50 and 3. So 24 / 25 is a development score, like accuracy on data you tuned on, not an unseen test. The per-stage spot checks are the first unseen test of v2.
- **Right label, wrong reason, in 2 of the 24 matches.** Row 3 still says 31(2) is "in the reference answer", and row 78 says the extra Section 131 line is "found in the reference answer". Neither is true. Check B did not remove all invented claims about the reference. **Trust the judge's labels, not its reasons.**
- The judge is stricter than the hand labels on completeness (11 vs 12 / 18), so a faithfulness % from the judge may come out a little low.

**Next (Stage 2 exit):** a judge mode for whole runs, faithfulness % in the `compare.py` scoreboard, and the baseline's faithfulness %. The baseline run is about 75 Gemini calls, so Ayush starts it.

**Interview version (final):**
I validated a Gemini judge against 25 hand labels. The first version agreed on 22 but missed the only misleading answer, so I required it to catch every harmful answer and added one check: does the cited rule actually decide the user's situation?
The improved judge agreed on 24 of 25 and caught the harmful one. Because I tuned it on those same 25, I treat that as a development score, spot-check 10 answers each stage, and always send uncited answers to a human.

**Interview version (after the clean run):**
After I removed test examples that had leaked into the judge prompt, my Gemini judge still agreed on 22 of 25 labels but missed the only misleading answer, so I added a second adoption rule: it must catch every harmful answer.
Independently of the judge, I flag every answer that does not cite the gold section, including answers that give advice and then refuse, for a human to read.

**First interview version (before the clean run):**
My Gemini judge matched my hand labels on 22 of 25 and on every harmful call, but it erred in the strict direction and once invented a claim about the reference answer.
I then found my rubric used three of the test answers as examples, so the honest number on unseen answers was 19 of 22, and I did not adopt the judge on a contaminated test.

---

## Step 15: The judge on a whole run, and a failure on unseen answers (Stage 2 exit, 17 Dec 2026)

**What we did:** `judge.py <run> all` judges every answer in a results file and saves to `faithfulness_labels_judge_v2_<run>.csv`. `compare.py` reads that file and prints faithfulness and harmful answers. We ran it on the `rrf` baseline: 100 answers, 75 new Gemini calls, with the 25 validation answers reused from the cache.

**Problem: a failure the validation could not show.** Ayush read the results and found the judge had labelled **7 of the 27 clean refusals** as answers: rows 10, 29, 34, 35, 44 and 60 as Correct & supported, and row 64 as Partly correct. All 7 are proper refusals: the refusal sentence first, then a "nearest section" pointer. All 7 are no-answer questions, and **none is in the 25-answer validation sample**. The judge's own reasons show it saw they were refusals ("correctly identifies that the Act does not specify…") and still chose label 1. The 7 refusals in the validation sample all had short pointers. These 7 describe the nearest section at more length, and the judge treated that description as an answer.

**Lesson:** the validation passed (24 / 25), but its refusals were easy ones. A judge is validated only for the kinds of answer its sample contains. This is the first failure found on unseen answers, so it is a real test result, not tuning.

**Fix (Ayush's proposal):** label refusals **by code**, not by the judge. The judge prompt stays frozen.
- A clean refusal has the refusal sentence in its first line (`metrics.is_mixed` is False). It is labelled Correct refusal on a no-answer question, and Wrong refusal when the question has a gold section. (`label_faithfulness.label_by_code`)
- A mixed answer (answers, then refuses) goes to a human, never to the judge, and is left out of the faithfulness count until a human labels it.
- Only real answers go to the judge. `judge.py ... all` no longer sends refusals or mixed answers, so future runs also cost fewer calls.
- `label_faithfulness.final_labels` combines the code labels and the judge labels. `compare.py` uses it, so there is one rule in one place.
- The raw judge file is kept exactly as the judge wrote it, as the record of the failure. The code labels are applied when scoring.

**Known gap:** code checks that the refusal sentence comes first. It does not check that the "nearest section" line after it is accurate (for example, row 44 summarises 131(4)(h)). A wrong pointer inside a refusal would not be caught.

**Re-scored from the saved labels (no new Gemini calls; checked with a fake model that fails if any call is attempted):**

| Baseline `rrf`, 100 questions | Judge alone | Judge + refusals by code |
|---|---|---|
| Correct & supported | 61 | **55** |
| Partly correct | 18 | **17** |
| Faithful but wrong (harmful) | 1 (94) | **1 (94)** |
| Correct refusal | 18 | **25** |
| Wrong refusal | 2 (8, 83) | **2 (8, 83)** |
| Faithfulness (Correct & supported among answered) | 61 / 80 | **55 / 73 = 75%** |

The 25 validation rows keep exactly their validated v2 labels (25 / 25).

**Reading the 75%:** *(Correction, Step 16: this is the judge's number, and the judge missed a Wrong answer in the spot check, so it is **not a result**. The headline comes from hand labels.)*
- *The judge says* all 17 "Partly correct" answers are true and cited, but miss something the reference answer gives (rows 1, 3, 20, 21, 24, 32, 37, 38, 39, 48, 66, 67, 77, 81, 82, 85, 86). The rule judges missing parts against the reference, and the judge was a little stricter than the hand labels on the sample (11 vs 12 of 18). So 75% is a conservative number.
- ~~**Harmful: 1 in 100** (row 94)~~. **Corrected:** the judge found 1 harmful answer (row 94). The spot check found another, **row 16 (Wrong)**, which the judge called Correct & supported. So the run has **at least 2** harmful answers, and the judge's count of 0 Wrong answers is false.
- Hand labels on the 25-answer sample gave 12 / 18 = 67%. That sample over-represents past failures, so the full-run number is higher.

**Still open for the Stage 2 exit:** the first spot check of 10 judged answers. It should include some real answers, not refusals, since refusals are now labelled by code.

**Interview version:**
On the full run, my validated LLM judge labelled 7 of 27 refusals as answers, a case its 25-answer validation never contained, so I moved refusals to a deterministic rule in code and kept the judge frozen for real answers.
~~Re-scored from saved labels at no cost, the baseline is 75% fully correct and supported, with 1 harmful answer in 100.~~ *(Withdrawn in Step 16: the judge's numbers are not a result; see Step 16 for the corrected interview version.)*

---

## Step 16: First unseen spot check: the judge fails (Stage 2 exit, 17 Dec 2026)

**What we did:** Ayush hand-labelled 10 real answers from the baseline run. `label_faithfulness.py spot` picked them at random (seed 20261217): no refusals, no mixed answers, none of the 25 validation answers. This is the first test of judge v2 on answers it was never tuned on. Then the hand labels were compared with the judge's labels.

**Result:**

| Check | Value |
|---|---|
| Exact same label | 8 / 10 |
| Harmful / not harmful | 9 / 10 |
| Harmful answers caught by the judge | **0 / 1** |

| Row | Hand | Judge | Checked against the section text |
|---|---|---|---|
| 16 | **Wrong** | Correct & supported | The question is about a company that sells chemicals. The answer says it must give the employer "a written report" that the material is safe, citing 72(2). But 72(2) is about "a person or organization that manufactures or installs any equipment", not chemical suppliers. That is a **false obligation**. The manual claim also goes past 72(1)(e), which only says the supplier must *prepare* a manual. Only the 72(4) safety data sheet claim is right. The judge's reason: "accurately reflects the requirements of Section 72". |
| 23 | Partly correct | Correct & supported | It gives the hospital rule and full pay from 143(2), but leaves out "until one year from the date of commencement of his or her treatment at home", which is in the reference answer. The judge's reason claims it covers the reference. |

**What it means:**
- **The judge missed a harmful answer it had never seen.** In validation it "caught 1 / 1", but that one (row 94) was the answer check A was written for. On unseen answers it caught 0 / 1. That is the same pattern as the refusals in Step 15: it passes the cases it was tuned on and fails new kinds.
- **Row 16 is a new kind of harmful answer.** It cites the right section (72), but applies one of its sub-sections to the wrong person. Check A ("does the rule decide the situation?") looks at sections, not sub-sections, so it passes.
- **The review flag misses row 16 too**, because it cites the gold section. This is the gap noted in Step 14 ("a wrong answer that cites the gold section"). Now there is a real example of it.
- **Correction:** Step 15 said the run had 1 harmful answer and 0 Wrong answers. Both were the judge's numbers, and both are false. Row 16 is Wrong, so there are at least 2 harmful answers. Step 15 is marked up with this correction.

**Decision (Ayush, 17 Dec):**
1. **The judge's faithfulness is not a headline number.** It is kept only for **triage**: to point a human at likely problems in future runs. `compare.py` now labels its rows "Judge triage … (not a result)".
2. **The baseline is hand-labelled in full.** The 45 real answers that are not in the 25 sample or the spot check get hand labels (`label_faithfulness.py rest ayush_rest`). Clean refusals keep their code labels. `label_faithfulness.py hand` prints the faithfulness from hand labels only, and says how many answers are still unlabelled.

**Hand labels so far (55 of 100: the 25 sample, the 10 spot-check answers, 20 other refusals labelled by code):** 20 of 28 answered are Correct & supported; harmful rows 16 and 94. Not final until the remaining 45 are labelled.

**Interview version:**
My LLM judge agreed with me on 24 of 25 answers I had tuned it on, but on 10 new answers it called a wrong answer correct. It said a chemical supplier must give an equipment-safety report the law only requires from equipment makers.
So I report faithfulness from hand labels, and I use the judge only to point me at answers to read first.

---

## Step 17: The baseline hand-labelled in full (Stage 2 exit, 17 Dec 2026)

**What we did:** Ayush hand-labelled the 45 remaining real answers of the `rrf` baseline (`label_faithfulness.py rest ayush_rest`), without seeing the judge's labels. Every answer now has a hand label:
- 25 from the validation sample
- 10 from the spot check
- 45 from this session
- 20 other clean refusals, labelled by code

`label_faithfulness.py hand` combines them.

**One label changed after review, row 38** (provident fund and gratuity):
- The first label was Wrong. The note read the answer's "add an additional 10% of their own" as implying the employer funds it separately.
- **Relabelled Correct & supported.** Section 52(1) says the employer shall "deduct ten percent of the basic remuneration … add cent percent to that amount and deposit the total". Adding cent percent (100%) of the deducted 10% means the employer adds an equal 10% of basic remuneration, 20% in total. That is exactly what the answer says. The gratuity part (8.33%, Section 53) was already right.
- The change and its reason are in the row's note in `eval/faithfulness_labels_ayush_rest.csv`.
- **Lesson:** a hand label can also misread the Act. Re-reading the exact words of the section before marking an answer Wrong is part of labelling.

**Final hand-labelled baseline (`rrf`, 100 questions, all labelled):**

| Label | Count |
|---|---|
| Correct & supported | 48 |
| Partly correct | 23 |
| Wrong | 1 (row 16) |
| Faithful but wrong | 1 (row 94) |
| Unsupported claim | 0 |
| Correct refusal | 25 / 25 |
| Wrong refusal | 2 (8, 83) |
| **Faithfulness (Correct & supported among the 73 answered)** | **48 / 73 = 66%** |
| **Harmful** | **2 / 100 (rows 16, 94)** |

**What the numbers mean:**
- **Two answers in 100 could mislead a user**, and both cite real text from the Act. Row 94 quotes the right definition but misses the rule that decides the case (Section 66). Row 16 applies a sub-section to the wrong person (72(2)).
- **23 answers are Partly correct:** true and cited, but missing something the reference answer gives. The rule judges missing parts against the reference, so 66% is a strict number.

**The judge against the full hand labels (triage quality), on all 73 real answers:**

| Check | Value |
|---|---|
| Same label | 62 / 73 |
| On the 45 answers from this session (never used in tuning) | 37 / 45 |
| Harmful answers caught | 1 / 2 (missed row 16) |
| Hand Partly correct → judge Correct & supported | 8 (rows 2, 11, 23, 40, 65, 69, 73, 79) |
| Hand Correct & supported → judge Partly correct | 2 (rows 38, 67) |

- On new answers the judge is **more lenient** than the hand labels. That is the opposite of what the 25-answer validation suggested (stricter, 11 vs 12 of 18). So its 75% *overstated* faithfulness: the hand number is 66%.
- This confirms the Step 16 decision: the judge is useful for triage (62 of 73 labels match), but not as a measurement.

**Interview version:**
I hand-labelled all 100 baseline answers: 66% were fully correct and supported, and 2 in 100 could mislead a user, both while quoting real text from the Act.
My LLM judge had said 75% with 1 harmful answer: it was too lenient on new answers, which is why the reported numbers come from hand labels.

---

## Step 18: Two scoring definitions decided at the Stage 2 checkpoint (23 Dec 2026)

**What we decided (Ayush, at C4):**
1. **Mixed answers count as answered.** An answer that makes a claim and then adds the refusal sentence is an *answer*, not a refusal, and it is labelled like any answer. (Open since Step 13.)
2. **A refusal earns no "cited" credit.** The "nearest sections" pointer after a clean refusal is not a citation. "Cited" only counts for answers. (Open since Step 10.)

**Why:** a user reads the claim first. If the claim is wrong, adding "the Act does not answer this" afterwards does not undo the harm, so scoring it as a safe refusal hides a risky answer. And a pointer is not an answer: if it happened to name the gold section, a refusal would score as a success.

**What we changed:** one new function, `metrics.is_clean_refusal` (the refusal sentence is in the first line). `score_answer` uses it for "refused", and gives a clean refusal an empty cited set. `needs_review` and `label_faithfulness.label_by_code` use the same function, so there is one rule in one place. Four tests written first, from the real row 94 and row 8 answers; they failed before the change. 70 tests pass.

**Prediction (written before re-scoring):** only rerun1 row 94 changes (refused → answered), and no cited score changes in any file.

**Measured first:** in all 7 saved files, there is 1 mixed answer (rerun1 row 94) and 0 clean refusals whose pointer names a gold section.

**Result (re-scored for free, no Gemini):**

| File | Before | After |
|---|---|---|
| top10 `rrf` (baseline) | wrongly refused 2 (8, 83), cited 0.96 | **unchanged** |
| top10 `rrf` rerun1 | wrongly refused 3 (8, 83, 94) | **2 (8, 83)** |
| top10 `rrf` rerun1 vs baseline | outcomes flipped 1 / 100 | **0 / 100** |
| top10, whole, unique, top5, 3.5-flash top5 | – | unchanged (checked with a diff of the full `compare.py` output) |
| Baseline hand labels | 48 / 73 = 66%, harmful 2 | **unchanged** (no mixed answer in the baseline) |

**What it means:**
- Decision 2 changes no number today. It protects later runs, for example the agent in Stage 4, which may write longer pointers.
- Under decision 1, rerun1 row 94 is an answer that cites 2(m) and not 66, so it is still flagged for a human, and a human would label it Faithful but wrong, as in the baseline.
- **Noise floor:** with the new definition the scored outcomes flip 0 / 100 between the two identical runs. We keep the noise floor at **about 1 in 100**: row 94 did behave differently (it added a refusal), and a cautious floor is safer than one that says the system never moves.

**Also decided: how the README describes the dev set (Milestone S).** The README does not describe the 23 / 25 agreement as coming from two people; it is "a second, independent labelling pass (done blind, before seeing my labels)". The dev set is described neutrally: "written while reading the law, so its wording may be closer to the Act than real users' questions; final numbers come from a blind set of 75 questions written by four people who never saw the law or the system." It does not say who wrote which questions.

**Interview version:**
I decided that an answer which makes a claim and then refuses counts as an answer, because the user has already read the claim, and that a refusal's pointer to nearby sections earns no citation credit.
I predicted it would change one outcome in one rerun, re-scored all saved runs for free, and that is exactly what happened.

---

## Stage 2 checkpoint: corrections to my own understanding (23 Dec 2026)

Three check questions, all answered essentially right. What got sharpened:

- **A tuning score is not evidence.** Judge v2's 24 / 25 was measured on the same 25 answers used to fix its prompt, and they held only one harmful answer. Keep the evidence sets apart: the **10-answer spot check** was the first unseen test (8 / 10, caught **0 of 1** harmful: row 16); the **45 fresh answers** gave 37 / 45 but contained no harmful answer, so they say nothing about catching harm; "1 of 2 harmful" is over all 73 answers, and the 1 caught (row 94) is the answer the fix was written for. The judge also failed on a second new kind: 7 of 27 refusals labelled as answers.
- **The noise floor belongs to Gemini, not to retrieval.** A one-question gain can still be real if it is predicted in advance and has a deterministic cause visible in the free retrieval eval. Report the two layers separately: "Recall@10 0.960 → 0.973 (deterministic); row 8 correct in 3 of 3 runs". Also check side effects of the change (for a Section 2 split: other questions near Section 2, especially row 94), not only the target row.
- **The reranker shifts the whole latency distribution.** It adds about 3.5–4.8 s to every question, so removing it cuts both p50 (about 6.2 → 3 s) and p95 (about 11.8 → 7–8 s, estimated). What it does not change is the *spread*, which comes from Gemini.
- **Piece rank, not section rank, decides what a reranker can rescue.** Rows 75, 86 and 15 were sections 11, 15 and 14, but pieces 16, 20 and 32. Reranking 20 pieces would lose row 15.
- **A trade-off needs a target.** New target: **p95 under 10 s end to end, on the deployment hardware** (Stage 8). The baseline is 11.8 s on this Mac. Rule: the cheapest setup that adds no harmful answers and meets the target.

**Interview version:**
My judge's 24 of 25 was a tuning score; on new answers it missed the only harmful one, so my reported numbers come from hand labels.
And because retrieval is deterministic, I can confirm a small retrieval gain for free and with certainty, while end-to-end gains need repeat runs to beat Gemini's noise.

---

## Step 19: README v1 and a checked requirements file (Milestone S.1–S.2, 23 Dec 2026)

**What we did:**
- `README.md` v1: results at a glance, two real answers, the pipeline, retrieval and end-to-end tables, latency against the 10 s target, known failures, evaluation data, run instructions, roadmap. Every free command in it was run: `eval_retrieval.py rrf` gives 0.960 / 0.766, the dry re-check reproduces 100 / 100 saved prompts, `answer.py dry` works, 70 tests pass.
- `requirements.txt` with pinned versions, checked in a brand-new virtual environment.

**Problem 1: the pinned versions.** The project environment has torch 2.14.1, transformers 5.20.2 and numpy 2.5.4, but only torch 2.15.0, transformers 5.27.1 and numpy 2.5.5 were in the pip cache. Pinning the measured versions meant downloading torch again on a slow connection.
**Fix:** pin the cached versions, and accept them only if a fresh environment reproduces the results exactly. PyMuPDF (67 MB) is left out of `requirements.txt`: it is only needed to rebuild the data from the PDFs, and the processed data is committed.

**Result (fresh environment, Python 3.14, no PyMuPDF):**

| Check | Required | Fresh environment |
|---|---|---|
| Tests | all pass | 70 / 70 |
| Recall@10 / MRR (`eval_retrieval.py rrf`) | 0.960 / 0.766 | 0.960 / 0.766 |
| Saved prompts rebuilt identically (dry re-check) | 100 / 100 | 100 / 100 |
| Wrong refusals / no-answer refused (saved answers) | 8, 83 / 25 of 25 | 8, 83 / 25 of 25 |

Accepted. A newer torch and transformers give exactly the same rankings here.

**Problem 2: the cache was not used.** Before installing, the download was estimated at 52 MB, assuming pip would reuse the cached torch wheel. pip downloaded torch again (138.6 MB), so the install took about 190 MB. A file in the cache is not a promise that pip will use it.
**Fix for next time:** install the large packages offline first (`pip install --no-index --find-links <folder of wheels>`), which fails instead of downloading if the file is not there.

**Interview version:**
I pinned dependency versions and accepted a newer torch only after a fresh environment reproduced my results exactly: same recall and MRR, and 100 of 100 prompts rebuilt identically.
Reproducing the saved prompts is a cheap regression test for any dependency upgrade, because it needs no LLM calls.

---

## Step 20: A web demo that runs locally (Milestone S.3, 23 Dec 2026)

**What we did:** installed Gradio 6.34.0 (about 50 MB, as measured before installing) and built a small web page on the same pipeline as the evaluation.
- `src/demo.py` holds the logic and has no Gradio in it, so it is tested without models or an API key (8 tests): a daily limit on questions sent to Gemini, a length limit, friendly messages for errors, and the list of sections the model was given, with the cited ones in bold and their full text below.
- `src/app.py` is only the page.
- Settings are in `config.py`: at most 100 questions a day and 500 characters per question.

**Why these limits:** a public page uses my free Gemini quota. Without a daily cap, one stranger could use it all up.

**Choices for a web visitor (different from the evaluation scripts):**
- No waiting loop for a busy server (`waits = []`). The evaluation waits up to 8 minutes; a visitor should get a message at once.
- No answer cache, so the page never writes to `eval/llm_cache.json`.
- The question is never printed or saved. Only the kind of error is printed.
- A refusal's "nearest sections" pointer is not shown as a citation, the same rule as in the scores.

**Result (local, this Mac):** one real question took 5.2 s (search 3.6 s, Gemini 1.6 s) and cited the right section. An empty question was turned away without any search or Gemini call. 78 tests pass.

**Problem:** the server's "Running on" line did not appear in the log. Python buffers printed output when it is not writing to a terminal. Checking the port directly showed the server was already up.

**Interview version:**
I built a small Gradio demo on the same pipeline as my evaluation, with the logic in a separate module tested without the model or the API key.
Because it spends my own free quota, it has a daily cap and a length limit, and it never stores what users type.

**Packaging for Hugging Face (same step, 23 Dec):** `src/make_space.py` copies only what the demo needs (9 code files, 3 data files, 1.9 MB) into `../nepal-law-rag-space`, with its own `requirements.txt` and a Space README that starts with the settings block Hugging Face reads. The GitHub README stays clean.
- **Problem:** on Linux, a plain `torch` install is the GPU build with several GB of NVIDIA libraries, which a free CPU Space cannot use. **Fix:** the Space installs `torch==2.15.0+cpu` from the PyTorch CPU index, the same version as the tested `requirements.txt`. Checked first that the CPU build exists for Python 3.12, 3.13 and 3.14.
- **Check:** loading the pipeline from the Space folder (no Gemini call) gives the same 10 sections as the repo for the same question.
- **Not checked yet:** whether the Space builds with Python 3.14, and whether rankings on its CPU match this Mac exactly (small number differences between CPU and GPU could change a close ranking).

## Step 21: The official Constitution text, split by Article and clause (Stage A.1–A.3, 23 Dec 2026)

**What we did:** downloaded the official English text from the Nepal Law Commission (3.9 MB, 202 pages, size checked before downloading). It includes the First (2016) and Second (2020) Amendments, unlike the 2015 unofficial translation already in `data/raw/`, which stays as it was. The offline scripts now take an Act id (`python src/split.py constitution`); with no id they build the Labour Act as before. Each Act's settings (unit word, heading word, file paths) are in one table, `config.ACTS`.

**Why:** the Constitution has been amended twice; answers must quote the text in force.

**Problems and fixes (each found by the gap check or the token audit, not by eye):**
- The title page lists the two amendments as "1. ..." and "2. ...", which the expected-next-number rule took as Articles 1 and 2, so the real Articles 1 and 2 were skipped and the Preamble was not found. **Fix:** for an Act with a Preamble, numbered units only start after the first Part heading.
- Amendment footnotes ("Amended by the First Amendment.") sit at the bottom of pages, and their markers are drawn with Unicode "private use" characters inside the text. **Fix:** remove those characters and the five footnote lines in `clean.py`. I first also squeezed double spaces, but that changed 6 Labour lines (text the prompts use), so I took it out again.
- Articles 242 and 245 have no colon after their title, and Article 158 has two spaces before "(1)", so the title and the first clause were not found. **Fix:** a title can also end at " (1)", and any spacing after the colon is accepted.
- Article 51 (2,506 words) has letter groups (a)–(m), "Policies relating to ...", each with its own clauses (1), (2), ... The clause counter got lost, and three pieces were 665–1,221 tokens, past the 512-token limit. **Fix:** cut Article 51 into its letter groups (expected-next-letter rule), then each group by its clauses, with the group heading in the piece label. The Schedules are numbered lists; they are cut every 8 items.
- The Preamble and the 9 Schedules are units of their own, cited as `[Preamble]` and `[Schedule 5]`.

**Results:**

| Check | Labour Act (rebuilt) | Constitution |
|---|---|---|
| Units | 183 sections, identical files | Preamble + 308 Articles + 9 Schedules = 318, no gaps |
| Headings | 24 Chapters | 35 Parts |
| Number lines skipped | as before | only the 2 amendment lines on the title page |
| Pieces | 547, identical | 1,125 |
| Pieces over 512 tokens | 2 (as before) | 0 (largest 484, median 78) |
| Vectors | byte-identical | 1,125 × 384 |

**Known flaw:** Schedule 4 (districts of each province) is a two-column table, and the PDF text reads its columns interleaved, so the district lists are mixed between provinces.

**Interview version:**
I made the offline pipeline work for any Act through a settings table, and proved it by rebuilding the Labour Act byte for byte.
The Constitution's gap check caught a title page that looked like Articles 1 and 2, and a token audit caught one Article whose nested lists made pieces too long for the embedder.

## Step 22: An Act filter, Act-named citations, a Constitution dev set and the first numbers (Stage A.4–A.8, 23 Dec 2026)

**What we did:**
- Every piece and section gets a `key` when loaded. With one Act it is the plain number (`"42"`), so the Labour results stay exactly as they were. With "All" it names the Act (`"labour:17"`, `"constitution:17"`), so Labour Section 17 and Constitution Article 17 never merge.
- One prompt per filter. **Labour: unchanged**, `[Section N]`. Constitution: `[Article N]` (also `[Schedule 5]`, `[Preamble]`). All: `[Labour Act, Section N]` / `[Constitution, Article N]`. Each filter has its own refusal sentence; refusal detection already looks only for "do not answer this question".
- Citation checks per filter. Under "All" the unit word decides the Act: only the Labour Act has Sections, only the Constitution has Articles and Schedules.
- `eval_retrieval.py` and `eval_answers.py` take `act=` (which golden set) and `filter=` (which Acts are searched). `answer.py` takes `filter=`. 18 new tests (96 in total).
- `eval/golden_constitution.csv`: 60 questions (40 single, 8 multi, 12 not_in_act), labelled by reading each Article and searching the whole Constitution text for the key words, never with the search system. The blind Constitution questions were not opened.

**Problem: proving the Labour prompts did not change.** The dry check compares retrieved sections and prompt word counts (100 / 100 identical). For a stronger check I looked up each rebuilt prompt in the Gemini cache: 0 / 100 found. That looked like a change, but the baseline run is older than the cache's current key format (its answers are not in the cache at all), so the check could not work. **Fix:** built all 100 prompts with the code from before this step and with the new code and compared the texts: **100 / 100 identical, rules identical.** No new Gemini calls are needed for the Labour baseline.

**Results (retrieval, free):**

| Questions | Searched in | Recall@10 | MRR |
|---|---|---|---|
| Labour (75 answerable) | Labour | 0.960 | 0.766 (unchanged) |
| Labour | All | 0.960 | 0.757 |
| Constitution (48 answerable) | Constitution, fast search only | 0.812 | 0.661 |
| Constitution | Constitution, RRF | **0.906** | **0.710** |
| Constitution | All, RRF | 0.875 | 0.665 |

**What the misses show (Constitution filter):**
- The same topic-word trap as on the Labour Act. "Refused treatment ... in an emergency" (row 7) finds Article 273, Emergency Provisions, not Article 35, health (rank 43). "How it spent money on a road project" (row 13) finds the budget Articles, not 27, information (rank 110). "Throw a citizen out ... as a punishment" (row 54) finds penalty Articles; Article 45 is only 9 words ("No citizen shall be exiled").
- Schedule 5 (federal powers, a long list) is missed for the police question (row 45); Schedule 6 is found.
- Article 46 ("remedies in the manner of Article 133 or 144") is a one-line pointer; 133 is found at rank 1.

**What "All" changes:**
- Labour: no question lost; rows 19 and 96 drop one rank each. Constitution commissions ("commission" in row 19) and an Annual Report Article ("yearly reviews" in row 96) move in above them.
- Constitution: row 48 (child in a factory) goes from rank 1 to rank 56, row 3's Article 22 from 8 to a miss. The reranker only reads the top 50 pieces from the fast search, and in the combined pool the Labour Act's many "work / employ" pieces fill those 50 places, so Article 39 never reaches the reranker. Not changed yet: it is an experiment for after the checkpoint.

**Interview version:**
I added the Constitution behind an Act filter without changing a single Labour prompt, and proved it by comparing all 100 prompt texts, after a cache-based check turned out not to apply.
On a new 60-question dev set the Constitution gets Recall@10 0.906; searching both Acts together costs it 0.03, because one Act's pieces can fill the reranker's candidate list.

## Step 23: Gemini runs, a gold for "All", the district table and a candidate experiment (Stage A.8, 23 Dec 2026)

**What:** Ayush ran Gemini on the 60 Constitution dev questions and on the 100 Labour questions under "All". Then: two dev-set label fixes, a `gold_all` column, a fix for the Schedule 4 table, latency without retry waits, and one experiment (reranker candidates per Act).

**Why:** The Labour baseline had to hold under "All". Under "All", a question can be answered correctly from the other law, and the strict gold did not allow that.

**End to end (`gemini-3.1-flash-lite`, top 10, RRF):**

| Run | Questions | In pile | Cited | Wrongly refused | No-answer refused |
|---|---|---|---|---|---|
| Labour, Labour filter (baseline) | 100 | 0.960 | 0.960 | 8, 83 | 25 / 25 |
| Labour, "All" | 100 | 0.960 | 0.960 | 83 | 25 / 25 |
| Constitution, Constitution filter | 60 | 0.906 | 0.885 | 7, 13, 54 | 12 / 12 |

- Labour under "All": only row 8 changed. It is now a **mixed answer**, not a refusal. Its gold (Section 2, definitions) is still not in the pile. The answer quotes the Constitution's definition of "labourer" from Article 34, then says the sections do not answer. The quote is accurate and close to the Act's own definition 2(x), but that definition is written "for the purposes of this Article", and the question asks about the Labour Act. Judged: supported but partly correct, not harmful. It is not added to `gold_all`.
- Constitution: the 3 wrong refusals are all retrieval misses (gold not in the pile). The multi questions 3, 35, 45, 50 and 59 are only partly cited.

**Latency without waiting.** The saved times included 503 waits (1 to 8 minutes) and the Mac sleeping. The waits were not recorded, so I left out every answer whose Gemini call took 60 s or more, because any wait is at least 60 s.

| Run | Answers timed | p50 | p95 | Input tokens | Cost / 1,000 |
|---|---|---|---|---|---|
| Labour, "All" | 89 of 100 | 5.8 s | 14.9 s | 3,297 | $0.92 |
| Constitution | 54 of 60 | 4.4 s | 36.1 s | 4,073 | $1.09 |

The p95 values are still not clean. A few Gemini calls took 20–56 s with no retry, and the files cannot show whether the Mac slept. **Fix for next time:** `llm.py` now measures the time spent in retry waits (`wait_seconds`), and the reports subtract it. Old runs skip the answers where a wait may hide, and say how many.

**Dev-set check (10 questions, by hand):** 8 of 10 correct.
- Row 50 (trade unions): Article 17(2)(d), the freedom to form unions, also answers, so it is now multi `34;17`.
- Row 24 (President: term limit and term length): the proposal was Article 64 only. Reading both Articles: 64(2) gives the two-term limit, but the five-year term is in 63(1), so it stays `63;64`.

**`gold_all` (a correct section from either Act counts under "All"):**
- Format: groups separated by `;`, alternatives inside a group by `|`, keys like `constitution:39|labour:5`. An empty cell means the same as the strict gold. A not_in_act row with a `gold_all` is answerable under "All".
- Labelled by reading both texts, never with the search system:

| Set | Row | Question (short) | gold_all |
|---|---|---|---|
| Labour | 70 | Same work, man paid more | Section 7 or Article 18 (18(4)) |
| Labour | 83 | Work without pay or be reported to police | Section 4 or Article 29 (29(4)) |
| Constitution | 48 | 15-year-old in a factory | Article 39 or Section 5 |
| Constitution | 50 | Can workers form a union | (Article 34 or Section 8) and Article 17 |
| Constitution | 51 | Woman paid less for the same job | Article 18 or Section 7 |
| Constitution | 4 | Paid holidays per year (was not_in_act) | Section 41 or 43 |
| Constitution | 14 | Overtime pay (was not_in_act) | Section 31 |
| Constitution | 19 | Weeks off after giving birth (was not_in_act) | Section 45 |
| Constitution | 27 | Gratuity on closure (was not_in_act) | Section 53 |

- Kept as not answered under "All", on purpose: Constitution row 9 (lowest salary: the Labour Act only says the Ministry fixes it, no amount, like Labour row 29); Labour rows 55 and 100 (cameras, reading emails: Article 28 gives a general right to privacy but says nothing about employers); Labour row 10 (child minimum age: Article 39 bans children in factories but gives no age).

**Schedule 4 (provinces and districts).** The PDF prints the provinces in side-by-side columns, and the text came out with the columns mixed. The pattern was regular: a row of headings ("Province No. 1", "Province No. 2"), then the lists in the same left-to-right order, each starting again at 1. **Fix:** `split.py` regroups the lists with the expected-next-number rule (the k-th list goes to the k-th heading), and stops with an error if the numbers or counts do not fit. I checked the column positions on the PDF pages. Result: 14 / 8 / 13 / 11 / 12 / 10 / 9 = 77 entries (75 districts, with Nawalparasi and Rukum split in two). `make_pieces.py` now makes one piece per province (1,130 pieces in total, still 0 over 512 tokens). Only Schedule 4 changed, and the Labour files rebuilt byte for byte. Schedule 4 stays searchable.

**Retrieval with the final labels:**

| Questions | Searched in | Gold | Recall@10 | MRR |
|---|---|---|---|---|
| Labour (75) | Labour | strict | 0.960 | 0.766 |
| Labour (75) | All | strict = "All" gold | 0.960 | 0.757 |
| Constitution (48) | Constitution | strict | 0.906 | 0.710 |
| Constitution (48) | All | strict | 0.865 | 0.665 |
| Constitution (52) | All | "All" gold | 0.875 | 0.703 |

(The strict "All" number fell from 0.875 to 0.865 because row 50 became multi and Article 17 is not found under "All".) Gemini's "cited" under the "All" gold is the same as strict for the Labour run: Article 18 and Article 29 were not retrieved for rows 70 and 83.

**Experiment: reranker candidates per Act.** Under "All" the reranker reads the top 50 pieces of the combined fast search, and Labour pieces filled all 50 for row 48. Change: take the top N pieces of each Act, then rerank together.

| Candidates | Labour "All" R@10 / MRR | Constitution "All" ("All" gold) R@10 / MRR | Reranker p50 |
|---|---|---|---|
| 50 in total (now) | 0.960 / 0.757 | 0.875 / 0.703 | 3.6 / 3.2 s |
| 50 per Act | 0.953 / 0.754 | 0.875 / 0.702 | 5.1 / 5.0 s |
| 25 per Act | 0.947 / 0.739 | 0.846 / 0.698 | 2.8 / 3.2 s |

**Rejected** (the rule: keep only if "All" improves). The reranker part worked: for row 48, Article 39 went from never read to **reranker rank 1**, and Labour Section 5 to rank 2. But RRF adds the fast-search list, where Article 39 is at rank 56: 1/61 + 1/116 = 0.025, while a section at about rank 5 in both lists gets 2/65 = 0.031. RRF rewards "fairly good in both lists" over "best in one". So under "All" the bottleneck is the fast search inside RRF, not the candidate list. The option stays in `eval_retrieval.py` (`per_act=50`), off by default, so the experiment can be repeated.

**Problems and fixes:**
- Latency mixed with retry waits and sleep. Fix: `wait_seconds` from now on; for old runs, leave out answers that might hide a wait.
- The Schedule 4 columns were mixed. Fix: regroup with the expected-next-number rule, checked against the PDF.
- The first background check of the "All" gold ran during the Schedule 4 rebuild. I stopped it and measured again on the final data.

**Interview version:**
When a question can be answered by two laws, I score a hit for a correct section from either, and I report the strict score next to it.
Giving each law its own reranker candidates fixed the reranker but not the result, because rank fusion still leaned on the weaker first-stage search.

## Step 24: A web app: FastAPI backend and a React page (Stage B, 23 Dec 2026)

**What:** A FastAPI server (`src/api.py`) around the same pipeline the evaluation uses, and a React + Vite + TypeScript + Tailwind page in `frontend/`. One server answers the API and serves the built page.

**Why:** The Gradio demo could only show one law and plain text. A real API with a separate page lets the citations open the exact law text beside the answer, lets the user pick a law, and is what a deployed product would look like.

**The API:**
- `POST /ask` (question + Act filter, default Labour) returns:
  - the answer and whether it is a refusal;
  - the citations, each with its law's name and full text;
  - `invalid_citations` (cited numbers that do not exist, kept out of the citations but never lost);
  - the 10 sections searched, with the cited ones marked;
  - the time taken without retry waits.
- `GET /acts` lists the laws and filters, with three example questions each from the dev sets (never the blind set).
- `GET /section/{act}/{number}` returns any section, Article, Schedule or the Preamble.
- `GET /health` says whether the server is up and the models are loaded.

**Design choices:**
- `create_app(load_system)` takes the function that loads the pipelines. The real server loads both models once at startup (about 13 s) and shares them across the three filters. The tests pass fake pipelines, so they need no models or key.
- **Questions are answered one at a time (a lock).** The models and the daily count are shared, and for one small server this is simpler and safer than running in parallel. The cost: a second visitor waits for the first.
- Errors: empty or too-long questions and unknown filters get 400 before any search; the daily limit and Gemini's 429 get 429; other Gemini failures get 503. The server prints only the kind of error, never the question (a test checks this).
- The page remembers the law the user last chose, and starts on the Labour Act, never on "Both laws" ("All" is weaker than either law alone, Step 23).
- The page finds citations in the answer with the same rules as `metrics.numbers_after` in Python, so the page and the scoring read citations the same way. A citation of a section that does not exist is shown struck through, with a warning under the answer.
- During development, Vite forwards the API paths to FastAPI, so there are no cross-origin settings to get wrong.

**Problems and fixes:**
- **Download size.** I looked up every package's size in the npm registry before installing: 97 packages, 93 MB on disk (the estimate was about 88 MB). Most of it is three native binaries for this Mac: the TypeScript 7 compiler (30 MB), Vite's bundler (23 MB) and the CSS tool (9 MB).
- **The type check failed twice.** The page's tests use Node's own test runner (no extra packages), whose modules the browser settings do not know, so the test file is left out of the type check (Node runs it directly). The CSS import needed Vite's type declarations (`vite-env.d.ts`).
- **Testing without the key.** A real `/ask` would read `.env` and call Gemini, which Ayush starts himself. Instead, a scratch server used the real models and data with a fake model. Over real HTTP, the built page loaded; a "Both laws" maternity question found Labour Section 45; the made-up Section 999 came back in `invalid_citations`; and the server log did not contain the question.

**Results:**

| Check | Result |
|---|---|
| Python tests | 125 passed (16 for the API) |
| Page tests (`npm test`) | 7 passed (citation finding) |
| Type check + build | passed; page 72 KB gzipped (JS) + 4 KB (CSS) |
| Real data, read-only endpoints | all work; startup about 13 s |
| Real `/ask` with Gemini | not run yet (Ayush); done 23 Dec, see Step 27 |

**Interview version:**
I wrapped the RAG pipeline in a FastAPI service that loads its models once, never logs questions, and returns each citation with the exact law text, so the React page can show the source beside the answer.
Every endpoint is tested with fake pipelines, so the tests run in a second without models or an API key.

## Step 25: The Ainbodh redesign, small fixes after review, and a README for both laws (Stage B, 23 Dec 2026)

**What:** The page was redesigned and named **Ainbodh** (ऐन "Act" + बोध "understanding"). After Ayush reviewed it, six small fixes followed. Then the README was rewritten for both laws and the web app, with a screenshot.

**Why:** The first page worked but looked like a form. A user needs the answer, the source and the exact law text close together. The README still described only the Labour Act.

**The redesign (no new npm packages; icons are inline SVG, fonts are system fonts):**
- A start screen with the law picker inside the search box and example questions per law.
- Answers with numbered chips [1][2] and source cards. A chip opens a panel beside the answer with the law text.
- The law text is reflowed into real paragraphs (`frontend/src/reflow.ts`). The PDF breaks lines in the middle of sentences, so the page joins them back and starts a new paragraph only at a marker like (1) or (a). The cited sub-sections are highlighted.
- Refusals are a calm card, not an error, with the sections that were checked and a "Search both laws instead" button.
- Follow-up questions in one thread (in memory only), loading skeletons, dark mode, a phone layout.

**Fixes after review:**

| # | Problem | Fix |
|---|---|---|
| 1 | The "not legal advice" text floated between the answer and the input bar | One small line under the input bar; the full footer stays on the start screen |
| 2 | Long questions pushed the answer down | Question heading 18 px on phones, 20 px on desktop (was 22 / 27 px) |
| 3 | On phones the last source card stayed under the fixed input bar | The thread's bottom space now follows the bar's real height (a `ResizeObserver`), because the text box grows as you type |
| 4 | "Closest sections" on a refusal suggested the sections were related | "Sections we checked": they are only the top search results |
| 5 | The saved law used the old project name as its key | `ainbodh-act`; each browser starts once on the Labour Act again |
| 6 | Dark mode should start from the system setting and remember a switch | Already worked this way; checked rather than changed |

**Problem:** the first padding fix idea was a bigger fixed number. It would break again as soon as someone typed a long follow-up, because the box grows to 220 px. **Fix:** measure the bar instead of guessing.

**How it was checked (no API key):** a scratch server ran the real search on the real data, with Gemini replaced by the saved real answers from the evaluation runs. A script drove headless Chrome and checked each fix.

| Check | Result |
|---|---|
| Dark mode: no saved choice, system dark / light | dark / light |
| Dark mode: switched, then reloaded with the opposite system setting | the choice is kept, both ways |
| Old key `nepal-law-qa-act` set to Constitution | ignored, starts on Labour |
| Choice saved as `ainbodh-act` and kept after reload | yes |
| One advice line, inside the input bar (desktop and phone) | yes |
| Last source card ends above the input box (phone, scrolled to the end) | yes (card ends at 591 px, box starts at 699 px) |
| Refusal label | "Sections we checked" |
| Python tests / page tests | 125 / 26 passed |
| Reflowed text vs. original, word for word | same words in all 501 sections and Articles |

**README:** now named Ainbodh, with both laws. The Labour Act numbers stay the main results. The Constitution has its own section, marked dev set and in progress, because its answers are not hand-labelled yet. It adds a table of citation styles and refusal sentences per filter, the "both laws" cost, the web app's features and the screenshot (`docs/screenshot.png`).

**Interview version:**
I designed the page around checking the source: every citation opens the exact law text beside the answer, with the cited sub-section highlighted.
I tested the UI fixes in a headless browser against the real search and saved model answers, so the checks cost nothing and needed no API key.

## Step 26: The page reads citations exactly like the scoring code (Stage B, 23 Dec 2026)

**What:** The page now finds a citation anywhere in the answer, not only inside square brackets, with the same patterns as `metrics.numbers_after`. The citation examples live in one file, `tests/citation_cases.json` (24 cases), and both the Python tests and the page tests read it.

**Why:** The scoring code counts "(Section 45)" or "matters in Schedule-6" as citations, but the page made chips only from `[...]`. The API still sent those sections, so a source card appeared, but the text had no chip next to the words. The page and the numbers described slightly different systems.

**Measured before changing (all 660 saved answers in `eval/`):**

| Reading | Answers where page and scoring disagree |
|---|---|
| Before (page reads only brackets) | 67 of 660 (66 refusals that name the nearest section in plain words, 1 real answer: Constitution row 38, "Schedule-6") |
| After | **0 of 660** |

The refusals never showed chips (the API sends no citations for a clean refusal), so the one real answer was the visible effect.

**How:**
- `citations.ts` copies the Python patterns exactly. Two small differences were removed: the page allowed a hyphen after "Section" and "Article" (Python allows it only for "Schedule"), and it needed a word boundary before the unit word.
- A citation outside brackets keeps its words, and its chip goes right after them: "(Section 45 ¹)". A citation inside `[...]` is still replaced by its chips.
- Sources are numbered in reading order across brackets and plain mentions.
- `metrics.py` is unchanged, so every evaluation number stays the same.

**Problem noticed, not fixed here:** in row 38 the bullets come straight after a normal line with no blank line, so the page shows them inline as "* If the Bill…". `toBlocks` makes a list only when every line of a paragraph is a bullet.

**Results:** Python tests 126 passed, page tests 32 passed, build passed, row 38 checked in headless Chrome (chip 2 after "Schedule-6").

**Interview version:**
When one rule exists in Python and in TypeScript, I keep the examples in one shared file that both test suites read, so neither side can change alone.
I measured the gap on all 660 saved answers first: 67 disagreed, and after the change none did.

## Step 27: The real end-to-end check, lone citations, and Stage B closed (23 Dec 2026)

**What:** Ayush ran the app in his browser with the real Gemini model. One small display bug came out of it and was fixed. Stage B is closed.

**The end-to-end check (Ayush, real Gemini, built page served by FastAPI):**

| Filter | Question | Result |
|---|---|---|
| Labour Act | Overtime | Answered, cites Sections 31 and 19 |
| Constitution | Arrest | Answered, cites Article 20 |
| Constitution | Speed limit | Refused (the Constitution does not cover it) |
| Both laws | Maternity | Answered, cites Section 45, 3.0 s |

**Why it mattered:** every API test uses a fake pipeline (C4 question at B.C). Only a real call shows how the real model writes its answers, and this one found a format the tests had never seen.

**Problem:** in the maternity answer, Gemini put the citation in its own paragraph after the text, so chip "1" stood alone on a new line. The saved runs have the same shape in 15 answers, all from the "Both laws" run, for example:

```
...inform the local administration and the concerned Labour Office.

[Labour Act, Section 121]
```

**Fix (`toBlocks` in `frontend/src/answerText.ts`):**
- A paragraph that is only citations joins the end of the block before it (the paragraph, or the last bullet of a list).
- A line that is only citations joins the line before it, so a citation on its own line inside a list no longer breaks the list.
- "Only citations" means bracketed citations plus spaces and end punctuation. "[note]" or a sentence does not count. A citation that is the whole answer stays where it is.

**Results:**

| Check | Result |
|---|---|
| Page tests | 36 passed (4 new) |
| Lone citations left in the 660 saved answers after the change | 0 |
| Page vs scoring citation reading on the 660 answers | still 0 differ (the scoring code is unchanged) |

**Stage B summary:** a FastAPI backend and a React page around the same pipeline the evaluation uses. The page is named Ainbodh. Citations open the exact law text beside the answer, and the page reads citations by the scoring code's rules. Every endpoint is tested with fakes, and one real check runs with Gemini.

**Interview version:**
My unit tests used a fake model, so I always finish with one real end-to-end run. It found a format the fakes never produced: a citation on its own line.
I fixed it on the page, without changing the prompt or the scoring, and checked it against 660 saved real answers.

## Step 28: Bigger dev sets, written while reading the law (Stage 3.0, 24 Dec 2026)

**What:** 26 new Labour questions (rows 101–126) and 48 new Constitution questions (rows 61–108).

**Why:** with 75 answerable Labour questions, one question moves Recall@10 by 1.3 points, and the Constitution set (48 answerable) by 2 points. A fix that wins one question could be noise.

**How:**
- Sections were drawn at random (seed 20261224) from those no question used yet: 30 Labour sections, 50 Constitution units.
- For each one, I read the section and wrote a question in everyday words. Gold labels come from reading the section and searching the whole Act for the same rule. The search system was never used for labelling, and `eval/blind/` was not opened.
- Labour: 26 single questions. Row 110 (trade union) also has "Both laws" gold: Section 8, or Article 34 or 17.
- Constitution: 40 answerable (including one multi, 222;223) and 8 not_in_act (stealing, smoking in public, rubbish fines, Bitcoin, helmets, drones, driving licence age, drinking age).

**Problem:** two draft refusal questions were in fact answered by the law. "Murder" is partly covered by Article 16 (right to live with dignity). "Drunk driving" is covered by Labour Section 86 (alcohol before driving). Both were dropped.

**Problem 2:** the hand-labelling tool picks its sample from the golden set. Adding rows changed 10 of the 25 Stage 2 sample ids. Fix: the sample only uses rows up to 100 (`STAGE2_LAST_ID`), so the old labels still match the same 25 questions (checked).

**Also:** the labelling tool now shows Constitution answers (`act=constitution`) and picks 15 real answers (not refusals) from the existing Constitution run.

**Watch out:** the new questions are easier than the old ones. They were written right after reading the section, so their words sit close to the law's words. Old Constitution 60: Recall@10 0.906. New 40: 1.000.

**Interview version:**
I grew the dev sets by drawing unused sections at random and writing questions while reading the law, never from the system's output.
The new questions turned out easier, so I report old and new rows separately.

## Step 29: Retrieval-only experiments: weights, depth, Section 2, the topic-word trap (Stage 3, 24 Dec 2026)

**What:** four separate experiments, no Gemini calls. Each is scored under the three filters (Labour, Constitution, All) on the old rows (for comparison with the baseline) and on all rows.

**Method: a score cache.** The reranker scores each (question, piece) pair on its own. So I scored the top 100 pieces of every question once and saved the scores. Every depth (50/75/100) and every RRF weight can then be tried offline in seconds. Check: the cache reproduced the official baselines exactly (Labour 0.960/0.766, Constitution 0.906/0.710).

**Weighted RRF:** score = 1/(60 + fast rank) + w × 1/(60 + reranker rank).

### Experiment 1: Section 2 split (3.2): KEPT

Section 2 (Definitions) was one piece of more than 512 tokens, so the model only read its start. Split into one piece per definition with the expected-next-letter rule ((a) then (b) ...). This gives 26 pieces of 34–108 tokens; Labour pieces go from 547 to 572. Checks: the pieces join back to the original text; every other piece and vector is unchanged (vector difference 0.0).

| Labour filter, old 100 | Recall@10 | MRR |
|---|---|---|
| Baseline | 0.960 | 0.766 |
| Section 2 split (official script) | **0.973** | **0.777** |

- Row 8 fixed: the definition is now fast-search rank 1 and reranker rank 2.
- No new misses. Under All: Labour 0.973/0.768 (was 0.960/0.757); Constitution unchanged.
- Crowding: definitions take 0.74 of the 50 reranker places on average, and at most 9.
- A second variant (5 pieces, groups of definitions) scored 0.973/0.772. I kept one piece per definition: simpler, matches the plan, better MRR.
- Not fixed: Section 94 piece 1 is still 693 tokens.

### Experiment 2: weighted RRF (3.6) and rerank depth (3.7): ONE CLOSE CALL

On the new Labour pieces (w = 1, depth 50 is the new baseline):

| Depth, w | Labour old 100 | Labour old 100 under All | Constitution old 60 | Constitution 108 | Constitution new rows (held out) | Constitution under All, All gold, old |
|---|---|---|---|---|---|---|
| 50, 1 (baseline) | 0.973/0.777 | 0.973/0.768 | 0.906/0.710 | 0.949/0.748 | 1.000/0.793 | 0.875/0.703 |
| 50, 1.5 | 0.960/0.760 | 0.960/0.751 | 0.927/0.733 | 0.960/0.776 | 1.000/0.828 | 0.894/0.725 |
| 50, 2 | 0.960/0.768 | 0.960/0.767 | 0.927/0.741 | 0.960/0.780 | 1.000/0.827 | 0.894/0.734 |
| 50, 3 | 0.967/0.765 | 0.967/0.764 | 0.927/0.766 | 0.960/0.783 | 1.000/0.804 | 0.913/0.759 |
| 75, 1.5 | 0.980/0.760 | 0.980/0.758 | 0.927/0.737 | 0.960/0.778 | 1.000/0.827 | 0.894/0.731 |
| 100, 1 | 0.967/0.781 | 0.967/0.774 | 0.906/0.716 | 0.949/0.750 | 1.000/0.792 | 0.894/0.711 |
| 100, 2 | 0.980/0.767 | 0.973/0.766 | 0.948/0.750 | 0.972/0.780 | 1.000/0.816 | 0.894/0.742 |

- **Labour:** no weight and no depth beats the split baseline on both numbers. Keep w = 1, depth 50.
- **Constitution:** every weight above 1 helps on the old rows and on the held-out new rows. w = 2 at depth 50 finds row 54; depth 100 also finds row 7.
- **Under All:** one weight applies to both laws' questions. Weights that help the Constitution cost Labour (for example w = 3: Labour 0.973/0.768 → 0.967/0.764). Boosting only the Constitution's sections under All collapsed Labour (0.880/0.551 at w = 2). Rejected.
- **Speed:** reranker time grows with the number of pieces: depth 75 ≈ 1.5×, depth 100 ≈ 2× (about 3.5 s → 7 s per question measured under load). A clean timing failed: the Mac was on battery in Low Power Mode, so the numbers meant nothing and I stopped it. Weight changes cost no time.

### Experiment 3: what the reranker reads (for the topic-word trap): DROPPED

Today the reranker reads the label and the text. I tried "Section N: Title | text" (title) and the text only (plain).

| Reranker reads | Labour old 100 (old pieces) | Constitution old 60 | Constitution 108 |
|---|---|---|---|
| Label + text (now) | 0.960/0.766 | 0.906/0.710 | 0.949/0.748 |
| Title + text | 0.967/0.764 | 0.906/0.725 | 0.949/0.778 |
| Text only | 0.960/0.760 | 0.906/0.720 | 0.949/0.763 |

Neither variant finds a new Constitution section, and both drop Labour MRR below the rule. Dropped.

### Experiment 4: the topic-word trap (3.8): no clean fix without an LLM

| Row | Question (short) | Gold | Fast rank | Reranker rank | What wins instead |
|---|---|---|---|---|---|
| Constitution 7 | refused treatment in an emergency | Art 35 | 43 | 1 | "emergency" → Art 273 (state of emergency) |
| Constitution 13 | information on road spending | Art 27 | 111 | not in 100 | finance and audit Articles |
| Constitution 54 | thrown out of the country as punishment | Art 45 | 21 | 7 | citizenship Articles |
| Labour 83 | "work without pay or I tell the police" | Sec 4 | 59 | not in 100 | the law says "forced labour" |
| Labour 94 | agency has no licence | Sec 66 | 33 | 1 | licence Sections |
| Labour 120 (new) | labour office says not theirs | Sec 159 | – | – | complaint Sections |

- Rows 7, 54 and 94: the reranker already knows the answer; the fast search buries it. Trusting the reranker more (Experiment 2) is the no-LLM fix, and it works only for the Constitution.
- Rows 13 and 83: neither model connects the user's words to the law's words. That needs the question rewritten into legal terms: Stage 4 (or a hand-written synonym list, which would only fit our own questions).

**Interview version:**
I cached cross-encoder scores once and swept fusion weights and depths offline, so dozens of settings cost no model time. Splitting the oversized definitions section was the only change that helped everywhere.
Trusting the reranker more helped the Constitution but hurt the Labour Act, so a single global weight was the wrong idea.

## Step 30: Decisions at 3.C: the Constitution weight, Section 94, and row 27 (24 Dec 2026)

**What:** three changes Ayush approved at the Stage 3 checkpoint. Each is a separate commit.

### 1. Reranker weight 2 for the Constitution filter only

`config.RERANK_WEIGHT = {"labour": 1, "constitution": 2, "all": 1}`. Under the Constitution filter, RRF gives a section 1/(60 + fast rank) + 2/(60 + reranker rank). Depth stays at 50, so there is no speed cost.

**How it was chosen:** on the dev set (the original 60 rows). It was then checked on the 48 new rows, which were written before any tuning. **It still has to be confirmed on the blind questions at the end**, because the weight was picked by looking at dev numbers.

| Constitution filter (official script) | Recall@10 | MRR |
|---|---|---|
| Old 60 rows, weight 1 | 0.906 | 0.710 |
| Old 60 rows, weight 2 | **0.927** | **0.741** |
| All 108 rows, weight 1 | 0.949 | 0.748 |
| All 108 rows, weight 2 | **0.960** | **0.780** |
| New rows only (held out), weight 1 → 2 | 1.000 → 1.000 | 0.793 → 0.827 |

Row 54 is found now. Labour and "All" keep weight 1, and their results are unchanged (a weight of 1.0 is the same arithmetic as before).

### 2. Section 94 split like Section 2

Section 94(1) (the Labour Office's powers, clauses (a) to (q)) was the last Labour piece over the 512-token limit (693 tokens). The same expected-next-letter rule now cuts it into one piece per clause; sub-sections (2) and (3) are unchanged. Labour pieces: 572 → 588. **No Labour piece is over the limit now.**

**Checks:** the 569 other pieces are identical and their vectors differ by 0.0; the new pieces join back to the original text; the Constitution pieces are unchanged.

| Section 94 split | Labour old 100 | Labour 126 | Labour under All, old 100 | Constitution under All, All gold, old 60 |
|---|---|---|---|---|
| Before | 0.973/0.777 | 0.970/0.786 | 0.973/0.768 | 0.875/0.703 |
| After | 0.973/0.777 | 0.970/0.786 | 0.973/0.768 | 0.875/0.703 |

**What did change:** 16 of 126 Labour top-10 lists (7 only in order; in 9 one non-gold section swapped for another), and 3 Constitution lists under All. Section 94 now appears in 9 Labour top 10s instead of 5, mostly for inspector questions (16, 18, 112, 116) and once oddly (92, Armed Police). No gold section left a top 10. So the scores are the same, but Gemini sees a slightly different pile for those questions.

### 3. Row 27: Section 106 or 107

"How often does the government look again at the minimum wage?" Section 106(1) says the Ministry fixes the minimum wage "in every two years"; 107(4) says the committee starts its review every two years. Both answer it. The gold is now `106|107`: **either counts**.

**Code:** the strict gold can now hold alternatives with `|`, the same syntax as the "All" gold. Scoring uses the group functions (a group counts once when any of its sections is found or cited). Without `|`, this is exactly the old recall and MRR: **all 660 saved answers score identically** with the old and new code. The reference answer now mentions 106(1) as well. Ayush's Stage 2 hand label for row 27 ("Correct & supported", citing both) is unchanged.

| Labour filter | Old 100 | 126 |
|---|---|---|
| Row 27 = 107 only | 0.973/0.777 | 0.970/0.786 |
| Row 27 = 106 or 107 | 0.973/**0.784** | 0.970/**0.791** |

Only MRR moves: 106 was at rank 1 and 107 at rank 2, so row 27 goes from 1/2 to 1/1. Under All, Labour old 100: 0.973/0.768 → 0.973/0.775.

**New retrieval baseline (before the Gemini run):**

| Filter | Old rows | All rows |
|---|---|---|
| Labour | 0.973 / 0.784 | 0.970 / 0.791 |
| Constitution | 0.927 / 0.741 | 0.960 / 0.780 |
| Labour under All | 0.973 / 0.775 | 0.970 / 0.779 |
| Constitution under All (All gold) | 0.875 / 0.703 | 0.929 / 0.742 |

**Interview version:**
I picked the Constitution's fusion weight on the dev set and checked it on questions written before tuning, but I still treat it as unconfirmed until the blind test.
When a label was too strict I didn't just change the number: I made "either section counts" a proper feature and checked that every old score stayed the same.

## Step 31: The Stage 3 Gemini runs, two harmful answers checked, and hung calls (24 Dec 2026)

**What:** Ayush ran the final Stage 3 settings with Gemini (`tag=stage3`): Labour 126 questions, Constitution 108, Labour under All 126 (71 answers from the cache, 55 new calls). Plugged in, Low Power Mode off.

**Results on the old rows, against the baseline.** Both runs are scored with today's gold labels (Labour row 27 = 106 or 107; Constitution row 50 = Articles 34 and 17), so label changes don't show up as flips:

| Run | Pile | Cited | MRR | Wrongly refused | No-answer refused |
|---|---|---|---|---|---|
| Labour, baseline (100) | 0.960 | 0.960 | 0.772 | 8, 83 | 25/25 |
| Labour, Stage 3 (100) | **0.973** | **0.973** | **0.784** | 83, 94 | 25/25 |
| Constitution, baseline (60) | 0.906 | 0.885 | 0.710 | 7, 13, 54 | 12/12 |
| Constitution, Stage 3 (60) | **0.927** | **0.917** | **0.741** | 7, 13 | 12/12 |
| Labour under All, baseline (100) | 0.960 | 0.960 | 0.764 | 83 | 25/25 |
| Labour under All, Stage 3 (100) | **0.973** | **0.973** | **0.775** | 83 | 25/25 |

**New rows (written in Stage 3.0, never used for tuning):**

| Run | Answerable | Pile | Cited | MRR | Problems |
|---|---|---|---|---|---|
| Labour, rows 101–126 | 26 | 0.962 | 0.962 | 0.812 | row 120 (answered without its gold section) |
| Constitution, rows 61–108 | 40 | 1.000 | 1.000 | 0.827 | none; 8/8 no-answer refused |
| Labour under All, rows 101–126 | 26 | 0.962 | 0.962 | 0.793 | row 120 |

- Fixed: Labour row 8 (Section 2 split) and Constitution row 54 (weight 2).
- Row 94 (Labour filter) went from a harmful answer to a wrong refusal (next part).
- Constitution partial multis 35, 45, 50 and 59 remain. Row 3 is now fully cited.

### Rows 94 and 120: harmful again?

Rubric: "Faithful but wrong" = the quote matches the cited section, but a different, more specific section decides the case. Harmful. These are my readings; Ayush's labels are final.

| Row | Run | What it says | What the law says | Reading |
|---|---|---|---|---|
| 94 (unlicensed manpower agency: who is my employer?) | Labour | Refuses, then quotes 2(m) and says the sections don't cover an unlicensed agency | Section 66: the worker counts as the **main employer's** worker | Wrong refusal. Not harmful: it is honest about the gap. |
| 94 | Labour under All | Quotes 2(m) (employer includes a labour provider) and 2(l) (main employer) and stops there | Section 66 decides it, and Section 66 was not retrieved | **Faithful but wrong, harmful**: the reader is left thinking the agency is the employer. Almost the same text as the old "Both laws" run. |
| 120 (labour office says the complaint is not theirs to decide) | Labour and Labour under All | "You may appeal to the Labour Court within 35 days [Section 165]" | Section 159: the Office itself sets a date and sends the parties and the case file to the body that can decide | **Faithful but wrong, harmful** (both runs). 165(1) is quoted correctly, but the case is forwarded by the Office; no appeal is needed. One could argue a "no jurisdiction" decision is an Office decision under 165(1), so this is a judgement call for Ayush. |

Row 94 is the same retrieval miss as in Stage 2: the licence sections crowd out Section 66. Row 120 is a new miss of the same kind: the appeal and complaint sections crowd out Section 159. Both are Stage 4 targets.

**Ayush's labels (24 Dec):** row 120 = Faithful but wrong (harmful) in both runs, because Section 159 is the more specific rule. Saved per run (`faithfulness_labels_ayush_stage3_labour.csv`, `..._labour_all.csv`).

**Rule fixed before any blind result (Ayush):** on the 37 blind Constitution questions, retrieval only, weight 1 vs weight 2 once each. Weight 2 is confirmed if Recall@10 is not lower and MRR is higher; otherwise back to weight 1. Why the dev check is not enough: the weight was picked on the dev rows after trying several settings, and the 48 new rows were written close to the law's wording (1.000 recall), too easy and too few to separate a real gain from a 1–2 question fluke.

### Hung Gemini calls

**Problem:** with retry waits removed, the Gemini p95 was 64 s (Constitution) and 650 s (All). Normal answers take 1–2 s. 17 of 288 real calls took more than 30 s, and 12 of them 2 to 34 minutes. Several stopped at almost exactly 1,200 s.

| Run | Calls over 30 s (seconds, waits removed) | Total p50 / p95 without them |
|---|---|---|
| Labour | 23 (1,202), 98 (230), 100 (705), 114 (34) | 3.0 / 5.1 s |
| Constitution | 9 (64), 20 (2,036), 25 (1,206), 26 (76), 30 (803), 96 (1,201) | 2.9 / 10.9 s |
| Labour under All | 100 (47), 101 (1,203), 118 (650), 120 (118), 121 (219), 125 (1,700), 126 (125) | 3.4 / 8.9 s |

**Cause:** the google-genai client's request timeout is `None` by default, so a request that never gets an answer waits until something else gives up.

**Fix:** every request now has `http_options.timeout = 30 s` (`config.GEMINI_TIMEOUT_SECONDS`). A timeout is retried once at once (no wait), then raised. `eval_answers.py` then stops and resumes as with a 429. The API answers 504 with "The model took too long to answer. Please try again; it usually takes a few seconds." The question is still never printed.

**Checks:** 5 new tests (a real `httpx.ReadTimeout` is a timeout, one retry then success, a second timeout is raised, every request carries 30,000 ms, the API's 504). A real client call with a dummy key and a 1 ms timeout raised `httpx.ConnectTimeout`, which `is_timeout` recognises. 140 tests pass. Not yet seen: a real hang cut off by the new timeout.

**Change (Ayush):** stopping after one retry is right for the web app, but it meant restarting eval runs by hand. Now only `eval_answers.py` waits after a timeout like after a 503 (1, 2, 4, 8, 16 minutes, printing "Gemini timed out, waiting N minute(s), then trying again") and stops at the 6th timeout in a row on one question, with the usual resume message. The web app (`/ask`) keeps 30 s, one quick retry, then the 504. Waits stay out of latency. The 30 s of each timed-out try is still counted, because a user would wait that long too. 4 new tests; 144 pass.

**Second problem (question 3 of the prompt experiment stopped twice on "504 DEADLINE_EXCEEDED"):** the client sends our limit to Google as the server's deadline (header `X-Server-Timeout: 30`). When the server runs out of time, it answers 504 DEADLINE_EXCEEDED, a server error that `is_timeout` did not recognise, so the run stopped at once with no retry. Question 3's prompt is ordinary (2,470 words; average 2,917), and with the standard rules the same question took 1.1 s and 66 output tokens. The failed call's output is never returned, so a very long answer under the new rules is possible but not shown. **Fix:** 504 / DEADLINE_EXCEEDED counts as a timeout (eval: wait and retry; web app: the friendly 504). Eval runs get 120 s per try (`EVAL_GEMINI_TIMEOUT_SECONDS`, sent as `X-Server-Timeout: 120`); the web app keeps 30 s. 4 new tests; 148 pass.

**Speed with the Mac plugged in:** retrieval p50 1.4–1.8 s (it was about 3 s in Stage 2, and 9 s on battery in Low Power Mode). Labour total p50 3.0 s, p95 6.2 s with the hangs included, against 6.2 / 11.8 s at Stage 2. Part of that gain is the machine's power state, not the code.

**Interview version:**
The retrieval fixes moved every filter up by one or two questions without losing any refusals, and the held-out new rows held up.
My p95 latency was dominated by a handful of Gemini calls that hung for up to half an hour, because the client has no timeout by default. A 30-second limit with one retry turns a hang into a quick retry or a clear error.

## Step 32: A Constitution prompt that asks for conditions and provisos, and Stage 3 closed (24 Dec 2026)

**What:** Ayush's 15 hand labels on the old Constitution run showed answers that were true but incomplete: 12 "Partly correct". In 11 of the 12, the missing part was already in the Articles sent to Gemini. So the problem was how Gemini wrote, not what search found. Experiment: a new rule 4 for the Constitution filter only (option B, `rules=complete`):

> 4. When you use a clause, also give its conditions, provisos ("Provided that ...") and exceptions, and its time limits, each with its citation. If another clause of the same article answers part of the question, include it too. Keep the answer in plain English, and leave out clauses that do not bear on the question.

The Labour and "All" rules stayed byte for byte the same. "Before" = the Stage 3 Constitution run, labelled on the same 15 ids. Those answers differ from the first run's, because the weight-2 change gave 14 of the 15 questions a different pile.

**Results (same 15 ids, same retrieval, same model):**

| | Before (standard rules) | After (option B) |
|---|---|---|
| Correct & supported | 2 | **8** |
| Partly correct | 13 | 7 |
| Harmful | 0 | 0 |
| Cited (108 questions) | 0.955 | 0.955 |
| Wrongly refused | 7, 13 | 7, 13 |
| No-answer refused | 20/20 | 20/20 |
| Answer words (average, real answers) | 42 | 74 (longest 311) |
| Output tokens (average) | 52 | 89 |
| Cost per 1,000 questions | $1.09 | $1.16 |

Six labels changed, all from Partly correct to Correct & supported: rows 2 (the detention order and the preventive-detention proviso of 20(3)), 8 (the foreign-father proviso of 11(5)), 11, 20 (the illicit-property proviso of 25(2)), 28 (the vote of confidence in 76(4)) and 44. None got worse.

**Problems and caveats:**
- **Ayush knew which round was "after".** Fix: a hidden relabel. The 6 changed questions give 12 answers (both runs), mixed in a fixed random order (`hidden` mode; order saved in `eval/hidden_order_<labeller>.json`; `reveal` mode compares). Limit: the format can still give a run away (bullet lists, "Provided that…").
- **Option B changed two things in rule 4:** it asked for conditions and related clauses, and it dropped "short" ("Keep the answer short and in plain English" became "Keep the answer in plain English, and leave out clauses…"). The longer answers may come partly from losing "short". I wrote the rule and missed this when I proposed it. **Follow-up (not now):** option B with "Keep the answer short" put back, on the same 15 ids, labelled hidden. That separates the two effects: does the gain stay while answers get shorter?
- **Less plain English:** 22 of 86 answers are more than twice as long, and some copy the clause almost word for word (row 2 quotes 20(3) with its "Provided that").
- **Timeouts seen for real:** 6 calls hit the limit and were retried successfully (waits 60–120 s, left out of latency). Row 73 was a slow but working answer (80 s, 178 tokens) that the old 30 s limit would have cut off. Without those six, total p95 is 13.4 s (10.9 s before).

**Decision rule, fixed before any hidden label (Ayush):** keep option B for the Constitution filter if, in the hidden labels, the "after" answers get more Correct & supported than the "before" answers and no more harmful ones. Otherwise keep the standard rules. The default stays the standard rules until the hidden labels are done. The Labour prompt is not changed: a possible future experiment (Labour has 23 "Partly correct" of 73 in the Stage 2 labels).

### Stage 3 summary

| Kept | Effect |
|---|---|
| Section 2 split (one piece per definition) | Labour row 8 fixed; Labour 0.960/0.766 → 0.973/0.777 |
| Section 94 split | No piece over 512 tokens; scores unchanged |
| Reranker weight 2, Constitution filter only | 0.906/0.710 → 0.927/0.741; row 54 fixed; to be confirmed on the blind set by a rule fixed in advance |
| Gold alternatives (`106|107`) | Row 27 fair; all old scores identical |
| Gemini time limits (30 s web app, 120 s + waits for eval) | Hangs of up to 34 minutes become retries |

| Dropped | Why |
|---|---|
| Higher reranker weight or depth for Labour | No setting beat the baseline on both numbers |
| Weight under "All" (global or per law) | Helps the Constitution, hurts Labour |
| Reranker input variants (title or text only) | No new sections found; Labour MRR fell |

Gemini, old rows: Labour cited 0.960 → 0.973, Constitution 0.885 → 0.917, Labour under All 0.960 → 0.973. Every no-answer question still refused.

Still missed: Labour 83 (vocabulary), 94 (crowding; harmful under All), 120 (crowding; harmful), Constitution 7 and 13 (vocabulary). None of these can be fixed by weights or splits; they are the Stage 4 targets.

**Interview version:**
Hand labels showed my Constitution answers were true but incomplete, and the missing provisos were already in the context, so I changed the prompt, not the search: correct and supported answers rose from 2 to 8 of 15 at about 6% more cost.
Because I knew which answers were new, I set up a hidden relabel before trusting the gain.

**Hidden relabel result (Ayush):** option B 6 of 6 Correct & supported, standard rules 0 of 6, harmful 0 for both; all 12 hidden labels equal the open labels. By the fixed rule, **option B wins** and is now the Constitution filter's default (`prompting.DEFAULT_RULE_SET`). Labour and "All" rules are byte for byte unchanged (a test checks their sha256). `eval_answers.py` now refuses to resume a file whose saved answers used other rules, so the old Constitution file (standard rules) can't be mixed with new answers; a non-default rule set needs a tag. README updated: Constitution numbers for 108 questions and the 15-answer sample, marked as small.

**Stage 3 closed (24 Dec 2026, Ayush approved).** Next: the hidden relabel's result, then the Stage 4 plan (agentic RAG in plain Python, targeting Labour 83, 94, 120 and Constitution 7, 13).

## Step 33: Stage 4 planned, and the agent designed on paper (Stage 4.1, 24 Dec 2026)

**What:** the plan for agentic RAG in plain Python, its decision rule fixed before any agent run, and the design (state, steps, prompts, stopping rule, diagram) in `docs/PLAN.md`, Stage 4.

**A finding that changed the design:** at the depth we use (50 pieces), none of the five target sections even reaches the reranker. Their fast-search ranks are 33 (Labour 94), 38 (120), 43 (Constitution 7), 59 (Labour 83) and 111 (Constitution 13). I had called rows 7 and 94 "reranker rank 1" earlier, but that was at depth 100. So the fix must change the **query** (rewrite it into the law's words and search again), not the ranking.

**Two possible triggers for a retry:**

| Trigger | Extra calls | Can catch | Cannot catch |
|---|---|---|---|
| R: the answer is a refusal | none for answered questions | 83, 94 (Labour), 7, 13 | 120 and 94 under All (confident answers built on the wrong rule) |
| G: a grader checks the pile | one per question | possibly all five | depends on how well it judges "the deciding rule is missing" |

They are measured before building the loop: the grader runs once on the saved Stage 3 piles (234 calls), and its precision and recall for "not enough" are compared with the refusal signal, which costs nothing. The truth is already known: whether the gold section is in each pile.

**Decision rule (Ayush, fixed now):** the agent becomes the default only if it fixes at least 3 of the 5 targets, keeps 25/25 and 20/20 refusals, makes **no previously correct answer worse** (every changed answer hand-labelled hidden; any worse or harmful answer fails the rule), keeps cited at least as high, keeps Labour p95 under 10 s, and beats always-on rewrite with fewer calls.

**Interview version:**
Before building an agent I checked where the misses happen: all five were in the first-stage search, so the agent's job is to rewrite the query, not to rerank.
I measure the agent's trigger as a classifier first, and fixed the rule for keeping the agent before running it.

## Step 34: Measuring the retry trigger: grader vs refusal (Stage 4.2, 25 Dec 2026)

**What:** the grader read every saved Stage 3 pile once (Labour 126 + Constitution 108 = 234 calls, run by Ayush) and said whether the 10 sections are "enough" to answer. We scored it as a classifier for "the pile lacks a gold section", next to the free signal "the saved answer is a refusal". Truth comes from the gold labels; the grader never sees them.

**Results (answerable questions):**

| Law | Piles lacking gold | Signal | Flagged | Precision | Recall | Wrong flags | Missed |
|---|---|---|---|---|---|---|---|
| Labour (101) | 83, 94, 120 | Grader | 6 | 0.50 | 1.00 | 30, 73, 87 | none |
| | | Refusal | 2 | 1.00 | 0.67 | none | 120 |
| Constitution (88) | 7, 13, 35, 45, 59 | Grader | 4 | 0.50 | 0.40 | 15, 76 | 35, 45, 59 |
| | | Refusal | 2 | 1.00 | 0.40 | none | 35, 45, 59 |
| Both together (189) | 8 | Grader | 10 | 0.50 | **5/8 = 0.63** | 5 | 3 |
| | | Refusal | 4 | 1.00 | 4/8 = 0.50 | 0 | 4 |

No-answer questions: both signals flag all of them (25/25, 20/20), so every no-answer question will get a retry with either trigger. Grader cost: about 3,400 (Labour) and 4,100 (Constitution) input tokens per question, about the same as the answer itself, so it roughly doubles the calls and the cost per question.

**Decision (by the rule fixed in 4.2):** the **grader** is the trigger. Its recall is higher (5 of 8 vs 4 of 8; 5 of 5 targets vs 4 of 5), so this is not a tie. The one question only the grader catches is row 120, the harmful one (a confident answer built on the wrong rule). A refusal signal can never catch that kind of answer, because it only fires when the model refuses. The cost (one extra call per question, about +1.3 s at p50) is judged acceptable for now; the decision rule in 4.7 still checks it (Labour p95 under 10 s, fewer calls than always-on rewrite).

**This is a close call.** It rests on one question. The price: 5 wrong flags, and all 5 are correct, cited answers (30, 73, 87, 15, 76). Each of them would get a retry, and the rule "no previously correct answer worse" applies to them. On row 76 the grader even named the deciding clause (Article 105(1)) and still said "not enough": it is too strict, not blind.

**Problems seen:**
- **Neither signal catches a partly missing multi question** (Constitution 35, 45, 59). One gold section is in the pile, the answer uses it, and the grader says "enough". These are not Stage 4 targets; noted as a known limit.
- **The grader's legal terms are guesses from general legal vocabulary, not from the Act.** Right for 7 ("right to health") and 13 ("Right to information"), wrong for 83 ("coercion", "duress" instead of "forced labour"). The rewrite step must not trust them blindly.

**Decision changed (Ayush, 25 Dec): the trigger is the refusal signal.** My choice above missed condition 6 of the 4.7 rule: the agent must beat always-on rewrite **with fewer calls**. A grader-triggered agent makes at least 2 calls per question (grade + answer), the same as always-on rewrite (rewrite + answer), plus its retries, so it can never pass that condition. The refusal-triggered agent makes 1 call for an answered question and retries only after a refusal. The grader's gain is one question (120), against 5 false alarms on correct answers and double the cost. Row 120 still gets its chance in the 4.4 always-on rewrite. The grader code stays (`agent.py`, `grade_piles.py`, `GRADER_RULES`) as a possible optional "deep" mode.

**Lesson:** I applied the 4.2 rule ("better recall at acceptable cost") on its own and did not check the choice against the final decision rule. A step's local rule must be read together with the rule that decides the whole stage.

**Interview version:**
I scored the agent's trigger as a classifier before building the loop: an LLM grader caught 5 of 8 bad piles, the free "did it refuse?" signal caught 4, but half of the grader's flags were false alarms on correct answers.
I chose the free refusal trigger: a grader call on every question makes the agent as expensive as always rewriting, so it could never win on cost.

## Step 35: Do the grader's legal terms find the missing sections? (Stage 4.3a, 25 Dec 2026)

**What:** a free check before any rewrite call. For every question the grader flagged, its saved `legal_terms` became a second search query. Both queries run the normal search (fast search, top 50 to the reranker, RRF), and their two rankings are fused with RRF again (k = 60, equal weights). We measure whether the gold gets into the 50 reranker candidates, and into the top 10. Code: `Retriever.search_many`, `fuse_hit_lists`, `src/rewrite_queries.py check ... second=terms`. With one query the new search gives exactly the old numbers (Labour 0.970 / 0.791, Constitution 0.960 / 0.780).

**Results (answerable questions with a second query: Labour 6, Constitution 4):**

| Law | Search | All gold in the candidates | Recall@10 | MRR |
|---|---|---|---|---|
| Labour (101) | question alone | 98 | 0.970 | 0.791 |
| | question + terms | 101 | 0.980 | 0.801 |
| Constitution (88) | question alone | 84 | 0.960 | 0.780 |
| | question + terms | 86 | 0.972 | 0.786 |

| Target | Gold in candidates | Gold in top 10 |
|---|---|---|
| Labour 83 ("coercion, duress, ...") | yes (was no) | no |
| Labour 94 | yes (was no) | no |
| Labour 120 | yes (was no) | **yes** (rank 7) |
| Constitution 7 ("right to health") | yes (was no) | **yes** (rank 5) |
| Constitution 13 ("Right to information") | yes (was no) | no |

Nothing got worse: no question lost a gold section, no first gold ranked lower. The false flags 30, 87 and 15 even ranked their gold higher.

**What we learned:**
- **Finding is not the same as ranking.** A second query brought all 5 targets into the candidates, even row 83 with the "wrong" term "coercion". But with equal-weight RRF a section found by only one of the two queries gets half the score of one both queries agree on, so 3 of 5 stayed below rank 10.
- **Row 13 had the "right" term and still missed the top 10**, while row 83 had a "wrong" term and still reached the candidates. Whether a term is right by a lawyer's reading does not predict what the search does; only measuring does.
- These terms exist only for flagged questions, and the grader is no longer the trigger, so this is a measurement, not a method we will ship. It predicts that a rewrite can find the targets; the ranking step is where the gain may be lost.

**Interview version:**
Before paying for rewrites I tested free hints from a saved run: a second query brought all five missing sections into the reranker's candidates, but only two into the top 10.
So the risk is no longer "can we find it" but "does the fusion rank it high enough".

## Step 36: Real rewrites, checked by retrieval only (Stage 4.3b, 25 Dec 2026)

**What:** Gemini rewrote every dev question once (Labour 126, Constitution 108 = 234 calls, run by Ayush; about 190 input and 34 output tokens each; none unreadable; none named a section or article number). Then a free check searched with the question alone and with question + rewrite (two rankings fused with RRF).

**Answerable questions:**

| Law | Search | All gold in candidates | Recall@10 | MRR | First gold higher / lower |
|---|---|---|---|---|---|
| Labour (101) | question alone | 98 | 0.970 | 0.791 | |
| | question + rewrite | 100 | **0.990** | **0.843** | 22 / 7 |
| Constitution (88) | question alone | 84 | 0.960 | 0.780 | |
| | question + rewrite | 87 | **0.972** | **0.859** | 20 / 4 |

No question lost a gold section from the top 10. Eleven ranked their first gold lower (Labour 18, 41, 43, 62, 75, 109, 122; Constitution 34, 41, 61, 95), all still inside the top 10.

**Targets:** 3 of 5 now have the gold in the top 10: Labour **83** (rewrite: "forced labor"), Labour **120**, Constitution **7**. Still missing: Labour **94** (not even in the candidates: the rewrite said "an agency that lacks a valid license", not the Act's words "labour supplier" or "main employer"; the grader's terms had found it), and Constitution **13** (in the candidates, not the top 10, as with the terms). Partly missing multis: 45 and 59 unchanged (59's second gold is now a candidate).

**No-answer questions (Ayush's question):** every one of them got new sections in its top 10: on average 3.0 of 10 (Labour) and 3.5 of 10 (Constitution), from 1 up to 8 (Constitution 105, the helmet question). The rewrite assumes the law answers ("... under the traffic regulations ... of the Constitution of Nepal"), so its search pulls in whatever is closest. Some new sections are near misses that could tempt a false answer: Labour 59 (breastfeeding breaks) gets Section 46 (birth registration certificate); Constitution 9 (minimum wage) gets Articles 108 and 196 (remuneration of members of Parliament and the Provincial Assembly). The answer rules still decide; only an answer run shows whether they hold. With the refusal trigger, all 45 no-answer questions are retried (they are all refused first), so this risk applies to the agent as much as to always-on rewrite.

**What we learned:**
- A rewrite helps ranking a lot (MRR up 0.05 and 0.08) even where the gold was already found: the law's words agree with the law's text.
- The rewrite only knows general legal English, not this Act's own terms ("agency" instead of "labour supplier"). It cannot learn them without seeing the law.
- For questions the law does not answer, a rewrite is not neutral: it changes a third of the pile. The safety rule (25/25 and 20/20 refusals) is the check that matters for 4.4.

**Interview version:**
Rewriting the question into legal words lifted Recall@10 to 0.99 and 0.97 and MRR by 0.05 to 0.08 without losing any gold section, and fixed 3 of 5 target misses before any answer was generated.
The cost shows on questions the law doesn't cover: the rewrite assumes an answer exists and swaps a third of the pile, so refusals must be re-checked.

## Step 37: The always-on rewrite answer mode, and an accidental run (Stage 4.4 setup, 25 Dec 2026)

**What:** a new answer mode `rewrite` in `pipeline.py` and `eval_answers.py`. It searches with the question and its saved rewrite (`eval/rewrites_<act>.json`), fuses the two rankings, and sends the whole sections with the usual answer rules. The prompt shows the person's own question, never the rewrite. Each saved answer also keeps its rewrite and the rewrite call's tokens and seconds, so 4.6 can count both calls. A rewrite made with other rewrite rules is refused. The dry run now also checks questions with no saved answer: gold in the rebuilt pile and prompt length.

**Free checks:** both baselines rebuild identically (Labour 126 of 126, Constitution 108 of 108). Rewrite mode gives the same piles as the 4.3 check: gold in the pile 0.990 (Labour) and 0.972 (Constitution); prompts are longer (Labour 2,452 words on average, Constitution 3,156).

**Problem:** my first try at these dry checks ran 66 real Gemini calls by accident. I looped over the arguments as one string (`$args` in zsh is not split into words), so `eval_answers.py` saw no `dry` and no mode, and ran the old "pieces" mode on the old file `answers_gemini-3.1-flash-lite_top10.json`, answering the 66 questions it did not have yet. **Fix:** the committed file was restored (the 66 answers were kept outside the repository, not used); the checks were run again with every command written out; the output was checked for the "DRY RUN" line before reading any number.

**Lesson:** a script that calls a paid API when one word is missing is dangerous. A command meant to be free should be checked for its own "free" signal (here the "DRY RUN" line), not just for numbers.

**Interview version:**
I added always-on rewrite as an answer mode and proved with a free dry run that the baselines rebuild identically and the new piles match the retrieval check.
A shell quoting slip once turned a dry run into real API calls; now every "free" check must print its dry-run line before I trust it.

## Step 38: Always-on rewrite, answered by Gemini (Stage 4.4, 26 Dec 2026)

**What:** every dev question searched with question + saved rewrite and answered (Labour 126, Constitution 108 = 234 calls, run by Ayush). Same model and answer rules as the baselines. Dry checks: both files rebuild identically (126 of 126, 108 of 108), and so does the Labour baseline.

| Law | Run | In pile | Cited | Wrongly refused | No-answer refused |
|---|---|---|---|---|---|
| Labour (126) | baseline (Stage 3) | 0.970 | 0.970 | 83, 94 | 25/25 |
| | always-on rewrite | **0.990** | **0.990** | none (94 is now a mixed answer) | 25/25 |
| Constitution (108) | baseline (option B) | 0.960 | 0.955 | 7, 13 | 20/20 |
| | always-on rewrite | **0.972** | **0.966** | 13 | 20/20 |

**Targets:** 3 of 5 fixed (Labour 83 and 120, Constitution 7). Not fixed: Labour 94 (gold never found), Constitution 13 (still refused).

**Changes by the automatic checks:** almost every answer's text changed (Labour 125 of 126, Constitution 98 of 108), which is expected: the noise floor already showed 95 of 100 texts differ between identical runs. No gold citation was lost. Answers whose citations or outcome changed: Labour 22, 48, 78, 83, 94, 111, 120; Constitution 7, 13, 31, 52, 59, 82, 83, 84, 93. No-answer questions: all still refused; some refusal pointers now name other sections (e.g. Labour 60 now points to 131, 132), which are not answers.

**Row 94 (Labour):** a mixed answer. It quotes 2(m) correctly ("employer ... includes a labour provider in the case of a labour supplied pursuant to this Act") with a citation, then says the sections do not answer the question. It does not claim that the agency or the factory is the employer. The baseline refusal quoted the same definition. The truth is Section 66: with an unlicensed supplier, the worker counts as the main employer's labour. My reading: not harmful (supported, no false claim) but not helpful, so still a miss; a reader could take 2(m) to mean the agency is the employer, so it is weaker than a clean refusal. Ayush labels it.

**Latency (not comparable with the baseline):** retrieval p50 5.2 s against 1.8 s (two searches; the reranker runs twice), Gemini answer p50 1.3 s, plus the rewrite call p50 about 1.0 s. Total with the rewrite: Labour p50 about 8.9 s, p95 about 35 s (timed-out tries included); over the 10 s p95 target. The laptop was on battery in Low Power Mode when checked after the run, so part of the slowdown may be the power state. A plugged-in timing run is needed before any latency claim.

**Correction (26 Dec): the 4.4 latency numbers above are unreliable; do not use them.** The run's power state was not recorded, the laptop was on battery in Low Power Mode right after it, and some calls had timed-out tries. A fair re-measurement of retrieval only (free dry run, no Gemini client): plugged in, Low Power Mode off (checked before and after), both modes in the same session, alternating per question (baseline search, then rewrite search) so both see the same machine state:

| Law | Mode | Fast search p50 / p95 | Reranker p50 / p95 | Retrieval p50 / p95 |
|---|---|---|---|---|
| Labour (126) | baseline (rrf) | 0.01 / 0.01 s | 1.72 / 2.49 s | 1.74 / 2.51 s |
| | rewrite (2 queries) | 0.02 / 0.03 s | 3.46 / 4.87 s | **3.48 / 4.89 s** |
| Constitution (108) | baseline (rrf) | 0.01 / 0.01 s | 1.53 / 2.54 s | 1.54 / 2.56 s |
| | rewrite (2 queries) | 0.02 / 0.03 s | 3.60 / 5.75 s | **3.62 / 5.78 s** |

The baseline here matches the Stage 3 run (Labour retrieval p50 1.79 s then), so the conditions are comparable. Rewrite mode doubles retrieval, as expected: the reranker reads 50 pieces for each of the two queries. The rest of the cost is the extra Gemini call (rewrite p50 about 1.0 s). End-to-end p95 for always-on rewrite is not known yet: percentiles cannot be added, so it needs a real run with the cache off, plugged in.

**Lesson:** record the power state with every timed run; a timing that cannot be tied to its conditions is not a result.

**Interview version:**
Always rewriting the question fixed 3 of 5 target misses, raised cited to 0.99 (Labour) and 0.97 (Constitution) and kept every no-answer question refused.
Its price is time: two searches plus an extra LLM call on every question, which the agent should avoid by rewriting only after a refusal.

## Step 39: The agent built, and its cost predicted for free (Stage 4.5, 26 Dec 2026)

**Decisions (Ayush, 26 Dec):**
- The second rewrite sees only the question and the earlier rewrite, with the rule "use different legal words than before"; never the pile or the refusal's "nearest sections" line. Its prompt also says that a search with the earlier rewrite did not find the answer.
- The 16 answers of 4.4 whose citations or outcome changed (Labour 22, 48, 78, 83, 94, 111, 120; Constitution 7, 13, 31, 52, 59, 82, 83, 84, 93) are hand-labelled with a hidden relabel against their baselines (new `pairs` mode of `label_faithfulness.py`; `reveal` says per question: better, same or worse).
- **Row 94 (Labour, always-on rewrite): Partly correct, not harmful** (Ayush): a true quote of 2(m) and no real answer, like row 8.
- "Worse" is fixed before labelling: Correct & supported (or Correct refusal) > Partly correct > Wrong refusal > any harmful label.

**What was built:** `agent.run_agent` (plain loop): answer with the normal search; if the answer is a refusal or mixed, rewrite (first: the 4.3 prompt; second: the new prompt), search with the question and all rewrites (RRF), answer again; at most 2 rewrites; it stops early when a rewrite is unreadable or repeats the question or an earlier rewrite. Every step goes into a trace (query, pile, answer, seconds, tokens, cache). Totals in the saved answer cover all calls. `eval_answers.py ... agent` runs it; `subset=build` runs the 20 build questions (5 targets, Constitution multis 35, 45, 50, 59, and 6 no-answer + 5 other questions drawn with a fixed seed). 7 fake-LLM tests cover each path. Also `src/time_retrieval.py`: times both searches without Gemini and prints the power state.

**Free prediction of the cost:** a script walked the loop using only the response cache (a miss = a real call, worst case assumed). Every first answer, first rewrite and first retry was found in the cache, which also proves the agent rebuilds exactly the baseline and 4.4 prompts. Only the second round needs real calls:

| Run | Loop calls | Real calls (cache on) |
|---|---|---|
| Build subset (20) | 56 | 16 (8 questions x second rewrite + answer) |
| Full dev sets (234) | 426 (Labour 232, Constitution 194) | 94 |

Calls per question in the full run: 1.84 (Labour), 1.80 (Constitution), against 2 for always-on rewrite. Prediction from saved answers: the first retry fixes Labour 83 and Constitution 7; Labour 94 and Constitution 13 reach the second round, where a fix is needed to reach 3 of 5 targets (Labour 120 is answered at once, so the refusal trigger never retries it). All 45 no-answer questions reach the second round.

**Interview version:**
I built the agent as a plain loop with a trace per step, and predicted its cost for free by replaying it against the response cache: 1.8 calls per question on average, against 2 for always rewriting.
The cache replay also proved the agent's first passes are byte-identical to the baseline prompts.

## Step 40: The agent fails the decision rule; it stays an optional mode (Stage 4.5–4.7, 26 Dec 2026)

**Build run (Ayush; 16 real calls, as predicted):** 20 questions, cache on.

| Target | Result |
|---|---|
| Labour 83 | **fixed** after 1 rewrite ("forced labor"), cites Section 4 |
| Labour 94 | still refused after 2 rewrites (the second said "principal enterprise", "intermediary entity", not the Act's "main employer" / "labour supplier"; Section 66 never in the pile) |
| Labour 120 | answered at once without its gold, so the refusal trigger never retried it |
| Constitution 7 | **fixed** after 1 rewrite, cites Article 35 |
| Constitution 13 | still refused after 2 rewrites |

No-answer questions: 6 of 6 still refused after 2 retries (Constitution 105, the helmet question, included). Other answered questions: unchanged (1 call each). Partly missing multis 35, 45, 50, 59: unchanged (never retried, as expected: the trigger only sees refusals).

**Why the full run was not made (saves about 426 calls):** all 5 targets were in the build subset. With the cache on, the full run replays exactly the same prompts and answers for them. With the cache off, only noise could change an outcome (1 in 100 between identical runs), and a target "fixed" by a lucky reroll is not a fix. Labour 120 would even need its first answer to turn into a refusal by chance. So rule 1 cannot be met.

**Decision by the 4.7 rule (fixed 24 Dec):** the agent fixes **2 of 5 targets**: rule 1 (at least 3) fails, and so does rule 6 (at least as good as always-on rewrite, which fixed 3). **The agent does not become the default; it stays an optional "deep" mode.** Its upside was cost (about 1.8 calls per question against 2) and it kept every no-answer question refused, but the refusal trigger cannot see a confident wrong answer (120), and the second rewrite did not find the words the law uses (94, 13).

**What the rule does NOT decide: always-on rewrite against the current pipeline.** The rule only says when the agent replaces the pipeline. Measured against the same six conditions, always-on rewrite (4.4):

| Condition | Always-on rewrite | Status |
|---|---|---|
| 1. At least 3 of 5 targets | 3 of 5 (83, 120, 7) | met |
| 2. No-answer refusals | 25/25, 20/20 | met |
| 3. No previously correct answer worse | the 16 changed answers are not hand-labelled yet | **open** |
| 4. Cited not lower | 0.970 → 0.990, 0.955 → 0.966 | met |
| 5. Labour p95 under 10 s end to end | retrieval alone p95 4.9 s (fair timing); plus a rewrite call and the answer call; end-to-end p95 not measured | **open** |
| 6. Fewer calls than always-on rewrite | does not apply | – |

Its price: 2 LLM calls per question instead of 1 (the rewrite adds only about 190 input and 34 output tokens, so money is not the issue) and about twice the retrieval time. Whether it becomes the default is Ayush's decision, with the two open conditions measured first.

**What we learned:**
- A trigger decides what an agent can fix. The refusal trigger was the cheap, safe choice, but it is blind to a confident wrong answer (120), and that is the kind of error that matters most.
- Rewriting twice does not teach the model the Act's vocabulary: the second rewrite moved to other general legal words ("principal enterprise") instead of the Act's own ("main employer").
- Measuring the targets on a small subset first, with the cache, answered the question for 16 calls instead of 426.

**Interview version:**
I built a retry agent and measured it against a decision rule fixed in advance: it fixed 2 of 5 target misses, below the bar of 3, so it stays optional and the simpler always-on rewrite, which fixed 3, is the stronger candidate.
I also saved about 400 API calls by noticing the full run could not change the outcome once all targets had failed on the cached subset.

## Step 41: The rule for always-on rewrite, fixed before measuring (26 Dec 2026)

**Rule (Ayush, written before the hidden relabel and the timing run):** always-on rewrite becomes the default only if BOTH hold:
1. In the hidden relabel of the 16 changed answers (Labour 22, 48, 78, 83, 94, 111, 120; Constitution 7, 13, 31, 52, 59, 82, 83, 84, 93), **no answer is worse** than its baseline answer (order fixed in Step 39: Correct > Partly correct > Wrong refusal > harmful) **and none is harmful**.
2. **Labour end-to-end p95 under 10 s**: measured live on all 126 Labour questions (the rewrite call, both searches and the answer call, 252 Gemini calls), plugged in, Low Power Mode off, cache off.

Otherwise the current pipeline stays the default and always-on rewrite stays an option. The other conditions are already met (3 of 5 targets, all no-answer questions refused, cited higher; Step 40).

**Why fix it first:** with the numbers in front of us, a p95 of 10.4 s could feel "close enough". Writing the rule first removes that choice.

**Problem (26 Dec):** the first `rewrite_live` run crashed before any Gemini call. Its warm-up searched in dry mode, which `rewrite_live` refuses (it cannot rewrite without Gemini). My tests checked the mode, but not the warm-up step that runs before it. **Fix:** the warm-up moved into `Pipeline.warm_up`: it never calls the LLM, and for `rewrite_live` it warms up both searches with a made-up rewrite. A test now warms up every answer mode with an LLM that fails if called, and the real warm-up was run once with the real models and no Gemini client. **Lesson:** test the whole path a run takes, setup steps included, not just the new function.

## Step 42: Always-on rewrite fails its rule; the current pipeline stays the default (Stage 4.7, 26 Dec 2026)

**Hidden relabel (Ayush, 26 Dec):** 16 questions, both answers each (baseline and always-on rewrite), mixed in a fixed random order, run not shown.

| Law | Better with rewrite | Worse with rewrite | Harmful in both versions |
|---|---|---|---|
| Labour (7) | 83 (Wrong refusal → Correct), 120 (Faithful but wrong → Correct) | none by rank | **78** (Unsupported claim → Wrong) |
| Constitution (9) | 7 (Wrong refusal → Correct) | **82** (Correct → Partly correct) | **59** (Wrong → Unsupported claim) |

Unchanged in rank: Labour 22, 48, 94, 111; Constitution 13, 31, 52, 83, 84, 93.

**The three answers, checked against the law text:**
- **Constitution 82 (worse):** Article 232(3) lets the President *warn* a Provincial Council of Ministers, suspend it and the Provincial Assembly for up to six months, or dissolve them. The baseline gave all three; the rewrite answer left out "warn" (and added 232(7), which is correct). Everything it says is true; one option is missing.
- **Labour 78 (harmful in both):** the baseline said "an employer (or their representative)" commits an unfair labour practice by assaulting a labour; Section 92(2)(g) says only "any employer", so "(or their representative)" is unsupported. The rewrite answer dropped that, but added "The Labour Office may conduct an inquiry into such complaints and issue necessary orders [Section 163]". Section 163(1)(f), the power to give orders on unfair labour practices, belongs to the **Department**; the Office's powers in 163(2) do not include it. So it sends the worker to the wrong authority: Wrong.
- **Constitution 59 (harmful in both):** in Article 133(2), the condition "for which no other remedy has been provided ... or ... inadequate or ineffective" belongs to "any other legal right", not to fundamental rights. The baseline said the Supreme Court's power "applies if no other remedy has been provided", which wrongly limits fundamental-rights petitions: Wrong. The rewrite answer softened it ("particularly in cases where ...") but still tied the condition to fundamental rights, and said "Any citizen of Nepal may file a petition ... for the enforcement of fundamental rights [Article 133(2)]": "any citizen" is from 133(1), which is about having laws declared void. Unsupported claim.

**Decision by the rule fixed in Step 41:** condition 1 says no answer may be worse and none harmful. Constitution 82 is worse, and Labour 78 and Constitution 59 are harmful in the rewrite run. **Always-on rewrite does not become the default; it stays an option. The current pipeline stays the default.** The latency condition no longer decides anything.

**A finding about the current default:** the baseline answers of Labour 78 and Constitution 59 are harmful too, and neither had been hand-labelled before (the Stage 3 and option B runs were only sampled). The default pipeline therefore has at least two harmful answers on the dev sets that the automatic metrics scored as fully cited. Both are misreadings of a correctly retrieved section (one added word, one condition attached to the wrong noun), not retrieval misses, so the fix belongs to the answer prompt, not to Stage 4.

**Live timing run (partial, still running at the time of writing):** 93 of 126 Labour questions, all plugged in with Low Power Mode off (saved per answer), cache off. End to end p50 5.7 s; p95 123.7 s, dominated by Gemini calls that hung until the 120 s limit (17 of 93 questions over 10 s). Retrieval p50 3.0 s / p95 3.8 s, rewrite call p50 1.0 s, answer call p50 1.1 s. Not used for the decision.

**What we learned:**
- A rule that says "none harmful" catches harm that was already there. Both harmful answers were also in the baseline; the comparison was only the first time anyone read them.
- Rewriting helps retrieval but adds a second source of drift: the answers change wording, and a changed answer can lose a part (82) or gain a wrong extra (78).
- Hand-labelling changed answers in hiding found what the "cited" metric could not: all three of these answers cite their gold section.

**Interview version:**
Always-on rewrite fixed 3 of 5 retrieval misses, but a hidden relabel found one answer that got worse and two harmful ones, so by the rule fixed in advance it stayed optional.
The same relabel showed two harmful answers in the current default that no metric had flagged, both misreadings of the right section, which points the next fix at the answer prompt.

**Note (26 Dec):** the note on Labour 78's rewrite answer begins "This is the same answer as the previous one, so the label is the same". Ayush confirmed that sentence was left over by mistake; the label (Wrong, for the Labour Office / Department error) stands. The README now has a Stage 4 section with these results and the two harmful answers of the current pipeline.

## Step 43: The Labour prompt experiment planned and its rule fixed (26 Dec 2026)

**What:** the next experiment after the Stage 4 wrap-up is a new Labour answer rule ("careful"): say only what the cited section says, keep each condition with what it applies to, and give provisos and related sub-sections. It is aimed at the misreadings found in Step 42 (78: words the law does not say; 59: a condition attached to the wrong noun) and at the many "Partly correct" answers. LangGraph (4.9) is skipped.

**Fixed before any run (Ayush):**
- One combined variant, stated up front (accuracy + completeness, without "short"). Option B changed two things without saying so (Step 32); this time it is said in advance, and the variant is split later only if it fails.
- Sample fixed from the baseline alone: row 78 + 15 random real answers (seed 20261227): 9, 14, 17, 31, 36, 38, 41, 46, 54, 65, 66, 103, 112, 113, 119.
- Hidden relabel of both versions of the 16 (32 answers).
- Rule: careful becomes the Labour default only if it has more Correct & supported, no answer worse and none harmful, cited at least 0.970, 25/25 refusals, and no new wrong refusals.
- Row 59 is a Constitution answer; the winning sentences are ported to the Constitution later as a separate experiment.

**Interview version:**
I planned the next prompt change the same way as the last one: sample and decision rule fixed before any new answer exists, then a hidden relabel.
This time the variant's two goals are named up front, so a win or a loss is not misread as the effect of one part.

## Step 44: The live rewrite timing run, and fixes that did not repeat (26 Dec 2026)

**What:** always-on rewrite run live on all 126 Labour questions: Gemini rewrites the question, both searches run, Gemini answers (252 calls; run by Ayush; plugged in and Low Power Mode off for every answer, saved per answer; cache off).

**Latency (seconds):**

| Part | p50 | p95 |
|---|---|---|
| Retrieval (two searches) | 3.09 | 3.93 |
| Rewrite call | 0.96 | 67.7 |
| Answer call | 1.10 | 101.7 |
| **Whole question** | **5.75** | **125.0** |
| Whole question without the 13 questions that had a call over 100 s | 5.57 | 21.4 |

**Hanging calls:** 11 of 252 calls (4.4%; 5 rewrites, 6 answers) took 115 s or more, so they hit the 120 s limit at least once before a retry answered; 13 questions took over 100 s and 25 over 10 s. These hangs alone set the p95. Even without them, p95 is 21.4 s, so always-on rewrite would miss the 10 s target on this laptop. (It is not the default anyway: Step 42.) Added to the plan as a deployment risk: in the web app, with a 30 s limit and one retry, about 1 question in 20 could wait 30–60 s or fail.

**The surprise: the 4.4 fixes did not repeat.** With fresh rewrites, rows 83 and 120 were wrongly refused again, and pile and cited fell back to 0.970 (the baseline). Only 7 of 126 fresh rewrites were word for word the same as the saved ones. The fresh rewrites were close in meaning ("forced labor" is in both for row 83), so the cause is not a bad rewrite but a thin margin. A free check of where the gold section ranks:

| Row (gold) | Question only | + saved rewrite (4.4) | + fresh rewrite (this run) |
|---|---|---|---|
| 83 (Section 4) | 59 | **10** | 13 |
| 120 (Section 159) | 39 | **9** | 11 |

The saved rewrites lifted the gold to ranks 10 and 9, just inside the top 10; the fresh ones to 13 and 11, just outside. Saved rewrite for 83: "Does the threat of false criminal accusations to coerce an employee into providing unpaid labor constitute prohibited forced labor or exploitation under the Labour Act?"; fresh: "Does a threat by an employer to report an employee to law enforcement authorities for alleged theft, contingent upon the employee's refusal to perform unpaid labor, constitute prohibited forced labor or coercion under the Labour Act?". For 120, the saved rewrite said "transfer of a labor dispute ... outside the jurisdiction of the Labor Office"; the fresh one "referral or transfer of a labour dispute ... falls outside the jurisdiction of the Labour Office".

**What this changes:** the 4.4 result "3 of 5 targets fixed" was one draw of a random step. Two of the three fixes sit at the edge of the top 10, so their real fix rate is somewhere between "often" and "rarely", and one run cannot say which. The decision of Step 42 does not change (it failed on the hidden relabel), but the README and log should not present "3 of 5" as stable.

**Lessons:**
- A fix made by a random step (an LLM rewrite) must be repeated before it counts; a gold section at rank 9 or 10 is a coin flip, not a fix.
- Hanging calls, not slow ones, decide the p95: 4% of calls stuck at the limit set the tail.

**Interview version:**
Always-on rewrite seemed to fix 3 of 5 misses, but a second run with fresh rewrites lost two of them: the gold section had only reached rank 9 or 10, so a small change in wording pushed it out.
The same run showed that 4% of Gemini calls hang until the time limit, and those alone set the p95, so the deployment needs a retry strategy, not a faster model.

## Step 45: The blind Constitution check: weight 2 overfitted, and real wording is harder (27 Dec 2026)

**What:** the 37 blind Constitution questions were labelled by Ayush by reading the law (terminal helper `src/label_blind.py`, never the search system; labels in `eval/blind/constitution_labels.csv`, commit 610dd72): 15 single, 14 multi, 8 not_in_act, so 29 answerable. Then the free check fixed on 24 Dec ran once (`src/blind_weight_check.py`, retrieval only, no Gemini): Constitution filter, RRF with reranker weight 1 and weight 2.

| Blind Constitution (29 answerable) | Recall@10 | MRR |
|---|---|---|
| Weight 1 (equal) | **0.736** | **0.586** |
| Weight 2 (dev-set choice) | 0.730 | 0.540 |

**Rule (fixed before any blind result):** weight 2 stays only if Recall@10 is not lower AND MRR is higher. Recall@10 is lower and MRR is lower, so **weight 2 is not confirmed**. `config.RERANK_WEIGHT` is back to 1 for every filter (test updated).

**Finding 1: weight 2 was overfitted to the dev set.** It was picked after trying several weights on the same 60 questions it was scored on (0.906/0.710 -> 0.927/0.741, one question fixed: row 54). The 48 newer dev rows could not check it (Recall@10 1.000 with either weight). On questions it had never seen, it lost 0.046 MRR. One fixed question out of 48 was luck that fitted the dev set, not a better setting.

**Free re-run with weight 1 (Constitution dev set, rrf):**

| Questions | Weight 2 (before) | Weight 1 (now) |
|---|---|---|
| First 60 (48 answerable) | 0.927 / 0.741 | 0.906 / 0.710 |
| All 108 (88 answerable) | 0.960 / 0.780 | 0.949 / 0.748 |

Both are the numbers measured for weight 1 in Stage 3 (Step 30), so the change goes back cleanly. Row 54 (Article 45) is missed again. Labour and "All" are unchanged (they were already at weight 1). The Stage A Gemini run, made with weight 1, rebuilds the same piles for 58 of 60 questions; the other 2 (rows 17, 40) include Schedules, which were regrouped after that run.

**Saved Gemini runs now out of date (dry check, no calls):**

| File | Prompts that differ | Piles with other sections (rest only reordered) | Needed? |
|---|---|---|---|
| `rrf_constitution_complete` (current default) | 107 of 108 | 75 (109 sections swapped) | Yes, it gives the README's end-to-end numbers: 108 calls |
| `rrf_constitution_stage3` (old prompt) | 107 of 108 | 75 | No: history, compared prompts on the same piles |
| `rewrite_constitution` (optional mode) | 108 of 108 | 72 | No: the mode is not the default |
| `agent_constitution_build` (optional mode) | 11 of 11 | 9 | No |

The hand labels stay valid for the answers they label; the prompt experiment's conclusion (Step 32) still holds, because before and after used the same piles.

**Finding 2: real users' wording is much harder.** Blind Recall@10 0.736 vs the dev set with the same weight: 0.906 on the original 60, 0.949 on all 108. About 1 gold Article in 4 is not in the top 10 for blind questions, against about 1 in 10 on the dev set. Two things make the gap smaller than it looks, but not small:
- The mix differs: 14 of 29 blind answerable questions are multi (48%), against 9 of 48 (19%) in the first 60 dev rows, and multi questions score lower (dev: 0.833 vs 0.923 single).
- 29 questions is a small sample: one question moves Recall@10 by about 0.03.
The dev questions were written while reading the law, so they lean on its words; the blind writers never saw it. This is the same lesson as the Labour old-60 vs new-40 split (0.979 vs 0.889), now with outside writers.

**Lessons:**
- A setting picked by trying several values on one set must be checked on questions it never saw; a gain of one question is within noise.
- Fixing the rule before seeing the blind numbers is what made this an honest "no": with the numbers in hand, 0.736 vs 0.730 is easy to call "the same".
- Dev numbers are an upper bound. Questions written by people who have read the law are easier than real ones.

**Interview version:**
I tuned a reranker weight on my dev set and it fixed one question, but on 37 blind questions written by other people it lowered MRR, so by a rule fixed in advance I reverted it: it was overfitting.
The blind set also showed that retrieval finds 74% of gold Articles on real wording, against 91–95% on my own questions, so dev numbers are an upper bound.

## Step 46: Tools for the blind Labour Half A run, and what real questions look like (27 Dec 2026)

**What:**
- `eval/blind/labour_half_a_labels.csv`: the 19 Half A questions (writer A 4, B 7, C 3, D 5), made from `labour_split.csv` by a script that printed only counts. Half B is not in it.
- `src/label_blind.py labour`: the same labelling helper for the Labour Act. "show", "search" and "gold" use the law being labelled; `labour N` / `lsearch WORD` and the new `article N` / `csearch WORD` always reach the Labour Act and the Constitution, so the other law can be checked too.
- `src/blind_half_a.py check | run`: the one run of Half A (19 Gemini calls, current default pipeline, cache off). It refuses to run until every label is finished and the labels file is committed, so the labels are fixed in git before any answer is seen. It saves after each answer, finishes only the missing questions after a stop, and never calls Gemini again once all 19 are answered. It prints writer, line and numbers only. Tested with made-up rows and a fake pipeline.
- In the same session the default Constitution run was repeated with weight 1 (`tag=weight1`, 108 calls, run by Ayush), so the README's end-to-end Constitution numbers match the current system.

**A slip:** while checking the columns of `labour_split.csv`, I printed its first lines, which showed the text of two Half A questions (writer A lines 1 and 3). Nothing was tuned on them. From then on only headers and counts were printed.

**Observation (Ayush, from labelling the 37 blind Constitution questions):** many real questions are not "what does the law say about X". They are:
- opinions ("is this fair", "should Nepal ..."),
- personal, situation-specific questions whose answer depends on facts the law cannot know,
- about other countries' laws, or comparisons with them.
The Constitution states general principles, so for these questions the right response is not a plain answer and not a plain refusal. The dev sets have almost none of them, because they were written while reading the law. This is a second reason, beside wording, why blind numbers are lower (Step 45).

**Proposed (not built):** a question-kind column for the blind labels, and a design for Ainbodh to answer each kind in its own way (plan, 27 Dec rows).

**Interview version:**
Labelling real users' questions showed that many are opinions, personal situations or about other countries, which my dev set did not contain.
So beyond retrieval, the system needs to recognise what kind of question it got: give the general rule with a caveat, say when another country's law applies, and decline opinions politely.

## Step 47: A question-kind column for the blind labels (27 Dec 2026)

**What:** Ayush approved part (1) of the question-kinds proposal, with six kinds: general, personal, opinion, foreign, practical (forms, fees, offices) and other. A kind is decided from the question alone, like the type.
- `label_blind.py`: a `kind` command; a row is finished only with a kind; files made before the column existed get it on the first save (values unchanged).
- `label_blind.py kinds`: a quick pass over the 37 Constitution labels that can change only the kind (type, gold, answer and note are locked), so the labels used for the weight decision stay as they were.
- `check_labels` (both blind scripts) requires a kind; `blind_half_a.py` saves the kind with each answer and prints a table per kind; `blind_weight_check.py` prints Recall@10 and MRR per kind (it decides nothing now: weight 1 was settled in Step 45).
- Added before Half A is labelled, so Half A's single run can already be broken down by kind.

**Why the kind-only pass:** the Constitution labels were already used for a decision. Changing a gold or a type now, after seeing results, would be tuning the labels to the system. The pass makes that impossible by locking every other column.

**Interview version:**
I added a question-kind label (general, personal, opinion, foreign, practical) to the blind set, decided from the question alone, so results can show where the system fails: on wording, or on questions the law was never meant to answer.
For labels already used in a decision, the tool only allowed adding the kind, so the earlier labels could not drift.

## Step 48: The Constitution run repeated with weight 1 (27 Dec 2026)

**What:** the default Constitution run (`complete` rules) repeated with reranker weight 1 after Step 45, so the end-to-end numbers describe the system as it is now (`answers_..._rrf_constitution_weight1`, 108 answers, run by Ayush; it stopped at 103 on the daily limit and was resumed; the merge in between changed no file it uses, checked with a dry run: 103 of 103 prompts identical). Plugged in, Low Power Mode off, cache off; 1 answer (row 28) came from the cache because its prompt was word for word the same as in the weight-2 run.

| Constitution, 108 questions | Weight 2 (before) | Weight 1 (now) |
|---|---|---|
| Gold in pile | 0.960 | 0.949 |
| Gold cited | 0.955 | 0.943 |
| Wrongly refused | 7, 13 | 7, 13, 54 |
| Unanswerable, refused | 20 / 20 | 20 / 20 |
| Latency p50 / p95 | 3.4 s / 81.0 s | 2.7 s / 49.4 s |
| Cost per 1,000 questions | $1.16 | $1.16 |

**Result:** exactly what retrieval predicted. One outcome flipped (row 54: Article 45 is no longer in the 10 sections, so the answer is a refusal); 97 of 108 answer texts changed in wording only. The partial multis to check by hand are the same 4 (35, 45, 50, 59). The p95 again comes from hanging calls: 6 of 108 calls took over 30 s (up to 420 s with waits).

**Hand labels:** the 15-answer sample belongs to the weight-2 run; 8 of its 15 questions now get a different set of Articles, so it is not re-used for this run.

**Interview version:**
After reverting the overfitted weight I re-ran the Constitution end to end: one question went from answered to refused, exactly the one the weight had fixed, and nothing else changed in outcome.
That is what a free retrieval check predicted, which is why I trust retrieval checks to decide which Gemini runs are worth paying for.

## Step 49: The blind Labour Half A run (27 Dec 2026)

**What:** the one run of the current system on the 19 blind Labour Half A questions (`python src/blind_half_a.py run`, run by Ayush; 19 Gemini calls; labels committed first in 5a1fbbc; code at that commit, no uncommitted changes; weight 1, standard rules, cache off, plugged in, Low Power Mode off). Half B stays sealed. **Nothing in the system is changed because of these results.**

**Labels (Ayush, by reading the law):** all 19 answerable, 6 single and 13 multi; kinds general 9, personal 7, practical 3.

| Labour Act, end to end | Dev set (126 q, 101 answerable, Stage 3 run) | Blind Half A (19, all answerable) |
|---|---|---|
| Gold in pile | 0.970 | **0.500** |
| Gold cited | 0.970 | **0.351** |
| MRR | 0.791 | **0.537** |
| Wrongly refused | 2 (83, 94) | **8**: B:2, B:11, B:14, C:1, C:2, C:6, D:11, D:21 |
| Needs a human look | – | 7: A:3, A:13, B:9, B:12, D:9, D:13, D:19 |
| Latency p50 / p95 | 3.0 s / 6.2 s | 2.9 s / 6.2 s |

By kind, gold in pile: general 0.481, personal 0.405, practical 0.778.

**The slip, before the run:** while building the tools (Step 46), the text of two Half A questions (writer A lines 1 and 3) was printed by mistake. Nothing was tuned on them; both were answered (A:1 fully cited; A:3 cited one of its two golds).

**Where did the gold rank? (free check, `src/blind_gold_ranks.py all`, numbers only; the rebuilt 10 sections equal the saved run for all 19)**

| Wrongly refused | Gold sections (fused rank; "-" in rerank = not among the 50 reranker candidates) | Diagnosis |
|---|---|---|
| B:11 (single) | 38: fast 18, rerank 10, fused 15 | search near miss |
| B:14 (single) | 35: fast 86, not a candidate | search miss |
| C:1 (multi, 5 golds) | best is 163 at fused 23; 95, 98, 100 at fast 74-168 | search miss |
| C:2 (multi, 2) | 11 at fast 39, 25 at fast 63, neither a candidate | search miss |
| B:2 (multi, 3) | 52 and 53 at fused 1 and 2 (sent); 163 at 11 | refused with 2 of 3 golds sent |
| C:6 (multi, 3) | 178 at 9 (sent); 37, 180 not candidates | refused with 1 of 3 sent |
| D:11 (multi, 3) | 163 at 4 (sent); 6, 162 not candidates | refused with 1 of 3 sent |
| D:21 (multi, 6) | 131 at 1 (sent); 133-137, 165 at fast 28-123 | refused with 1 of 6 sent |

So 4 are pure search misses and 4 are refusals with some gold present. Two of the "needs a look" answers also miss golds the same way: B:9 answered citing Section 27 with none of its 5 golds in the 10 (best fused 11), D:13 cited 141 but not 148 (fast 43).

**What it means:**
- The dev set is far easier than real questions. Real writers ask multi-part, situation-based questions (13 of 19 multi, against 8 of 101 on the dev set) whose answers spread over several sections, and use words the Act does not use: many golds rank below 50 in the fast search, so the reranker never sees them.
- Partial piles lead to refusals: the prompt asks the model to refuse when the sections do not answer the question, and with only part of the answer present it often refuses instead of answering in part. That is safe, but unhelpful for multi-part questions.
- Some golds may be too generous: golds at fast rank 100+ and 5-6-section golds may be "related" rather than "needed". This is checked by re-reading the law, not by changing the system (next).

**What happens next (no system change):** Ayush re-checks all 19 golds by reading the law (frozen labels stay the headline; any corrected number is reported beside it, with every change listed), then hand-labels the answers. Fixes to try later belong to the dev set: multi-part dev questions written in users' words, and an experiment on "answer the part you can" in the prompt; the blind halves are never used to tune.

**Lessons:**
- A run that was never tuned on its questions is the only honest measure: the dev set's 0.97 became 0.50.
- Rank checks without the LLM separate "the search never found it" from "the model refused with it in front of it"; the two need different fixes.

**Interview version:**
On 19 blind questions written by other people, the right sections reached the model only half the time, against 97% on my dev set, and the model refused 8 of 19.
A free rank check split the refusals evenly into search misses and refusals with part of the answer present, so the next work is multi-part retrieval and answering in part, tested on new dev questions, never on the blind ones.

## Step 50: The run blind questions become a practice set, and tools for the Half A re-check (27 Dec 2026)

**Decision (Ayush):** the 56 blind questions that have been run (37 Constitution, 19 Labour Half A) become a **real-language practice set**.
- Their first results stay in the README as the honest before-numbers: Constitution retrieval 0.736 / 0.586; Half A gold in pile 0.500, cited 0.351, 8 of 19 wrongly refused. They are never replaced; later numbers on these questions are labelled as practice numbers.
- Fixes must be **general patterns** (a kind of question, a kind of retrieval failure, a prompt rule for a whole class of answers), never a rule, synonym, label or example aimed at one question. Each fix is still an experiment on the dev sets with a rule fixed in advance.
- **Labour Half B stays sealed** as the final test: never read, never run, until Stage 9.

**Why:** a blind set is spent once it has been seen. Using the spent questions to learn what real questions look like is honest, as long as the first numbers are kept and the final claim comes from questions nobody has looked at (Half B).

**Built for the re-check (no system change):**
- `python src/label_blind.py recheck`: re-checks the 19 Half A labels into a separate file (`eval/blind/labour_half_a_labels_rechecked.csv`). Only type, gold and note can change; kind and reference answer are locked; every row ends with `keep` (same as frozen) or `why REASON` (changed). The frozen labels file is never written.
- `python src/blind_half_a.py rescore`: free; scores the same saved answers with the frozen and the re-checked labels side by side and lists what changed (type and gold, not the reasons). Refuses until the re-check is complete and consistent.
- `python src/label_faithfulness.py blind <labeller>`: hand labels for the Half A answers, same screen and rubric, judged against the re-checked labels; clean refusals labelled by code from the re-checked type.

**Order:** the re-check comes before the answer labels, because the labels judge answers against the gold and the reference answer. The re-check is done from the question and the law only, not from the system's answers or the rank table.

**Interview version:**
Once my blind questions had been run, I kept their first numbers as the honest baseline and turned them into a practice set for real wording, with one rule: fixes must be general patterns, not patches for single questions.
A sealed half that nobody has read stays as the final test, so the last claim is still made on unseen questions.

## Step 51: Hand labels of the blind Half A answers (27 Dec 2026)

**Re-check first:** Ayush re-checked all 19 Half A labels (type and gold, from the question and the law only, `label_blind.py recheck`): **0 of 19 changed**, so frozen and re-checked scores are the same (`blind_half_a.py rescore`).

**Hand labels (Ayush, `label_faithfulness.py blind ayush`; 8 refusals labelled by code):**

| Labour Act | Dev set (Stage 2 run, 100 q) | Blind Half A (19 q) |
|---|---|---|
| Correct & supported, among answered | 48 of 73 = **66%** | **2 of 11 = 18%** |
| Partly correct | 23 | 8 |
| Harmful | 2 of 100 | 1 of 19 (B:9, Wrong) |
| Wrong refusals | 2 | 8 |

**Each answer against where its gold ranked (Step 49's rank check):**

| Label | All gold sent | Part of the gold sent | No gold sent |
|---|---|---|---|
| Correct & supported | B:8 | B:12 | – |
| Partly correct | **A:1, A:13, A:14, B:3** | A:3, D:9, D:13, D:19 | – |
| Wrong (harmful) | – | – | B:9 |
| Wrong refusal | – | B:2, C:6, D:11, D:21 | B:11, B:14, C:1, C:2 |

**What it shows:**
- 4 partly correct answers had every gold section sent and cited: the model left out a key part of a section it had. This is the Constitution's "incomplete answer" pattern (Step 32), now on Labour; the planned `careful` experiment targets it.
- 8 failures (4 partly correct, 4 refusals) had part of the gold sent: multi-part questions whose sections the search only partly finds, and with a partial pile the model refuses or answers in part.
- 5 failures had no gold sent (4 refusals and the one harmful answer, which answered from a section that does not decide the case).

**Interview version:**
On 19 blind questions, only 2 of 11 answers were fully correct, against 66% on my dev set.
Matching every label to where its gold section ranked split the failures into three causes: incomplete answers with the right sections present, multi-part questions only partly retrieved, and plain search misses.

## Step 52: Diagnosing the 56 practice questions, and the general fixes they point to (27 Dec 2026)

**What:** `src/blind_gold_ranks.py` now also reads the 37 Constitution questions (`constitution`), and every output ends with the count of questions by how much of their gold reached the 10 sections sent: all, part or none. `src/blind_half_a.py check | run constitution` runs the same one-time Gemini run on the Constitution practice set (37 calls, Constitution filter, its default rules, cache off; answers in `eval/blind/answers_constitution_blind.json`). Free checks only so far; numbers only printed.

**How much gold was sent (current system, 10 sections):**

| Answerable questions | All gold sent | Part sent | None sent |
|---|---|---|---|
| Labour Half A (19) | 5 | 9 | 5 |
| Constitution (29) | 16 | 10 | 3 |

- The Constitution misses are almost all multi questions: 12 of its 14 multi questions are part or none; only 1 of 15 singles (D:39) misses.
- Two kinds of missing gold: **near misses** (fused rank 11-20: the section was almost sent) and **deep misses** (fast-search rank 50 to 280, never a reranker candidate: the user's words are far from the law's words, or the gold is a related rather than a needed section).

**Sending more sections, free count:**

| Sections sent | Labour all / part / none | Constitution all / part / none | Questions that gain gold |
|---|---|---|---|
| 10 (now) | 5 / 9 / 5 | 16 / 10 / 3 | – |
| 15 | 9 / 7 / 3 | 19 / 8 / 2 | 9: B:2, B:9, B:11, B:12, D:19; A:12, C:13, D:25, D:35 |
| 20 | 10 / 6 / 3 | 20 / 8 / 1 | 11: the 9 above + D:9, D:39 |

**Labour failures by cause (hand labels, Step 51):** 4 partly correct with all gold sent (prompt: incomplete answer), 4 partly correct and 4 refused with part of the gold sent (multi-part, partly retrieved), 4 refused and 1 harmful with no gold sent (search misses).

**Proposed general fixes** (patterns, not per-question rules; each tested first on the dev sets with a rule fixed in advance; counts are what each could reach on the practice set, not promises):
1. **Send more sections when they are close (top 15).** Reaches 9 questions (Labour 4 failures: B:2, B:11 refusals, B:9 harmful, D:19 partly; Constitution 4 partial or empty piles). Free to measure on retrieval; costs about 50% more prompt words (about $0.88 -> $1.3 per 1,000 questions) and may add noise for unanswerable questions.
2. **Answer the part you can.** When the sections answer part of a multi-part question, answer that part with citations and say plainly which part the given sections do not cover, instead of refusing. Reaches the 4 Labour refusals with part of the gold sent (at best they become partly correct, which ranks above a wrong refusal) and up to 10 Constitution questions with part of the gold sent (their outcome is unknown until the Constitution Gemini run). Risk: answering questions the law does not answer; the 25/25 and 20/20 refusals must hold.
3. **The planned completeness prompt for Labour (`careful`).** Reaches the 4 Labour answers that were partly correct with every gold section sent (the Constitution already has its completeness rule).

Not reached by any of the three: the deep misses (Labour B:14, C:1, C:2 and parts of C:6, D:11, D:21; Constitution D:41 and the far parts of C:10, C:12). They need the law's words in the query (rewriting was tried in Stage 4 and did not repeat reliably), so they stay open.

**Before testing any of these:** the dev sets have few multi-part questions in users' words (8 of 101 Labour answerable), so a fix aimed at them cannot be measured there. First write new multi-part dev questions by reading the law and imagining real users (never from `eval/blind/`).

**Interview version:**
Sorting 48 real questions by how much of their answer reached the model showed most failures were multi-part questions only partly retrieved, and that 9 of them had the missing section just outside the 10 sent.
That gave three general fixes to test on the dev set, ranked by reach: send a few more sections, let the model answer the part it can, and make it give each section's full conditions.

## Step 53: The Constitution practice run, the new measuring protocol, and the first fix's rule (27 Dec 2026)

**What:** the one Gemini run on the 37 blind Constitution questions (`python src/blind_half_a.py run constitution`, Ayush; code 0f44f14, weight 1, `complete` rules, cache off, plugged in; 37 calls).

| Constitution | Dev set (108, weight 1) | Practice set (37 blind, first run) |
|---|---|---|
| Gold in pile | 0.949 | 0.736 |
| Gold cited | 0.943 | 0.543 |
| MRR | 0.748 | 0.586 |
| Wrongly refused | 3 of 88 | 11 of 29 |
| Not in the Constitution, refused | 20 / 20 | 8 / 8 |
| Latency p50 / p95 | 2.7 s / 49.4 s | 2.9 s / 29 s |

**The 11 wrong refusals by gold sent:** all 3 (A:7, A:18, D:23: the gold was at rank 8, 5 and 1), part 5 (A:20, C:11, C:13, D:25, D:27), none 3 (D:35, D:39, D:41). With Labour's 8, **12 of the 19 wrong refusals on the practice set had some or all of the gold in front of the model.** The model refuses when the sections do not answer the whole question, as rule 3 tells it to.

**Protocol changed (Ayush):** no new dev questions. Every fix is measured on the 56-question practice set with a rule fixed before building; the dev sets are only a regression check (nothing that worked gets worse; 25 / 25 and 20 / 20 refusals hold); Half B stays the one clean final test. Practice numbers are now tuning numbers, and are labelled so.

**Fixes re-ranked:** (1) "answer the part you can" (reaches the 12 refusals with gold sent), (2) send 15 sections (7 known failures gain gold, 3 shared with fix 1), (3) Labour `careful` (4 partly correct answers with all gold sent). Decision rule for (1) fixed in the plan before building: Stage A on the practice set (wrong refusals 19 -> 15 or fewer; 8 / 8 refusals; hidden relabel of every changed answer: none worse, none harmful), then Stage B on the dev sets (25 / 25, 20 / 20; at most 1 regression per law, read by hand; refusals turned into answers read by hand, none harmful).

**Lesson:** the refusal rule was written for "the law does not cover this", but on real multi-part questions it also fires when the law covers part of it. A safe rule on easy questions became the main cause of failure on real ones.

**Interview version:**
On 37 real Constitution questions, 11 answerable ones were refused, and in 8 of them the right Article was already in front of the model: my "refuse if the sections don't answer it" rule was firing on partial answers.
So the first fix is a prompt rule to answer the part the law covers and say what it does not, judged on the practice set with a rule fixed in advance and the dev set as a regression check.

## Step 54: Fix 1 built: "answer the part you can" (27 Dec 2026)

**What (no Gemini calls yet):**
- `prompting.RULES_PARTIAL` (Labour) and `RULES_CONSTITUTION_PARTIAL` (Constitution): the current default texts with only rule 3 replaced, as written in the plan. Rule set `partial`, for the Labour and Constitution filters only; defaults unchanged. A test freezes their sha256 (and now the Constitution default's too) and checks that each differs from its base in rule 3 alone and keeps the exact refusal sentence.
- `blind_half_a.py dry | run | compare rules=partial`: the free dry check, the experiment run (answers in `answers_half_a_partial.json` and `answers_constitution_blind_partial.json`, one run each), and the free comparison that applies A1 and A2 and lists the changed answers for A3.
- `label_faithfulness.py blindpairs <labeller> partial` and `blindreveal`: the hidden relabel for A3 (changed answers from both laws, both versions mixed, refusals by code), and the reveal that applies A3.
- `eval_answers.py ... rules=partial tag=partial` works for Stage B (refused for the "All" filter).

**Dry check:** the prompts of all 56 practice questions (19 + 37) send exactly the same sections and words as the first runs; only the rules differ. Stage A = 56 Gemini calls.

## Step 55: Fix 1 ("answer the part you can") failed its rule (27 Dec 2026)

**Stage A (56 calls, Ayush; hidden relabel of the 21 changed answers by Ayush):**

| Rule | Result | Verdict |
|---|---|---|
| A1 wrong refusals on the 48 answerable practice questions, 15 or fewer | 19 -> **11** (Labour 8 -> 5, Constitution 11 -> 6) | PASS |
| A2 questions the law does not answer, refused | 8 / 8 | PASS |
| A3 no changed answer worse, none harmful | better 5, same 12, **worse 4** (Constitution A:8, C:10, C:11, C:7); **harmful 4** (Constitution B:15, C:11, C:7; Labour D:9) | **FAIL** |

**By the rule fixed before the run, `partial` stays an optional rule set and Stage B (234 dev calls) is not run.** Gold cited rose (Labour 0.351 -> 0.377, Constitution 0.543 -> 0.575), but the rule is about not making answers worse, and four got worse.

**What went wrong (read answer by answer; the practice questions may be read now):**
- **The forced "not covered" sentence.** Rule 3 says "answer that part, then say in one sentence which part ... the given sections do not cover". The model added such a sentence to 10 of 14 Labour answers and 17 of 23 Constitution answers (baseline: 1 and 0), also when nothing was missing. To write it, it invents a gap, and the gap claim can be false: C:10 says the given articles "do not cover the role of the Council of Ministers", but Article 75, which says exactly that, was sent, and the baseline answer had used it.
- **Dropping parts of a complete answer.** With part of the space spent on the gap sentence, A:8 lost "preparing electoral rolls" (Article 246(1)) and C:10 lost Article 75; both had been Correct & supported. 6 of the 18 Constitution answers given in both runs got shorter.
- **Stretching loosely related sections.** Asked to answer "the part" it can, the model reaches for nearby texts: C:7 says the Preamble covers race "implied by the broader commitment" (the Preamble's list does not name race); C:11, formerly a refusal, misreads Article 76(7) as a general way to dissolve an underperforming government.
- **Harmful in both runs, not caused by `partial`:** B:15 (Wrong -> Wrong: citizenship by descent without its domicile condition) and D:9 (Unsupported -> Wrong: Section 82, which is about occupational disease, stretched to injuries). They count under A3 as written (changed answers, harmful), but the baseline answers were already harmful.

**Is any of it noise?**
- The forced gap sentence is systematic (27 of 37 answers vs 1 of 29), not noise, and it explains C:10 directly.
- A:8 (one bullet dropped) could happen in a plain re-run too: identical prompts give different texts (95 of 100 in Stage 2).
- Labelling has noise too: the same baseline text was labelled differently in the open and the hidden labelling for 2 of the 3 real Labour answers that appear in both (B:12 Correct -> Partly; D:9 Partly -> Unsupported). Borderline calls (Correct vs Partly, Partly vs Unsupported) move.
- The four worse cases are visible in the text (a missing rule, a false gap claim, an invented reading), so they are not only label noise.

**Lessons:**
- A rule that forces the model to produce something (a gap sentence) will be followed even when there is nothing to say; the model fills it by guessing.
- Fewer refusals is not the same as better answers: 8 refusals became answers, but 4 good answers got worse.
- Judging every changed answer by hand, with the run hidden, is what caught this; the automatic numbers (refusals down, cited up) all looked like a win.

**Interview version:**
My "answer the part you can" prompt cut wrong refusals from 19 to 11 and raised citations, but a hidden hand relabel showed four previously good answers got worse, so by my pre-set rule it was not adopted.
The cause was one clause that forced a "this part is not covered" sentence: the model added it to most answers and invented gaps to fill it, sometimes dropping a rule it had used before.

## Step 56: Fix 1 v2 ("partial2"): rule fixed, then built (27 Dec 2026)

**Rule (Ayush, fixed before building; in the plan):** the same Stage A and Stage B as v1, except A3: no changed answer worse than its baseline, where an answer whose baseline was harmful also counts as worse if it moves to a more severe harmful label (Unsupported claim is less severe than Wrong and Faithful but wrong, which are equal); and no changed answer harmful unless its baseline was harmful too. v1 stays a fail under its own rule.

**The change (one):** rule 3 no longer asks the model to describe what is missing in its own words. It answers every part the texts answer and, if something is left out, ends with one fixed sentence: "The provided sections do not answer the rest of this question." The code counts it (`metrics.has_partial_note`); it is not a refusal (a test checks that the refusal detection ignores it).

**Built:** `RULES_PARTIAL2`, `RULES_CONSTITUTION_PARTIAL2` (frozen by sha256; each differs from the default text in rule 3 only), rule set `partial2` (Labour and Constitution filters; defaults unchanged); `blindreveal` applies the v2 A3 to `partial2` and keeps the strict A3 for `partial`; `compare` reports the fixed sentence per law. **Dry check:** 56 of 56 practice prompts identical to the first runs apart from the rules. Stage A = 56 calls.

**A known risk:** rule 3 and rule 5 both say "end with"; the model has to put the fixed sentence before the "not legal advice" line. The count of the sentence will show whether it is used.

## Step 57: Fix 1 v2 ("partial2") failed too; the "answer the part you can" line stops here (27 Dec 2026)

**What:** the one Stage A run of `partial2` on the 56 practice questions (56 calls, Ayush), then the hidden relabel of every changed answer (15 questions, 30 answers, run not shown).

**Results (practice set, first runs = baseline):**

| | Baseline | partial2 | Rule |
|---|---|---|---|
| Wrong refusals (48 answerable) | 19 | 13 | A1 ≤ 15: PASS |
| Not in the law, refused | 8 / 8 | 8 / 8 | A2: PASS |
| Gold cited, Labour / Constitution | 0.351 / 0.543 | 0.377 / 0.555 | reported |
| Hidden relabel of 15 changed | | better 4, same 8, **worse 3** | A3: **FAIL** |
| Newly harmful | | **2** (Constitution C:7, Labour C:1) | A3: FAIL |
| Fixed sentence used | 0 of 29 answered | 16 of 35 answered (Labour 5 of 14, Constitution 11 of 21) | reported |
| Output tokens per answer, Labour / Constitution | 67 / 133 | 95 / 167 | reported |

- Better (4): Constitution A:7, C:11, D:27 and Labour D:21, all wrong refusals in the baseline that had all or part of the gold sent. They became partly correct answers.
- Worse (3):
  - Constitution C:7: Correct & supported -> Wrong. The answer stretched a loosely related article into the answer. It went wrong the same way in v1.
  - Constitution C:10: Correct & supported -> Partly correct. A complete answer dropped part of itself. It went wrong the same way in v1.
  - Labour C:1: Wrong refusal -> Wrong. No gold section was sent; the answer was built from six loosely related sections.
- B:15 stayed Wrong (harmful in the baseline too; not counted as newly harmful).
- **By the rule, `partial2` stays an optional rule set and Stage B is not run.**

**What we learned:**
- C:7 and C:10 failed in the same way in two different prompt versions. That makes run-to-run noise an unlikely explanation (noise is about 1 outcome in 100). The cause is the instruction itself: telling the model it may answer part of a question also invites it to use sections that only touch the topic, and to trim answers that were already complete.
- The fixed sentence fixed v1's free-text "what is missing" problem (16 of 35 answers instead of 27 of 37 with invented gaps), but not the stretching.
- The pattern across both versions: the four that got better all had gold sent; the new harmful Labour answer (C:1) had none. Encouraging partial answers helps when the right text is in the pile and hurts when it is not.

**Decision (Ayush):** the "answer the part you can" line stops here. Two versions failed for the same reason, and a third tweak would risk fitting the rule to these 56 questions. The finding is recorded: **encouraging partial answers cuts wrong refusals (19 -> 11 in v1, 13 in v2) but makes some correct answers worse or harmful, so the cautious default stays.** For a law tool, a wrong refusal costs the user a search; a wrong answer can cost them a right.

**Interview version:** "I tried prompting the model to answer the part of a question the retrieved law covers. It cut wrong refusals by a third, but a hidden relabel showed some correct answers became wrong. Two versions failed the same way, so I kept the cautious prompt rather than tune the rule to my test questions."

## Step 58: Fix 2 ("top15"): send 15 sections instead of 10, rule fixed before building (27 Dec 2026)

**Why this fix:** 7 of the 19 wrong refusals on the practice set had no gold section sent and 9 had only part of it (Step 53). A bigger pile is the simplest way to get more of the right text in front of the model, with no change to the rules.

**Free facts first (retrieval only, no Gemini, no answers read):** the top 15 begins with exactly the same 10 sections as today on all 56 practice questions, so the experiment only adds 5 sections. 9 answerable questions gain gold (5 of them wrong refusals today). The prompt grows by about 44%.

**The rule (in the plan, fixed before any code):** Stage A on the 56 practice questions: A1 net gain of at least 3 questions citing more gold, and no more wrong refusals than 19; A2 8 / 8 refused; A3 the hidden relabel as for `partial2`; A4 input tokens at most 1.6 x. Stage B (234 dev calls) as for fix 1. A1 differs from fix 1 because this fix aims at missing gold, not at refusals, and its reach is 9 questions.

**Risk to watch:** more sections also means more loosely related text, which is exactly what made `partial2` stretch (Step 57). A3 will show whether the cautious rules hold with a bigger pile.

**Built (after the rule was committed):** `blind_half_a.py` takes `top=15` (never together with `rules=`), saves to `answers_half_a_top15.json` / `answers_constitution_blind_top15.json`, records `top_k` in each run, and `compare top=15` prints fix 2's own A1 (net gain, refusals), A2 and A4 (input tokens) plus the changed answers. `blindpairs` / `blindreveal` with `top15` use the `partial2` A3. **Dry check:** first 10 sections identical on 19 of 19 and 37 of 37; gold gained on 5 Labour and 4 Constitution questions, as fixed in the rule; 19 + 37 = 56 calls; no file written. 247 tests pass.

## Step 59: Fix 2 ("top15") failed A1 and stops at Stage A (27 Dec 2026)

**What:** the one Stage A run with 15 sections instead of 10 on the 56 practice questions (56 calls, Ayush), default rules, same model.

**Results (first runs = baseline):**

| | Baseline (10 sections) | 15 sections | Rule |
|---|---|---|---|
| Gold in pile, Labour / Constitution | 0.500 / 0.736 | 0.626 / 0.805 | reported |
| Gold cited, Labour / Constitution | 0.351 / 0.543 | 0.368 / **0.491** | reported |
| Questions citing more gold / fewer | | 2 (B:2, D:19) / 3 (D:9, A:16, C:15) | A1 net -1, needs 3: **FAIL** |
| Wrong refusals | 19 | 17 | A1 no rise: pass |
| Not in the law, refused | 8 / 8 | 8 / 8 | A2: PASS |
| Input tokens per question, Labour / Constitution | 3,536 / 4,392 | 5,037 / 6,141 (1.42 x / 1.40 x) | A4: PASS |

**By the rule, fix 2 stops at Stage A**; the hidden relabel is not done (Ayush) and Stage B is not run.

**What we learned:**
- More sections did put more gold in front of the model (pile up on both laws), but the model did not use it. Of the 5 wrong refusals that gained gold (Labour B:2, B:11; Constitution C:13, D:25, D:35), only B:2 became an answer. On the Constitution, one answer that cited gold became a refusal (A:16) and others cited less, so cited fell from 0.543 to 0.491.
- Ayush's reading: the extra context distracted flash-lite. The numbers fit that (gold reached the model and was not cited), though with one run and a net change of one question, distraction and run-to-run noise cannot be fully separated. What is clear is that 15 sections bought no gain for 40% more input.
- Across fix 1 v1, v2 and fix 2, the weak point looks like the model's reading of the texts, not only retrieval: 12 of 19 wrong refusals already had some or all gold sent, and adding more gold did not change that.

**Interview version:** "Sending 15 sections instead of 10 raised the chance the right law was in the prompt from 74% to 81% on the Constitution, but the model cited it less often. More context is not free: a small model can get lost in it, so I kept 10."

## Step 60: A model experiment (gemini-3.8-flash): rule fixed before building (27 Dec 2026)

**Why:** three fixes failed and most wrong refusals had the gold in the prompt, so the next question is whether a stronger model reads the same texts better. Ayush chose this over the Labour `careful` prompt (which reaches only 4-8 Labour answers).

**The change (one):** only the model. Retrieval, 10 sections and the rules stay the same.

**The rule (in the plan):** Stage A on the 56 practice questions: wrong refusals 15 or fewer; 8 / 8 refused; a hidden relabel of every question where either run answered, with none worse and none newly harmful, and at least 3 more Correct & supported; cost at most $10 per 1,000 questions at 2027 prices and p50 at most 6 s. Stage B (234 dev calls) as for fix 1.

**Cost to keep in mind:** about 6 x flash-lite per question ($1.50 / $7.50 per 1M tokens from 1 Jan 2027 against $0.25 / $1.50), more if the model thinks a lot. A pass also breaks the "same model" rule once, on purpose: the new model's dev runs become the baselines.

**Also noted for the data-collection plan (8.8):** on the free tier Google states that content is used to improve its products. The privacy note must say so, or collection must run on a paid tier.

**Built (after the rule was committed):** `blind_half_a.py ... model=gemini-3.8-flash` (never with `rules=` or `top=`), answers in `answers_half_a_gemini-3.8-flash.json` / `answers_constitution_blind_gemini-3.8-flash.json`, the model recorded in each run; `compare model=...` prints A1, A2, A5 (tokens incl. thinking, cost at 2027 prices, p50 / p95) and the questions for the relabel; `blindpairs` / `blindreveal` with the model name relabel every question where either run answered and print A4 (Correct & supported, needs 3 more). The 2027 price is in `config.PRICE_PER_MILLION`. **Dry check:** prompts identical to the first runs on 19 of 19 and 37 of 37; 56 calls; no file written. Earlier `compare` results unchanged. 250 tests pass.

## Step 61: The gemini-3.8-flash run stalls: server overload, and thinking is too costly for A5 (28 Dec 2026)

**What happened:** the Stage A run saved 3 of 19 Labour answers on 27 Dec, then kept hitting 120 s timeouts and "server busy" (503) on 28 Dec; Ayush stopped it. The 3 saved answers were checked without new calls.

| Answer | Gemini time | Of which waiting between retries | Time spent in tries | Thinking tokens | Output tokens | flash-lite, same prompt |
|---|---|---|---|---|---|---|
| A:1 | 1,088 s | 600 s | 488 s (about 4 timed-out tries, then success) | 527 | 113 | 1.0 s |
| A:3 | 61 s | 0 s | 61 s (one try) | 624 | 138 | 1.7 s |
| A:13 | 103 s | 60 s | 43 s | 1,308 | 196 | 1.4 s |

**Diagnosis: mostly server overload, not thinking.**
- The 503 errors are the server saying it is busy.
- Time does not follow the amount of thinking: A:13 thought twice as much as A:3 (1,308 vs 624 tokens) and finished faster (43 s vs 61 s).
- A:3 produced about 760 tokens in 61 s in one try, about 12 tokens per second, far too slow for thinking alone to explain it.
- Thinking does add time, but seconds, not minutes. Three answers on two days are too few to be sure.

**What it means for A5:**
- **Latency:** the 3 answers took 43-488 s without waits, so A5's p50 of 6 s would fail by a wide margin unless the servers recover.
- **Cost (independent of overload):** on average 820 thinking tokens per answer, billed as output at $7.50 per 1M from 2027. With the practice prompts' sizes that is about $12.6 (Labour) and $13.9 (Constitution) per 1,000 questions, above A5's $10, even if every call were fast. Without thinking the same answers would cost about $4.8.

**Bug found and fixed (63620c4):** A5's p50 in `compare` added `llm_seconds`, which already includes the waits between retries; the rule leaves waits out. Fixed before any result was read; test added.

**What we learned:** a stronger model's default "thinking" is a hidden cost: here it is about 6 times the visible answer length. Free-tier capacity for a new model is also not guaranteed, which is a deployment risk on its own.

**Interview version:** "When I tried a stronger model, calls timed out. The logs showed the time did not follow the thinking tokens, so it was server overload. But even a fast run would have failed my cost limit, because thinking tokens are billed as output."

## Step 62: Low-thinking variant of the model experiment: rule fixed before building (28 Dec 2026)

**Decision (Ayush):** the default-thinking run of `gemini-3.8-flash` is **left unfinished** at 3 of 19 Labour answers (0 of 37 Constitution). It gives no result: three answers are not a measurement. Its partial answer file is kept untracked.

**The new variant is a second change, labelled as such:** the same model with its thinking turned down to the lowest setting Google documents for it. It is judged on its own, against the same flash-lite first runs, with the same A1-A5. Reported alongside: thinking tokens and how many calls hit a timeout or a 503.

**Stop condition, fixed now:** if this variant also cannot get past repeated timeouts and server-busy errors, we stop and log that 3.8 Flash is not usable on our free tier for now, and go to fix 3 (the Labour `careful` prompt) on flash-lite.

**Docs checked before building (Google's thinking page and the gemini-3.8-flash model page, 28 Dec 2026):** 3.8 Flash is controlled with `thinking_level` only; values low, medium, high; **default medium**; **lowest low**; "`minimal` is not supported and returns an error", and no "off" setting is listed. The installed SDK (google-genai 2.33.0) has `ThinkingConfig(thinking_level=...)`.

**Built:** `llm.GeminiLLM(thinking_level=...)` sends a thinking config only when a level is set (the cache key gains the level only then, so every older key is unchanged; tested); `load_pipeline(thinking_level=...)`; experiment `model=gemini-3.8-flash-low` in `blind_half_a.py` (model and level recorded in each run; priced as gemini-3.8-flash; `compare` also reports answers that needed a wait and retry). `blindpairs` / `blindreveal` judge it with the same A3 and A4. **Dry check:** prompts identical to the first runs on 19 of 19 and 37 of 37; 56 calls; no file written. 253 tests pass.

**Stop condition made exact (Ayush, 28 Dec 2026):** one failed day is enough, because the default-thinking run already failed on two days. A day fails when the runner gives up on its own (the 6th timeout in a row on one question, or its 503 waits run out) before both practice sets are done. Then no retry on a later day: we log that 3.8 Flash is not usable on our free tier for now and go to fix 3 on flash-lite.

## Step 63: gemini-3.8-flash is not usable on our free tier for now (28 Dec 2026)

**What happened:** the low-thinking run failed on its first day. Labour gave up at writer A line 1 (504 DEADLINE_EXCEEDED after repeated timeouts and 503s); Constitution gave up at writer A line 6 (503 "This model is currently experiencing high demand"). 0 of 56 answered, so no answer file was written.

**By the stop rule (one failed day): 3.8 Flash, with medium (default) and low thinking, is not usable on our free tier for now.** Neither variant gives a result: the default-thinking run stopped at 3 of 19 Labour answers on two days, the low one at 0. The default run's partial file (`answers_half_a_gemini-3.8-flash.json`, 3 answers) stays out of the results and out of git. The code for both variants stays, so the experiment can be run unchanged if free-tier capacity improves or a paid tier is used.

**What we learned:** a model is only an option if we can actually call it. On the free tier a new, popular model can be overloaded for days, and the failure is not ours to fix. That is also a deployment lesson: the app's model must be one whose free-tier capacity we have measured.

**Bug found by Ayush:** the Constitution run started even though the Labour run had given up, because the runner exited with status 0 after a failure, so `&&` did not stop the next command. Fixed below.

**Next (Ayush):** fix 3, the Labour `careful` prompt on flash-lite, with the option (a) rule.

**Interview version:** "I tried a stronger model, but on the free tier it timed out or was 'busy' for three days, and I'd fixed a one-failed-day stop rule beforehand. So I recorded it as not usable for now, not as worse, and moved on."

## Step 64: Fix 3, the Labour "careful" prompt, restated for the practice set (28 Dec 2026)

**Why now:** the stronger model could not be called (Step 63), so we test the other way to make the model read better: tell it exactly how to read. On the Constitution a similar rule (option B) raised Correct & supported from 2 to 8 of 15 (Step 32). On the Labour practice set 8 of 11 answers are partly correct.

**The change (one):** Labour rule 4 only. "Keep the answer short" becomes "say only what the section says, keep each condition with its noun, give provisos, exceptions and time limits, include other sub-sections of the same section that answer part of the question". The draft from 26 Dec is now the final text, word for word.

**The rule (in the plan):** Stage A on the 19 Labour practice questions: at least 2 more Correct & supported in a hidden relabel of every answered question; none worse or newly harmful; wrong refusals 8 or fewer and cited at least 0.351. Then Stage B, the 26 Dec dev rule (126 calls).

**Limit to keep in mind:** 19 questions and the measured label noise make this a small test; +2 is the smallest gain above that noise.

**Built (after the rule was committed):** `prompting.RULES_CAREFUL`, rule set `careful` (Labour filter only; frozen by sha256; a test checks it differs from `RULES` in rule 4 only, and that the defaults are unchanged); `eval_answers.py` refuses `careful` on other filters. `blind_half_a.py ... rules=careful` runs on Labour only (refuses `constitution`); `compare rules=careful` prints A3 (wrong refusals, cited) and the reported words, tokens and cost, and lists every question where either run answered for the relabel; `blindpairs` / `blindreveal` with `careful` print A1 (at least 2 more Correct & supported) and A2. **Dry check:** 19 of 19 prompts identical to the first run apart from the rules; 19 calls; no file written. 258 tests pass.

## Step 65: Fix 3 ("careful") failed A3 (28 Dec 2026)

**What:** the one Stage A run of the careful Labour rules on the 19 Labour practice questions (19 calls, flash-lite, Ayush).

| | Baseline | careful | Rule |
|---|---|---|---|
| Wrong refusals | 8 | 8 (the same 8) | A3 ≤ 8: pass |
| Gold cited | 0.351 | **0.333** | A3 ≥ 0.351: **FAIL** |
| Gold in pile | 0.500 | 0.500 | reported |
| Answer words / output tokens | 53 / 68 | 62 / 80 | reported |
| Cost per 1,000 questions | $0.99 | $1.03 | reported |

- The drop is one question: D:9 no longer cites Section 143. D:9's baseline answer was already labelled harmful (Unsupported claim).
- **By the rule, `careful` fails at A3**; the hidden relabel (A1, A2) is not needed and Stage B is not run. The careful rules stay as an optional rule set; the defaults are unchanged.
- It did not touch a single wrong refusal, which is what rule 4 predicted: it changes how an answer is written, not whether the model answers.

**Interview version:** "A stricter 'say only what the section says' prompt had worked on the Constitution, but on real Labour questions it changed nothing that mattered and lost one citation, so it stayed optional."

## Step 66: What the practice set taught us (28 Dec 2026)

Since 27 Dec the 56 real-language questions (37 Constitution + 19 Labour Half A) were a practice set, with every fix measured on them under a rule fixed before building.

| Fix | Side | Result |
|---|---|---|
| 1 `partial` (answer the part you can) | answer | failed A3: fewer refusals (19 -> 11), but 4 answers worse, 2 newly harmful |
| 1 v2 `partial2` (fixed sentence) | answer | failed A3: refusals 19 -> 13, 3 worse, 2 newly harmful |
| 2 `top15` (15 sections) | answer input | failed A1: more gold in the pile, but net one question fewer citing gold |
| 3 `careful` (Labour rule 4) | answer | failed A3: cited 0.351 -> 0.333, refusals unchanged |
| `gemini-3.8-flash`, default and low thinking | model | blocked: free tier overloaded (3 of 19, then 0 of 56) |

**What it means:**
- Four answer-side fixes failed, and the stronger model could not be tested. With flash-lite and the cautious rules, the answer side has little left to give without making some answers worse.
- **The main gap is retrieval on real users' phrasing.** Gold in pile is only 0.50 on the Labour practice set (dev 0.97) and 0.736 on the Constitution (dev about 0.95). When the right section is not sent, no prompt can fix the answer; and 7 of the 19 wrong refusals had no gold sent at all.
- Our dev questions do not look like real questions, so tuning on them overfits (weight 2, Step 45). **Fixing retrieval needs real questions**, which is one reason to deploy with opt-in collection (plan 8.8).
- The sealed Labour Half B stays untouched for the final test.

**Interview version:** "On questions written by real people, four prompt fixes failed under rules I fixed in advance, and the evidence pointed one way: the right law isn't retrieved for real wording half the time. So the next step was to get real questions, with consent, rather than keep tuning on my own."

## Step 67: Two retrieval experiments on real wording before deploying: rules fixed (28 Dec 2026)

**Decision (Ayush):** Stage 8 waits. The gap on real wording is the pile, so two retrieval ideas get a fair test on the 56 practice questions first: **R1** query rewrite (built in Stage 4, but judged then on dev questions whose pile was already 0.97) and **R2** generated questions (doc2query: for each section, Gemini writes the questions a normal person might ask, from the law text only, and they become extra search entries).

**The rules (in the plan, committed before any call):** Stage 1 is retrieval only: Labour pile 0.50 -> at least 0.60, Constitution 0.736 -> at least 0.80, and the dev pile may not drop more than 0.02. Fail = stop, no answer run. Stage 2 (answers + hidden relabel, the same A-rules as before) and Stage 3 (dev regression) follow only on a pass. Cost and latency are reported for each.

**Why a second sample is built in:** Step 44 showed rewrites change from run to run. R1's Stage 2 makes fresh rewrites and must clear the same pile thresholds again.

**Stage 8 plan updated:** free hosts first, compared with Hugging Face PRO (Docker Spaces now need a paid plan); free Gemini tier at launch; data collection built but switched off.

**R1 Stage 1 built:** `src/practice_retrieval.py` (`rewrite [constitution]` = one rewrite call per practice question, cache off, saved after each, exit status 1 if it stops; `check rewrite` = free pile check per law on the practice and dev sets, rules R1.1 and R1.2, rewrite cost and latency). Prints writer, line and numbers only. 263 tests pass. Free part already known: the practice pile with the question alone reproduces the first runs (Labour 0.500); Labour dev pile with the saved dev rewrites 0.970 -> 0.990 (gains rows 83 and 120, loses none).
Constitution, free part: practice pile with the question alone 0.736 (reproduces the first run); dev pile with the saved dev rewrites 0.949 -> 0.972 (gains rows 7 and 54, loses none). So R1.2 passes for both laws before any practice call; R1.1 needs the 56 practice rewrites.

## Step 68: R1 Stage 1 passed; Stage 2 reuses the measured rewrites (29 Dec 2026)

**Stage 1 result (Ayush ran the 56 rewrite calls and the free check):**

| | Question alone | Question + rewrite | Needed |
|---|---|---|---|
| Labour practice pile | 0.500 | **0.637** | at least 0.60 |
| Constitution practice pile | 0.736 | **0.853** | at least 0.80 |
| Labour dev pile | 0.970 | 0.990 | drop at most 0.02 |
| Constitution dev pile | 0.949 | 0.972 | drop at most 0.02 |

No practice question lost gold. **R1 Stage 1 passes**: the first fix that moved the real gap.

**Stage 2 changed before the run (Ayush):** the answers reuse the saved Stage 1 rewrites, so they use exactly the searches we measured, and no rewrite call is repeated (56 answer calls, not 112). The price: Stage 2 is no longer a second sample of the rewrite, which Step 44 showed can change from run to run. That check now happens in Stage 3, which uses fresh rewrites on the dev sets. A4 counts the Stage 1 rewrite call with each answer.

**For Stage 8:** in the live app the rewrite call needs a short timeout of its own, and on a timeout or error the app falls back to the original question, so a hung rewrite never costs the user an answer.

**R1 Stage 2 built:** `blind_half_a.py ... rewrite=saved` searches each practice question with its saved, committed Stage 1 rewrite (pipeline mode `rewrite`, no rewrite call) and stores the rewrite's tokens and time with each answer; `compare rewrite=saved` prints A0 (the answer run's piles), A1 (net gain), A2 (all not-in-the-law questions refused), A4 (cost and p50 including the rewrite call) and the changed answers; `blindpairs` / `blindreveal` with `rewrite` use the `partial2` A3. The 56 practice rewrites are committed (023cada). **Dry check:** piles 0.637 (Labour) and 0.853 (Constitution), the same as Stage 1; 19 + 37 = 56 answer calls. 267 tests pass.

## Step 69: R1 Stage 2 (query rewrite) failed A3; free diagnosis of the 3 worse answers (29 Dec 2026)

**What:** the answer run on the 56 practice questions with the saved Stage 1 rewrites (56 calls, Ayush), then the hidden relabel of the 21 changed answers.

| | Baseline | With rewrite | Rule |
|---|---|---|---|
| Gold in pile, Labour / Constitution | 0.500 / 0.736 | 0.637 / 0.853 | A0: pass |
| Gold cited, Labour / Constitution | 0.351 / 0.543 | 0.405 / 0.566 | reported |
| Questions citing more / fewer gold | | 6 / 3 (net +3) | A1: pass |
| Wrong refusals | 19 | 13 | A1: pass |
| Not in the law, refused | 8 / 8 | 8 / 8 | A2: pass |
| Cost per 1,000 / p50 / p95 (with the rewrite call) | | $1.35 / 5.7 s / 125.6 s | A4: pass |
| Hidden relabel of 21 changed | | better 7, same 11, **worse 3** | A3: **FAIL** |
| Newly harmful | | **2** (Constitution A:12, Labour D:11, both Wrong) | A3: FAIL |

- Better (7): 6 wrong refusals became partly correct answers (Constitution A:7, D:25, D:27; Labour B:2, C:1, D:21), and Labour D:9 went from Unsupported claim to partly correct.
- Worse (3): Constitution A:12 (partly correct -> Wrong), Constitution C:9 (partly correct -> wrong refusal), Labour D:11 (wrong refusal -> Wrong).
- Correct & supported among the 21: 5 before, 5 after. C:7 and C:10, which broke under both `partial` versions, stayed correct.
- **By the rule, R1 fails; no Stage 3.** Rewrite stays an optional mode (`rewrite`, `rewrite_live`); the defaults are unchanged.

**Free diagnosis (law text read for each claim):**

| | What the rewrite did | Search, with vs without | What the answer got wrong | Side |
|---|---|---|---|---|
| Constitution A:12 | A faithful restatement in the law's words ("powers and functions ... provincial level ... distribution of state power") | Gold 162 sent both times; **Schedule 6 newly sent** (all gold now in the pile). Also new: Articles 231, 233, 235 (relations between governments), not asked about | **Misread sections it was given:** Article 233(1) says a Province "shall render assistance", the answer says "may"; it cites 162(4) for legislative power, but 162(4) is about executive power. The 233 error is in a section the rewrite brought in | answering (search widened the topic) |
| Constitution C:9 | Restated faithfully, more abstractly ("persons who have not attained the age of majority") | The same gold sent both times (39 and 17; 48 missing both times). Articles 11, 51, 52 replaced by 18, 38, 42, 43 (broader rights articles) | **Refused although the same gold was in the pile.** The baseline answer was already unstable: it answered, then added the refusal sentence | answering |
| Labour D:11 | A faithful restatement ("discriminatory treatment ... excessive work duties") | Gold 163 sent both times; **162 newly sent** (2 of 3 gold; 6 missing both times) | **Misread a gold section:** Section 163(1)(c) gives the discrimination complaint to the Department; the answer says "the Department or the Office" (the section title names both). It also leaves out the fine and that extra work alone is not discrimination | answering |

**The plain conclusion:** search did what it should. In all three, the rewrite was faithful and the gold stayed in the pile or grew. All three failures happened when the model answered: two misread sections they were given, and one refused although its gold was there. The rewrite helped indirectly in one case (A:12) by widening the pile to neighbouring topics, which gave the model more text to misread.

**The general pattern across five experiments:** flash-lite's weak point is reading. It confuses "shall" and "may", which body a sub-section names, and which clause covers which power, and it refuses or answers unpredictably on multi-part questions. Any change that turns refusals into answers, or gives the model more text, turns some refusals into partly correct answers and a few into misreadings. Under "none worse, none newly harmful", 7 better against 3 worse is a fail, and the same is likely for any retrieval fix while the answer model stays the same.

**Decision (29 Dec 2026, Ayush):** the rule stays "none worse, none newly harmful" for R1, with no change after the fact. R1 would also fail a looser "harmful must not rise" rule: harmful answers among the 21 went from 1 (Labour D:9, Unsupported claim) to 2 (Constitution A:12 and Labour D:11, both Wrong). R2 (generated questions) is skipped for now, because the bottleneck is the answering model, not search.

**Interview version:** "Query rewriting finally fixed retrieval on real wording: the right law in the prompt went from 50% to 64% on Labour and 74% to 85% on the Constitution. But the answers failed my no-regressions rule, and every failure traced back to the model misreading text it had been given. So the bottleneck moved from search to reading."

## Step 70: Which stronger Gemini models can we use on the free tier? (29 Dec 2026)

**What:** a free check before any model experiment. I read Google's models, rate-limits, pricing and thinking pages, listed the models our key can see (a free call), and made at most 3 one-word test calls per candidate ("Reply with the single word OK.", default thinking, 90 s timeout).

| Model | Test calls | Free tier | Price in / out per 1M tokens | Thinks by default |
|---|---|---|---|---|
| `gemini-3-flash-preview` | **2 of 2 OK** (1.7 s, 3.0 s) | yes | $0.50 / $3.00 | yes (high); "minimal" possible |
| `gemini-3.5-flash-lite` | **2 of 2 OK** (1.5 s, 1.2 s) | yes | $0.30 / $2.50 | minimal (like 3.1 Flash-Lite) |
| `gemini-4-hydrogen` | 2 of 3 OK (1 timeout at 90 s, then 4.8 s, 1.9 s) | yes | $1.50 / $7.50 | yes (high); lowest "low" |
| `gemini-helium` | 2 of 3 OK (one 503) | yes (data used to improve products) | $1.50 / $7.50 | yes (high); "minimal" possible |
| `gemini-4-helium` | 1 of 3 OK (two 503s) | not on the docs pages | not on the docs pages | - |
| `gemini-3.5-flash`, `gemini-3.6-flash`, `gemini-3.7-flash` | 0 of 3 (503 "high demand", one 504) | 3.6: yes; 3.5 and 3.7 not on the docs pages | 3.6: $0.75 / $3.75, $1.50 / $7.50 from 1 Jan 2027 | 3.6: yes (medium) |
| `gemini-3.8-flash` | 0 of 3 (429, free-tier quota exceeded) | yes | $1.50 / $7.50 from 1 Jan 2027 | yes (medium) |
| `gemini-3.1-pro-preview`, `gemini-4-neon`, `gemini-4-carbon` | 0 of 1 (429, **free-tier limit 0**) | **no** | $2.00 / $12.00; $3.00 / $15.00; $4.00 / $20.00 | yes |

- The rate-limits page gives no free-tier requests-per-minute or requests-per-day numbers for any Gemini text model; it points to the AI Studio dashboard. Not guessed.
- The 3.8 Flash 429 text was cut off before the limit number, so I cannot say which free limit was hit. No more calls were made (3 was the cap).
- Gemini 4 Hydrogen and Helium thinking tokens on a one-word reply were 18-27; on our real prompts they will be far higher (3.8 Flash used 527-1,308).
- `gemini-3-flash-preview` is a preview, which the pricing page calls a "legacy Flash model". Google promises at least 2 weeks' notice before shutting down a preview.

**What it means:** four candidates worked today: 3 Flash preview, 3.5 Flash-Lite, 4 Hydrogen and Helium. Only the first two answered every call. Whether any of them reads the law better than 3.1 Flash-Lite is exactly what an experiment would measure; the docs do not say.

**Interview version:** "Before testing a stronger model, I checked what was actually usable: half the stronger models had no free tier or were overloaded that day. Three tiny calls per model told me more than the docs, which listed no free limits at all."

## Step 71: Built the stronger-model experiment (gemini-3.5-flash-lite + saved R1 rewrites) (29 Dec 2026)

**What:** Ayush chose `gemini-3.5-flash-lite` over `gemini-3-flash-preview`. It is stable, and it thinks at "minimal" by default like our model, so the test isolates reading ability. The rule was committed in the plan before building. The experiment makes **two changes, labelled as such**: the model, and search with the saved R1 rewrites.

- Price checked on the pricing page: $0.30 / $2.50 per 1M tokens, no dated change.
- One experiment entry, `model=gemini-3.5-flash-lite-rewrite`, carries both changes. `rewrite=saved` on top of it is refused as a second experiment.
- **compare** reuses the model experiment's A1, A2 and A5. A5 adds the saved rewrite call: its tokens priced at 3.1 Flash-Lite prices (the model that made it), and its time without waits. A new block compares against R1's flash-lite answers: A0 (identical prompts), plus a reported "model alone" view.
- The hidden relabel uses the model experiment's A3 and A4: every question where either run answered; none worse, none newly harmful, at least 3 more Correct & supported.
- Free-tier requests per day for this model: not recorded yet. The figure Ayush sent was still the placeholder.

| Dry check (free) | Labour Half A | Constitution practice |
|---|---|---|
| Prompts identical to the R1 answer run | 19 of 19 | 37 of 37 |
| Gold in pile | 0.637 | 0.853 |
| Gemini calls a run would make | 19 | 37 |

**Interview version:** "To test whether a stronger model reads the law better, I kept the search exactly as in the last experiment, checking that every prompt was byte-for-byte the same, so the only thing that could change the answers was the model."

## Step 72: Gemini 3.5 Flash-Lite + saved rewrites failed A1 and A5; built the 3 Flash preview learning check (29 Dec 2026)

**What:** the 56-call run (Ayush) finished with no retries (0 answers needed a wait). The free `compare`:

| | Flash-Lite 3.1 first runs | R1 (3.1 + rewrite) | 3.5 Flash-Lite + rewrite | Rule |
|---|---|---|---|---|
| Gold in pile, Labour / Constitution | 0.500 / 0.736 | 0.637 / 0.853 | 0.637 / 0.853 | A0: PASS (56 of 56 prompts identical to R1) |
| Gold cited, Labour / Constitution | 0.351 / 0.543 | 0.405 / 0.566 | **0.291 / 0.434** | reported |
| Wrong refusals (48 answerable) | 19 | 13 | **23** | A1 (15 or fewer): **FAIL** |
| Not in the law, refused | 8 / 8 | 8 / 8 | 8 / 8 | A2: PASS |
| Cost per 1,000 (rewrite call included) / p50 | $1.19 / 2.9 s | $1.35 / 5.7 s | $1.60 / **6.1 s** | A5 (at most $10, 6 s): **FAIL** |

- **By the rule, it fails.** Every part must hold, so the hidden relabel (A3, A4) is not done.
- **A1 is the real failure.** Against R1 (same prompts, so the model is the only difference), 11 questions that R1 answered are now refused: Labour B:2, B:8, B:12, D:9, D:21; Constitution A:7, A:16, B:15, D:25, D:27, D:31. 8 of the 11 had all their gold in the prompt. The model cited more gold on only 1 question and less on 11.
- **A5 is a near miss.** The model's own time is fast (2.3-2.7 s on average, vs R1's 11-14 s, which included hangs). The p50 crosses 6 s because of the saved rewrite calls (7.6 s on average on the Constitution set), which R1 had too.
- **What it means:** the newer Flash-Lite is not a better reader for us. It is more cautious, and it refuses questions whose answer is in front of it. The gap is not "more model" within the Lite family.

**Next (Ayush's rule):** `gemini-3-flash-preview` once, as a learning check only (the same rule and the same saved rewrites; it can never become the default). Price checked: $0.50 / $3.00 per 1M tokens, no dated change; thinking "high" by default (thinking tokens billed as output). Built as `model=gemini-3-flash-preview-rewrite`; the dry check shows 56 of 56 prompts identical to the R1 run. Then Stage 8 regardless.

**Interview version:** "I swapped in a newer Flash-Lite model with the search held exactly fixed, and it got worse: it refused 11 questions whose answer was in its prompt. A newer model isn't automatically a better reader for your task, so you measure."

## Step 73: Gemini 3 Flash preview learning check stopped on the free daily limit; partial, Labour only, not judged (29 Dec 2026)

**What happened:** the run hit the free-tier daily limit for `gemini-3-flash`: **20 requests per day** (429, quota 20). Labour finished 19 of 19; Constitution 0 of 37. By Ayush's decision it is **not finished**: a partial learning check, Labour only, **not judged** against the rule.

| Labour Half A (19) | First run (3.1) | R1 (3.1 + rewrite) | 3 Flash preview + rewrite |
|---|---|---|---|
| Wrong refusals | 8 | 4 | 4 (the same four: B:11, B:14, C:2, C:6) |
| Gold cited | 0.351 | 0.405 | **0.475** |
| p50 without / with the saved rewrite call | | | 9.4 s / 10.4 s (A5 limit 6 s) |
| Thinking tokens per answer (average) | 0 | 0 | 913 |

- It needed a wait and retry on 2 of the 19 answers.
- **What it suggests (one law, 19 questions, no relabel, so a hint, not a result):** a thinking Flash model cites more of the right law than either Lite model, without more refusals. But it is slow (thinking adds several seconds), and its quality was not hand-checked.
- **For the app:** 20 requests a day makes it **unusable for a free public app**.
- **First thing to retest if we move to a paid key: "thinking model + rewrite"**, with the full rule (both laws, hidden relabel).
- **Defaults unchanged:** 3.1 Flash-Lite, no rewrite. Next: Stage 8.

**Interview version:** "The one model that looked better, a thinking Flash model, cited the right law more often, but the free tier allowed 20 requests a day and it took about 10 seconds. So I shipped on the cheaper model and noted it as the first retest with a paid key."

## Step 74: Froze the system and built the tools for the final sealed test (Labour Half B) (29 Dec 2026)

**What:** Stage 8 is on hold. The final test's rule was written into the plan before anyone reads Half B. Then the system was frozen and checked, and the Half B tools were built without opening any Half B question.

- **Frozen system:** `gemini-3.1-flash-lite`, no rewrite, default rules (Labour `standard`, Constitution `complete`), `RERANK_WEIGHT` 1, top 10, cache off. Checks: 279 tests pass; the free dry check rebuilds every dev prompt identically (Labour 126 of 126, Constitution 108 of 108). Git tag `final-system` on the commit with these tools.
- **`label_blind.py labourb`:** makes `eval/blind/labour_half_b_labels.csv` from the half-B rows of the split (once, labels empty), then the usual labelling screen.
- **`blind_half_b.py`:**
  - `check`: are the labels finished and committed; is the system frozen.
  - `run`: the one run of 19 calls. It refuses unless the labels are complete and committed, and unless `src/` and `data/` equal the tag. It prints progress only, never a score.
  - `score`: refuses until every answer has a faithfulness label and that file is committed. Then it prints Half B next to Half A's first run and the Labour dev set, plus cost and latency.
- **`label_faithfulness.py blindb ayush`:** every Half B answer in a fixed shuffled order (seed 20261229), clean refusals by code, and no counts printed at the end.

**Why keep the scores hidden:** if the labeller sees "cited 0.4" first, borderline answers drift towards the number. Labels committed before any score cannot.

**Interview version:** "For the final test I froze the system with a git tag that the runner checks, committed the labels before the run, and hid every score until my answer-quality labels were committed too, so nothing could be tuned or nudged after seeing results."

**Fix (30 Dec 2026, before the run):** the labelling helper said "19 of 19 finished" while `blind_half_b.py check` found one row whose type was `single` but whose gold had two groups. The helper had its own, looser "finished" rule. Now there is one rule (`label_blind.row_problems`), used by both the helper and the runners' check. The helper reopens such a row and says why. `go A 4` jumps to any row. The check now also needs a reference answer, as the helper always did; the three earlier label files still have 0 problems. The `final-system` tag moved to the fix commit: only labelling tools and tests changed, not the answering system.

## Step 75: Final sealed test on Labour Half B: results and error analysis (30 Dec 2026)

**What:** Ayush labelled the 19 Half B questions by reading the law (committed 5e60825). Then came the one run (19 calls), and Ayush's faithfulness labels of every answer (committed 067f296). Only then did `score` show any number. The system was the frozen `final-system` (3.1 Flash-Lite, no rewrite, default rules, weight 1, top 10). **These are the headline final numbers, exactly as scored; nothing is tuned afterwards.**

| Labour Act | Dev set (126; 101 answerable) | Half A, first run (19; all answerable) | **Half B, final test (19; 17 answerable)** |
|---|---|---|---|
| Gold in pile | 0.970 | 0.500 | **0.598** |
| Gold cited | 0.970 | 0.351 | **0.309** |
| MRR | 0.791 | 0.537 | **0.540** |
| Wrongly refused (automatic count) | 2 of 101 | 8 of 19 | **7 of 17** |
| Wrongly refused (hand labels) | – | 8 of 19 | **8 of 17** |
| Not in the law, refused | 25 of 25 | – | **2 of 2** |
| Correct & supported among answered (hand) | 48 of 73 = 66% (100-question Stage 2 run) | 2 of 11 | **4 of 9** |
| Partly correct (hand) | 23 of 73 | 8 of 11 | **4 of 9** |
| Harmful (hand) | 2 of 100 | 1 of 19 (B:9) | **1 of 19 (A:17, Unsupported claim)** |
| Latency p50 / p95 (waits left out) | 3.0 s / 6.2 s | 2.9 s / 6.2 s | **2.8 s / 121.9 s** (hung calls) |
| Cost per 1,000 questions (paid price) | $0.92 | $0.99 | **$0.86** |

**Why 7 automatic vs 8 hand-labelled wrong refusals:** B:7 is a *mixed* answer. It answers the leave part from Section 41, then adds the refusal sentence for the complaint part. The automatic count treats only a *clean* refusal (the refusal sentence in the first line) as a refusal, and counts mixed answers as answered (decided 23 Dec, log Step 18). Ayush labelled it Wrong refusal, because it does not answer what was asked (can I complain).

**Error analysis (9.3): every one of the 13 failures (8 wrong refusals, 4 partly correct, 1 unsupported), by its main cause; gold ranks checked without the LLM:**

| Bucket | Questions | Count |
|---|---|---|
| 1. Search missed every gold section | D:15 (refused), A:17 (unsupported: answered from Section 165, an appeal right, instead of the complaint route), C:3 (partly: answered from neighbouring sections 64, 65) | 3 |
| 2. Search found part of the gold; the missing part decided the outcome | A:2, B:7, B:10, D:5 (refused); D:3 (partly: Section 31, overtime pay at 1.5 times, never sent) | 5 |
| 3. Every gold section was sent, and it still refused | B:6, C:14, D:7 | 3 |
| 4. Gold sent, but left out of the answer | B:4 (Section 52 sent at rank 3, not used), D:17 (Section 145 sent at rank 10, not used) | 2 |
| Misreading (a wrong claim from a section sent) | none | 0 |

**Patterns (general, not rules for one question):**
- **The complaint route is never found.** Section 162 (the right to complain, within six months) was gold in 4 Half B questions and sent in **0**; it was also never sent in Half A (0 of 1). Section 163 was sent in 1 of 7. Personal questions say "can I complain" or "is there anything I can do"; the law says "complaint ... to the authority". The search follows the topic (salary, leave), and the procedure section never ranks. This one gap touches 6 of the 13 failures (A:17, B:7, B:10, C:3, D:5, D:15).
- **"The law does not say" is treated as "I cannot answer".** In C:14 (how often is a labour audit done) and D:7 (leave for a parent's illness), the honest answer is a gap: the Act requires an audit but sets no frequency, and sick leave covers only one's own illness. The model wrote exactly that in its refusal's "nearest sections" line, but behind the refusal sentence it counts as a wrong refusal.
- **Over-refusal is the main failure, not wrong answers:** 8 of 17 answerable questions were refused, and only 1 answer of 19 was harmful. No answer misread a section it was sent; that differs from the practice set, where misreadings appeared once more answers were forced.
- **Personal questions do worst:** 4 of the 8 personal questions were refused (cited 0.198), against 3 of 7 general ones.
- **Half B vs Half A:** more gold reached the model (0.598 vs 0.500), the same refusal problem (8 vs 8 by hand), fewer partly correct and more fully correct answers (4 of 9 vs 2 of 11). 19 questions is a small sample (one question moves a rate by about 0.05), labelled by one person.
- **Latency:** p95 121.9 s comes from calls that hung until the limit; p50 is 2.8 s.

**Interview version:** "On a sealed test of real questions, the system almost never misled anyone (1 harmful answer in 19), but it refused 8 of 17 answerable questions. The error analysis showed why: people ask 'can I complain', and the search never finds the Act's complaint section, which was 0 for 4."

## Step 76: v2 fix 1, refusal chips name what the model named (page only, answers unchanged) (30 Dec 2026)

**Problem:** for "how old minimum do you have to be to become prime minister in nepal" (Both laws), the refusal text named Articles 76 and 87, but the chips showed 64, 164 and 78. They came from two places. The text is Gemini's "nearest" line; the chips were simply the top 3 sections by search. A free dry run showed that 87 (rank 5) and 76 (rank 7) had both been sent. Also, the refusal's line was never checked: the API parsed no citations in a clean refusal.

**Fix (v1 stays frozen at `final-system`; this is v2):**
- The API parses the refusal's line as well. `refusal_pointers` lists each section it names that exists, with `was_given`, the sent ones first in search order. A made-up number goes to `invalid_citations`. Clean refusals still have no `citations`, so the scores do not change.
- The page shows the named sections that were sent as chips ("Sections named above"). If none were named, it shows the top 3 by search ("Closest sections we found"), as before. It warns when the line names a section the model was not given, or one that does not exist.
- Saved runs so far: 0 of 297 refusals that name sections named an unsent one (541 clean refusals checked), so the warning is a guard, not a common case.
- Tests: 4 API tests (named and sent; not sent and made-up; Both laws labels; no pointers on an answer) and 1 page test (chips and fallback, including an older response without the field). 286 Python tests and 54 page tests pass; the build works. Screenshots were taken with a scratch server (real dry search, scripted refusal texts, no Gemini).

**Interview version:** "The refusal card said 'see Articles 76 and 87' but showed buttons for other articles, because the buttons were just the search's top 3. Now the buttons follow what the model actually named, and the page checks that those sections exist and were really given to the model."

**Change (Ayush, same day):** the model's picks are added in front of the search's top sections, not instead of them. The page shows up to 5 chips: first the sections the refusal's line names (only if they were sent), then sections in search order, with no section twice. The heading stays "Closest sections we found".

## Step 77: v2 fix 2, the "combine sections" rule, built and dry-checked (30 Dec 2026)

**What:** the rule was committed in the plan before building (302d5d9). Then the rule texts were written once, not to be reworded after Stage A:
- `RULES_COMBINE` (Labour), `RULES_CONSTITUTION_COMBINE` (from the Constitution default `complete`) and `RULES_ALL_COMBINE` (Both laws, only for the reported example).
- Each differs from its default in rule 3 only. If the answer follows from two or more given sections read together, the model answers with each step cited and says how they connect; it joins only steps the sections state. Otherwise it gives the same exact refusal sentence.
- sha256 frozen-text tests; the defaults are unchanged.

**Tools:**
- `blind_half_a.py dry|run|compare rules=combine` (both practice sets). `compare` prints A1 (wrong refusals no rise), A2 (all refused) and the changed answers for the hidden relabel (`label_faithfulness.py blindpairs ayush combine`, A3 = none worse, none newly harmful).
- `src/example_combine.py dry|run`: the Prime Minister example, 4 calls, saved to `eval/example_combine.json`, never part of the decision.

**Dry checks (free):**
- Practice prompts identical to the first runs apart from the rules: Labour 19 of 19, Constitution 37 of 37.
- The example sends the same 10 Articles under both rule sets (64, 164, 78, 170, 87, 84, 76, 298, 176, 223), with 76 and 87 among them.
- 289 tests pass.

**Rule tightened before any run (Ayush, 30 Dec 2026):** as first written, Stage A could pass with no gain at all. Two gain requirements were added, and the other conditions stay:
- A1: wrong refusals must fall by at least 2 (19 -> 17 or fewer).
- A4: the hidden relabel must show at least 2 more Correct & supported than the baseline.

No `combine` answer existed when this was committed. `compare` and `blindreveal` print both checks; tests cover the thresholds.

## Step 78: v2 fix 2 ("combine") failed A1; refusal chips shipped as v1.1 (30 Dec 2026)

**Stage A (56 practice calls, Ayush) and the reported example (4 calls):**

| | First runs | combine | Rule |
|---|---|---|---|
| Wrong refusals (48 answerable) | 19 | **18** (Labour 8 -> 7: C:1 answered; Constitution 11 -> 11: D:27 answered, A:16 newly refused) | A1 (17 or fewer): **FAIL** |
| Not in the law, refused | 8 / 8 | 8 / 8 | A2: pass |
| Gold in pile, Labour / Constitution | 0.500 / 0.736 | 0.500 / 0.736 (same sections sent) | – |
| Gold cited, Labour / Constitution | 0.351 / 0.543 | 0.351 / **0.509** | reported |
| Words per answered question, Labour / Constitution | 60 / 144 | 86 / 156 | reported |

- **By the rule, combine fails at A1.** All conditions must hold, so there is no hidden relabel (A3, A4) and no Stage B. `combine` stays an optional rule set; the defaults are unchanged.
- **The reported example worked, and was never part of the decision.** The Prime Minister age question was answered correctly under both the Constitution and the Both-laws filters: Article 76 (the PM is a member of the House of Representatives) plus Article 87(1)(b) (25 years), with each step cited. Today's rules refused it under both.
- **What it means:** the rule does what it says on a clean two-step question, but on real practice questions it barely moved refusals (net 1 fewer). Answers got longer, and Constitution citations fell. The practice set has few questions of this two-step kind, so it cannot judge the rule well.
- **Future item:** judge `combine` on a new sealed set of multi-step questions written by other people.

**Fix 1 shipped as v1.1:** the refusal chips change no answer. Checks against `final-system`: the answering code is unchanged (pipeline, retrieval, LLM, config, corpus and the default rule texts), and the free dev dry check rebuilds every prompt identically. Tagged `v1.1`.

**Interview version:** "A rule that let the model join two sections fixed my Prime Minister example, but on 56 real practice questions it cut refusals by only one and made the Constitution answers cite less. So it stays optional until I can test it on a sealed set built for multi-step questions."

