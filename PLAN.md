# Annual Report Q&A: Plan

Users ask questions about five public companies' annual reports and get answers in which every claim cites a company and page.

Status: **approved** on 27 Dec 2026, with Neon and GitHub account `kaustubh0777`. Alphabet replaced Microsoft, whose site blocks automated downloads. Facts below were checked against official pages on 27 Dec 2026.

## 1. Decisions needed from you

### Decision 1: replace Qdrant Cloud with Neon Postgres (recommended)

Qdrant's docs now say: *"Add a credit card on the Billing Details screen to create a free cluster. You will not be charged."* ([source](https://qdrant.tech/documentation/cloud/create-cluster/)) That breaks your "never a plan that needs a payment card" rule.

| | Qdrant Cloud free | Neon free |
|---|---|---|
| Card | **Required** | [Not required](https://neon.com/pricing) |
| Storage | 4 GB disk | 1 GB per project, far more than five reports need |
| Dense and sparse vectors | Yes | Yes, with [pgvector](https://neon.com/docs/extensions/pgvector) `vector` and `sparsevec` |
| Rank fusion | Built in | We write it in SQL, about 20 lines |
| Unused for a while | Suspended after 1 week, deleted after 4 | Sleeps after 5 minutes, wakes on the next query |
| Daily usage cap and logs | Needs a second service | Same database |

What you give up is the Qdrant name on your CV, plus its built-in fusion. What you gain is one service instead of two, and fusion code you can explain in an interview.

### Decision 2: the five reports

Proposed: the latest annual report (Form 10-K) from **Apple, Alphabet, NVIDIA, Tesla and Coca-Cola**. They are well known, cover different industries, and have comparable sections. In milestone 1 I will confirm that each has an official PDF and record its URL, fiscal year and checksum. If one does not, I will ask you before swapping it.

The PDFs stay out of git. A script downloads them from the source.

### Decision 3: the GitHub account

This laptop is logged in to GitHub as `rokagroupglobal` and to Vercel as `kaustubh0777`. Which GitHub account should own the public portfolio repo?

## 2. Services and limits

| Service | Use | What I verified |
|---|---|---|
| Gemini API | Embeddings, reranking, answers | [Free tier](https://ai.google.dev/gemini-api/docs/pricing) covers `gemini-embedding-2`, `gemini-3.5-flash-lite` and `gemini-3.8-flash` |
| Groq | Backup for answers | `openai/gpt-oss-120b`. The [limits page](https://console.groq.com/docs/rate-limits) shows 10 requests/min, 100/day and 8K tokens/min, but does not clearly label the table as the free plan |
| Neon | Search, usage cap, logs | 1 GB storage, 100 compute-hours/month, 5 GB transfer/month |
| Vercel Hobby | Hosting | Python streaming works, 300 s maximum, 500 MB Python bundle, daily cron, personal/non-commercial use only |
| GitHub Actions | Lint and tests | Used with a public repo |

Still to confirm:

- **Gemini's daily limits.** Google shows them only inside your AI Studio account. I will ask you to read them out, then set our cap below them.
- **Cards for Gemini and Groq.** Their docs ask for a payment method only when upgrading, but do not explicitly promise a card-free sign-up. If either asks for a card, stop and tell me.
- **Vercel Services**, which hosts Next.js and FastAPI together, is in beta. The fallback is two Vercel projects from the same repo.

Gemini's free tier uses submitted content to improve Google's products. The reports are public, but the UI will tell visitors not to enter private information.

## 3. Architecture

```mermaid
flowchart LR
  subgraph Laptop["Your laptop: ingestion"]
    PDF[5 PDFs] --> X[Extract text and tables by page]
    X --> C[Chunk by section]
    C --> E[Dense and BM25 vectors]
  end
  E --> DB[(Neon Postgres + pgvector)]
  subgraph Vercel
    UI[Next.js UI] --> API[FastAPI]
  end
  API --> G[Gemini]
  API -. backup .-> Q[Groq]
  API <--> DB
  CR[Daily cron] --> API
```

### What happens to a question

1. **Check:** validate length and company filter, then take one unit from the daily cap.
2. **Embed:** turn the question into a 768-number vector with Gemini.
3. **Search:** get the top 20 by meaning (dense) and the top 20 by keyword (BM25).
4. **Fuse:** merge both lists with reciprocal rank fusion (RRF).
5. **Rerank:** one Gemini Flash-Lite call orders the top 20 and keeps the best 5. If it fails, use the RRF order.
6. **Refuse or answer:** weak evidence returns "Not found in these reports". Otherwise the model answers using only those passages.
7. **Verify, then stream:** the server releases one sentence at a time, only after checking that its citation points to a retrieved passage and its numbers appear there.
8. **Log:** save latency, tokens, model and outcome.

### Main design choices

| Choice | Reason |
|---|---|
| BM25 vectors built with small Python code | No heavy ML library on Vercel |
| Exact vector search, no approximate index at first | A few thousand chunks is small, and exact search misses nothing |
| `pdfplumber` for PDFs | MIT licence. PyMuPDF is AGPL or commercial, which complicates a public repo |
| A chunk never crosses a page | Every citation has one clear page |
| Store both PDF page and printed page number | They often differ. Links use the PDF page and the UI shows both |
| Reranking with an LLM call | Fits the free tier, with no model to host |
| Sentence-by-sentence streaming | Slightly less fluid than word-by-word, but unverified claims never reach the user |

### When something fails

| Failure | Response |
|---|---|
| Gemini is slow or rate limited | Retry with backoff and jitter within a total time budget |
| Gemini answers are unavailable | Groq, with a shorter context to fit 8K tokens/min |
| Embeddings are unavailable | Keyword-only search, because Groq is not our embedding backup |
| Daily cap reached, or all providers or the database down | Saved sample answers, clearly labelled as saved |
| Instructions hidden in a PDF or question | Passages are delimited as data, the model has no tools, and output is checked. This lowers the risk but cannot remove it |

## 4. Folder structure

```text
rag_chatbot/
├── backend/
│   ├── main.py              FastAPI entry point
│   ├── app/                 config, search, rerank, answer, citations, providers, limits, logs
│   ├── sql/schema.sql       tables and indexes
│   └── tests/               unit and integration
├── frontend/                Next.js app, components and tests
├── ingestion/               download, extract, chunk, embed, upload
├── evaluation/              questions, runner, metrics, results
├── data/                    manifest.json is committed; PDFs and caches are not
├── .github/workflows/       lint and tests
├── vercel.json  Makefile  .env.example  .gitignore
└── PLAN.md  README.md  LEARN.md  DEMO.md
```

Versions: Python 3.13, FastAPI 0.168, Next.js 16.5, React 19.3. All dependencies are pinned in lockfiles. TypeScript 7.1 is the newest; I will use the newest version that works with Next.js and its lint tools.

## 5. Milestones

Each ends with passing tests, a commit and a plain-language explanation.

| # | What gets built | Done when | Needed from you |
|---|---|---|---|
| 0 | Repo, tooling, CI, `.env.example` | Lint and an initial test pass on GitHub | GitHub account choice |
| 1 | Download, extraction, chunking | Page numbers and sample tables match the PDFs | Nothing |
| 2 | Embeddings and upload | Running it twice creates no duplicates, and an interrupted run resumes | Gemini key, Neon connection string |
| 3 | Dense, BM25, RRF, reranking | Integration tests pass on real Postgres | Nothing |
| 4 | Answers, citations, refusals, Groq backup | Bad citations and injection attempts are caught in tests | Groq key |
| 5 | Caps, timeouts, logs, saved answers | Each failure above is simulated in tests | Daily limits from AI Studio |
| 6 | Web UI | Works at phone and desktop widths in browser tests | A quick look |
| 7 | Evaluation | Results come from your verified questions | **Check 40 questions, answers and pages** |
| 8 | Deploy, daily health query, live testing | Live questions, citations, refusals and mobile all work | Possibly a Vercel approval |
| 9 | README, LEARN, DEMO | Setup works from a fresh clone | Final review |

`make ingest` will rebuild the whole search database with one command. It skips unchanged chunks and swaps a report's data in one transaction, so a failed run cannot leave it half-updated.

The daily health query runs from Vercel Cron, because GitHub disables scheduled workflows in public repos after 60 days without activity. Neon does not need it to stay alive, as far as its docs say, but it still catches breakage early.

## 6. Evaluation

40 questions: 32 answerable and 8 unanswerable. The file stays marked `unverified`, and the runner refuses to use a question until you approve it.

| Metric | Meaning |
|---|---|
| Hit rate@5 | Share of answerable questions with a correct page in the top 5 |
| MRR | How high the first correct page ranks |
| Answer correctness | Match with your verified answer: number checks first, then an LLM judge for wording |
| Citation accuracy | Share of citations whose page supports the claim |
| Refusal accuracy | Unanswerable questions refused, reported alongside answerable ones wrongly refused |

All three setups (dense only, hybrid, hybrid plus reranking) use the same questions and answer model. That is roughly 320 model calls, so the runner caches results and can continue the next day if a limit is reached. I will report the results even if reranking does not help.

With 40 questions, small differences may be chance. The README will say so and show raw counts. The LLM judge can also be wrong, so its decisions are saved for you to spot-check.

## 7. Main risks

| Risk | Plan |
|---|---|
| Free limits are lower than expected | Cache, spread work over days, lower the public cap |
| Tables extract badly | Check samples against the PDFs, and store tables as text with row and column labels |
| Free plans or models change | Model names live in config, and the README records the date checked |
| Public abuse of the app | Global and per-visitor daily caps, using a salted hash instead of storing IP addresses |
