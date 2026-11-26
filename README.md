# UK Visa Guidance Assistant (RAG)

A chatbot that answers questions about the UK Student, Graduate and Skilled Worker visas using only official GOV.UK pages. Every answer comes with numbered citations, a "last updated" date, and an honest "I don't know" when the pages don't cover the question.

**Live demo:** https://uk-visa-guide.streamlit.app

> Note: this is information only, not legal advice. Always check the linked GOV.UK page or speak to a regulated immigration adviser before making decisions.

---

## Why I built this

UK visa rules are spread across dozens of GOV.UK guides, Immigration Rules appendices and policy papers, and they change several times a year. General-purpose chatbots often answer from outdated training data with no sources. This project answers only from current official pages, shows where each fact came from and how fresh it is, and keeps track of what changed and when.

## Features

- **Grounded answers with citations** - every fact is tagged [1], [2] etc. and linked to the exact GOV.UK section
- **Freshness dates** - each source shows when GOV.UK last updated it
- **Refuses instead of guessing** - out-of-scope questions get "I don't know", not a made-up answer
- **Eligibility safety rule** - "Can I...?" questions must list the conditions, never just "yes"
- **Change tracker** - a script compares the pages with the saved copies and logs GOV.UK change notes into a timeline (Updates page)
- **Smart re-indexing** - only changed pages are re-embedded, and the app rebuilds its index only when the data has changed
- **Visa filter** - search all visas, or only Student, Graduate or Skilled Worker

## How it works

```
GOV.UK Content API
    |   src/fetch.py        download 24 pages -> clean text, sections, change history
    v
data/raw/*.json
    |   src/build_index.py  split into 1,000-character chunks -> embed (all-MiniLM-L6-v2)
    v
ChromaDB (1,813 chunks, each with page, section, link, visa route and date)
    |   src/retrieve.py     find the 8 most similar chunks for the question
    v
src/rag.py                  numbered sources + strict rules -> Groq LLM (gpt-oss-120b)
    |                       (adds change log entries for "what changed" questions)
    v
app.py (Streamlit)          answer, cited sources, freshness date, Updates page

src/check_updates.py        re-fetch -> compare -> re-index changed pages -> data/changelog.csv
```

## Tech stack

| Part | Tool |
|---|---|
| Data source | GOV.UK Content API (24 pages: guides, Immigration Rules appendices, publications) |
| Parsing | requests, BeautifulSoup |
| Chunking | langchain-text-splitters (1,000 characters, 150 overlap) |
| Embeddings | sentence-transformers, all-MiniLM-L6-v2 (runs locally, free) |
| Vector database | ChromaDB |
| LLM | Groq API, openai/gpt-oss-120b (free tier), temperature 0 |
| App | Streamlit |
| Evaluation | pandas, 40 hand-written test questions |

The whole project runs for free.

## Evaluation

I wrote 40 test questions, each with an expected answer and the GOV.UK page the answer should come from: 10 Student, 10 Graduate, 10 Skilled Worker, 5 out-of-scope "trick" questions and 5 "what changed" questions.

| Metric | What it measures |
|---|---|
| Retrieval accuracy | The expected page is in the top 3 retrieved chunks |
| Answer accuracy | Correct = 1, partial = 0.5, wrong = 0, compared with the expected answer |
| Citation accuracy | The cited sources actually support the answer |
| Trick refusal | Out-of-scope questions get "I don't know" |
| Change questions | "What changed / when" questions give the current rule and date |

### Results

| Metric | v1 baseline | v2 tuned | v3 + change log |
|---|---|---|---|
| Retrieval (top 3) | 89% | 89% | **89%** |
| Answer accuracy | 86% | 89% | **96%** |
| Citation accuracy | 88% | 97% | **100%** |
| Trick refusal | 100% | 100% | **100%** |
| Change questions | 60% | 60% | **100%** |

- **v1:** 1,000-character chunks, MiniLM, top 5 chunks
- **v2:** top 8 chunks, plus two prompt rules ("list every condition, never just yes" and "only give numbers that appear in the sources")
- **v3:** change log added as an extra source for "what changed" questions, plus a route label bug fix

### Tuning experiments

| Experiment | Retrieval | Kept? | What I learned |
|---|---|---|---|
| Chunk size 500 instead of 1,000 | 86% (vs 89%) | No | Smaller chunks split rules away from their headings and lost context |
| Embedding model bge-small-en-v1.5 | 80% (vs 89%) | No | A model that scores better on benchmarks isn't automatically better on your own data |
| Top 8 chunks instead of 5 | - | Yes | The key dependants rule was ranked 6th, so with top 5 the LLM never saw it |
| Stricter prompt rules | - | Yes | Fixed an answer that said "yes, you can bring your family" without the conditions |

To run it yourself:

```bash
python -m eval.run_eval --tag v3                            # run all 40 questions
python -m eval.run_eval --score eval/results_v3_marked.csv  # score a marked file
```

## Challenges and what I learned

- **Prompt rules can't fix missing context.** The dependants answer listed the wrong conditions until retrieval returned the right chunk. Retrieval comes first.
- **Wording matters for retrieval.** "partner and children" (GOV.UK's own words) finds the right section, but "family (dependants)" finds unrelated pages.
- **Labels fail silently.** One page was labelled "student-visa" instead of "student", so the Student filter skipped the main Student visa page. The evaluation didn't catch it because it searches all visas.
- **Models have their own habits.** The LLM used its own citation style (like 【2†L1-L4】), which broke the source list. I fixed it with a stricter prompt and a regex clean-up.
- **"What changed?" questions need their own data.** Using only the page text, the bot gave a 2018 date for the latest change. Adding a dated change log raised change-question accuracy from 60% to 100%.
- **GOV.UK changes often.** On its first run, the change tracker found 5 pages edited in just 3 days.

## Limitations

- Only covers 24 pages and 3 visa routes.
- Student visa fee (question 6): retrieval misses the fees section, so the bot says "I don't know". It's a safe failure, but still a miss.
- Skilled Worker length of stay (question 25): it applies the 4-year limit too widely (it only applies to some lower-salary cases).
- Retrieval works best when the question uses wording close to GOV.UK's.
- Answers were marked by hand on a small set of questions, so the scores are a guide, not a guarantee.
- The free LLM tier has rate limits, so under heavy use the app asks people to wait a minute.

## Project structure

```
app.py                  Streamlit app (Chat and Updates pages)
src/config.py           list of GOV.UK pages and their visa route
src/fetch.py            downloads pages from the GOV.UK Content API
src/build_index.py      chunks, embeds and stores them in ChromaDB
src/retrieve.py         similarity search with an optional visa filter
src/rag.py              prompt, LLM call, citations, change log sources
src/check_updates.py    change tracker
eval/questions.csv      40 test questions with expected answers
eval/run_eval.py        runs and scores the evaluation
eval/results_*.csv      results for each version
data/raw/               saved GOV.UK pages (JSON)
data/changelog.csv      timeline of GOV.UK changes
```

## Run it locally

```bash
git clone https://github.com/shivalika3101/uk-visa-guidance-assistant.git
cd uk-visa-guidance-assistant
python -m venv .venv
.venv\Scripts\activate          # Windows (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
```

1. Copy `.env.example` to `.env` and add your free Groq key from https://console.groq.com/keys
2. Build the index: `python -m src.build_index` (the pages are already saved in `data/raw`; run `python -m src.fetch` to download fresh copies)
3. Check for GOV.UK updates: `python -m src.check_updates`
4. Start the app: `streamlit run app.py`