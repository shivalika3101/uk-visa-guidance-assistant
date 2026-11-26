# Weekly check: re-downloads each page, re-indexes only the pages that changed,
# and adds new GOV.UK change notes to data/changelog.csv.
# Run locally:            python -m src.check_updates
# Run in GitHub Actions:  python -m src.check_updates --no-index

import argparse
import json
from datetime import date
from pathlib import Path

import pandas as pd

from src.build_index import get_collection, get_splitter, index_page, write_fingerprint
from src.config import PAGES, RAW_DIR
from src.fetch import fetch_page, file_name, save_page

CHANGELOG = Path("data/changelog.csv")
COLUMNS = ["date", "route", "page_title", "url", "note"]
NOISY = ("register-of-licensed-sponsors",)  # updated almost daily, would flood the log


def is_noisy(path):
    return any(word in path for word in NOISY)


def load_saved(path):
    file = Path(RAW_DIR) / file_name(path)
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else None


def has_changed(old, new):
    if old is None:
        return True
    return old["sections"] != new["sections"] or old["public_updated_at"] != new["public_updated_at"]


def new_notes(old, new):
    """Change notes in the new download that we have not seen before."""
    if is_noisy(new["path"]):
        return []
    seen = {(n["date"], n["note"]) for n in (old or {}).get("change_history", [])}
    return [n for n in new["change_history"] if (n["date"], n["note"]) not in seen]


def log_rows(page, notes):
    return [{"date": n["date"], "route": page["route"], "page_title": page["title"],
             "url": page["url"], "note": n["note"]} for n in notes]


def append_changelog(rows):
    new = pd.DataFrame(rows, columns=COLUMNS)
    log = pd.concat([pd.read_csv(CHANGELOG).fillna(""), new]) if CHANGELOG.exists() else new
    log = log.drop_duplicates(subset=["date", "url", "note"]).sort_values("date", ascending=False)
    log.to_csv(CHANGELOG, index=False)


def seed_changelog():
    """First run only: fill the log from the change history we already saved."""
    rows = []
    for file in Path(RAW_DIR).glob("*.json"):
        page = json.loads(file.read_text(encoding="utf-8"))
        if not is_noisy(page["path"]):
            rows += log_rows(page, page["change_history"])
    append_changelog(rows)
    print(f"Created {CHANGELOG} with {len(rows)} past changes")


def main(reindex=True):
    if not CHANGELOG.exists():
        seed_changelog()

    collection = get_collection() if reindex else None
    splitter = get_splitter()
    changed, rows = [], []

    for path, route in PAGES:
        old = load_saved(path)
        try:
            new = fetch_page(path, route)
        except Exception as error:
            print(f"FAILED {path}: {error}")
            continue
        if new is None:
            continue

        notes = new_notes(old, new)
        if has_changed(old, new):
            save_page(new)
            changed.append(path)
            if reindex:
                index_page(collection, new, splitter)
            # Guide pages change without publishing a note, so record that too
            if not notes and old is not None and not is_noisy(path):
                notes = [{"date": date.today().isoformat(),
                          "note": "Page content updated (no change note published)."}]
        rows += log_rows(new, notes)

    if rows:
        append_changelog(rows)
    if reindex and changed:
        write_fingerprint()

    print(f"\nChecked {len(PAGES)} pages. Changed: {len(changed)}. New change log entries: {len(rows)}.")
    for path in changed:
        print(f"  updated: {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-index", action="store_true", help="save files only, skip re-indexing")
    args = parser.parse_args()
    main(reindex=not args.no_index)