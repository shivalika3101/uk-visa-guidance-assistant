# The full RAG pipeline: retrieve chunks -> build a prompt -> the LLM answers with citations.
# Uses Groq's free API. Test run:  python -m src.rag

import os
import re
from datetime import datetime
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from groq import Groq, RateLimitError

from src.retrieve import retrieve

load_dotenv()  # reads GROQ_API_KEY and LLM_MODEL from .env

MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")
TOP_K = 8
IDK = "I don't know"
BUSY_MSG = "The free AI service is busy right now. Please wait a minute and try again."
CHANGELOG = Path("data/changelog.csv")

# Words that suggest the user is asking about rule changes
CHANGE_WORDS = re.compile(
    r"\b(change|changed|changes|changing|update|updated|updates|new rules?|latest|recent|recently)\b",
    re.IGNORECASE,
)
ROUTE_WORDS = {"student": r"\bstudent", "graduate": r"\bgraduate", "skilled_worker": r"\bskilled"}

SYSTEM_PROMPT = """You are a UK visa guidance assistant for the Student, Graduate and Skilled Worker visas.

Rules:
- Answer ONLY from the numbered sources provided. Do not use any outside knowledge.
- After every fact, cite its source number in plain square brackets, like [1] or [2][3].
- Never use any other citation style: no 【】 brackets, no † symbols, no line numbers.
- If the sources do not contain the answer, reply exactly:
  "I don't know based on the GOV.UK pages I have. Please check GOV.UK or a regulated immigration adviser."
  Do not guess.
- For eligibility questions (can I / am I allowed / can my family), never answer just "yes".
  State every condition or restriction the sources give, for example "Only if ...".
- Only give numbers, dates, durations and amounts that appear in the sources. Never work out or guess a number.
- If a rule changes on a certain date, say which rule applies from which date.
- Some sources may be entries from a log of GOV.UK updates. Use them for questions about
  what changed and when, and always give the date of each change.
- Keep it short and clear: 2-6 sentences or a short bullet list.
- You give general information, not legal advice."""

_client = None


def get_api_key():
    """Find the Groq key: .env / environment locally, Streamlit secrets when deployed."""
    key = os.getenv("GROQ_API_KEY")
    secret_names = []
    problem = ""
    if not key:
        try:
            import streamlit as st

            secret_names = list(st.secrets.keys())  # names only, never values
            key = st.secrets.get("GROQ_API_KEY")
        except Exception as error:
            # Only the error type, so no secret text can leak into the message
            problem = f" Reading Streamlit secrets failed ({type(error).__name__})."
            key = None
    if not key:
        raise RuntimeError(
            "No GROQ_API_KEY found in environment variables or Streamlit secrets. "
            f"Secret names the app can see: {secret_names or 'none'}.{problem}"
        )
    return key


def get_client():
    """Create the Groq client once and reuse it."""
    global _client
    if _client is None:
        _client = Groq(api_key=get_api_key())
    return _client


def nice_date(iso_date):
    """'2026-08-03' -> '03 Aug 2026'"""
    try:
        return datetime.strptime(str(iso_date)[:10], "%Y-%m-%d").strftime("%d %b %Y")
    except ValueError:
        return str(iso_date)


def is_change_question(question):
    return bool(CHANGE_WORDS.search(question))


def guess_route(question, route):
    """Use the selected route, or guess it from words in the question."""
    if route:
        return route
    for name, pattern in ROUTE_WORDS.items():
        if re.search(pattern, question, re.IGNORECASE):
            return name
    return None


def changelog_sources(question, route=None, limit=10):
    """Turn the newest change log entries into extra 'sources' for change questions."""
    if not CHANGELOG.exists():
        return []
    log = pd.read_csv(CHANGELOG).fillna("")
    r = guess_route(question, route)
    if r:
        log = log[log["route"].isin([r, "general"])]
    log = log.sort_values("date", ascending=False).head(limit)
    return [
        {
            "section_title": f"Change log: {row.page_title}",
            "url": row.url,
            "updated": row.date,
            "text": f"On {row.date}, GOV.UK updated '{row.page_title}': {row.note}",
        }
        for row in log.itertuples()
    ]


def format_sources(sources):
    """Number each source so the model can cite it as [1], [2], ..."""
    blocks = []
    for i, s in enumerate(sources, start=1):
        blocks.append(
            f"[{i}] {s['section_title']}\nURL: {s['url']}\nLast updated: {s['updated']}\n\n{s['text']}"
        )
    return "\n\n---\n\n".join(blocks)

def clean_citations(answer):
    """Turn model-specific citations like 【2†L1-L4】 or [2†L1] into plain [2]."""
    answer = re.sub(r"【\s*(\d+)[^】]*】", r"[\1]", answer)
    answer = re.sub(r"\[(\d+)†[^\]]*\]", r"[\1]", answer)
    return answer

def ask_llm(question, sources):
    user_message = f"Sources:\n\n{format_sources(sources)}\n\nQuestion: {question}"
    try:
        response = get_client().chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            temperature=0,  # same question -> same answer, which helps evaluation
        )
    except RateLimitError:
        return BUSY_MSG
    return clean_citations((response.choices[0].message.content or "").strip())


def cited_sources(answer, sources):
    """Find which [numbers] the model used and return those sources (no duplicate links)."""
    numbers = sorted({int(n) for n in re.findall(r"\[(\d+)\]", answer)})
    cited, seen_urls = [], set()
    for n in numbers:
        if 1 <= n <= len(sources) and sources[n - 1]["url"] not in seen_urls:
            s = sources[n - 1]
            seen_urls.add(s["url"])
            cited.append({"n": n, "title": s["section_title"], "url": s["url"], "updated": s["updated"]})
    return cited


def answer_question(question, k=TOP_K, route=None):
    hits = retrieve(question, k=k, route=route)
    pool = hits + (changelog_sources(question, route) if is_change_question(question) else [])
    answer = ask_llm(question, pool)
    no_sources = answer.startswith(IDK) or answer == BUSY_MSG
    sources = [] if no_sources else cited_sources(answer, pool)
    freshness = max((s["updated"] for s in sources), default="")
    return {"question": question, "answer": answer, "sources": sources, "hits": hits, "freshness": freshness}


if __name__ == "__main__":
    test_questions = [
        "How many hours can I work during term time on a Student visa?",
        "How long does the Graduate visa last?",
        "Can I bring my pet dog to the UK on a Student visa?",  # trick question
    ]
    for q in test_questions:
        result = answer_question(q)
        print("\n" + "=" * 80 + f"\nQ: {q}\n\n{result['answer']}\n\nSources:")
        for s in result["sources"]:
            print(f"  [{s['n']}] {s['title']} - {s['url']} (updated {nice_date(s['updated'])})")