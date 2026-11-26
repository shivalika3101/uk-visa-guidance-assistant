# Runs every test question through the chatbot and measures how well it does.
#   Run the bot:         python -m eval.run_eval --tag v1
#   Retrieval only:      python -m eval.run_eval --tag v1 --retrieval-only
#   Score after marking: python -m eval.run_eval --score eval/results_v1.csv

import argparse
import time
from pathlib import Path

import pandas as pd

from src.rag import BUSY_MSG, IDK, TOP_K, answer_question
from src.retrieve import retrieve

QUESTIONS = Path("eval/questions.csv")


def retrieval_hit(expected_pages, hits, top_n=3):
    """True if any expected page appears in the top 3 retrieved chunks."""
    expected = {p.strip() for p in str(expected_pages).split("|") if p.strip()}
    found = {h["page_path"] for h in hits[:top_n]}
    return bool(expected & found)


def run(tag, k, sleep, retrieval_only):
    questions = pd.read_csv(QUESTIONS).fillna("")
    rows = []
    for q in questions.itertuples():
        print(f"[{q.id}] {q.question}")
        if retrieval_only:
            hits, answer, sources = retrieve(q.question, k=k), "", []
        else:
            for _ in range(3):  # retry if the free API is rate limited
                result = answer_question(q.question, k=k)
                if result["answer"] != BUSY_MSG:
                    break
                print("   rate limited - waiting 60 seconds")
                time.sleep(60)
            hits, answer, sources = result["hits"], result["answer"], result["sources"]
            time.sleep(sleep)  # stay under the free rate limit
        rows.append({
            "id": q.id,
            "category": q.category,
            "question": q.question,
            "expected_answer": q.expected_answer,
            "expected_page": q.expected_page,
            "retrieved_top3": " | ".join(h["page_path"] for h in hits[:3]),
            "retrieval_hit": "" if q.category == "trick" else retrieval_hit(q.expected_page, hits),
            "answer": answer,
            "cited_urls": " | ".join(s["url"] for s in sources),
            "refused": answer.startswith(IDK),
            "answer_mark": "",   # YOU fill in: correct / partial / wrong
            "citation_ok": "",   # YOU fill in: yes / no
        })
    out = Path(f"eval/results_{tag}.csv")
    pd.DataFrame(rows).to_csv(out, index=False, encoding="utf-8-sig")  # utf-8-sig opens nicely in Excel
    print(f"\nSaved {out}\n")
    summarise(out)


def share(series, value):
    """Fraction of rows equal to value (e.g. 'true' or 'yes')."""
    return series.astype(str).str.strip().str.lower().eq(value).mean()


def summarise(path):
    df = pd.read_csv(path, dtype=str).fillna("")
    answerable = df[df["category"] != "trick"]
    trick = df[df["category"] == "trick"]
    print(f"Results for {path}")
    print(f"  Retrieval accuracy (top 3):       {share(answerable['retrieval_hit'], 'true'):.0%}")
    if len(trick) and df["answer"].astype(str).str.strip().ne("").any():
        print(f"  Refusal on trick questions:       {share(trick['refused'], 'true'):.0%}")

    marked = answerable[answerable["answer_mark"].astype(str).str.strip() != ""]
    if len(marked):
        points = marked["answer_mark"].str.strip().str.lower().map({"correct": 1, "partial": 0.5, "wrong": 0})
        print(f"  Answer accuracy:                  {points.mean():.0%}  ({len(marked)} marked)")
        change = marked[marked["category"] == "change"]
        if len(change):
            print(f"  Current rule on change questions: {share(change['answer_mark'], 'correct'):.0%}")

    cited = df[df["citation_ok"].astype(str).str.strip() != ""]
    if len(cited):
        print(f"  Citation accuracy:                {share(cited['citation_ok'], 'yes'):.0%}  ({len(cited)} marked)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default="v1", help="name for this run, e.g. v1 or chunk500")
    parser.add_argument("--k", type=int, default=TOP_K, help="number of chunks to retrieve")
    parser.add_argument("--sleep", type=float, default=10, help="seconds to wait between questions")
    parser.add_argument("--retrieval-only", action="store_true", help="skip the LLM, test search only")
    parser.add_argument("--score", help="path to a results CSV you have marked")
    args = parser.parse_args()
    if args.score:
        summarise(Path(args.score))
    else:
        run(args.tag, args.k, args.sleep, args.retrieval_only)