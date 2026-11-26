# Downloads each GOV.UK page from the Content API and saves clean text,
# the "last updated" date and the change history to data/raw/.
# Run from the project folder:  python -m src.fetch


import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from src.config import PAGES, API_URL, RAW_DIR, SITE_URL

HEADERS ={"User-Agent" : "uk-visa-assistant (student RAG project)"}

def get_json(path):
    """Ask the GOV.UK Content API for one page and return its JSON"""

    response = requests.get(API_URL +path, headers = HEADERS, timeout = 30)

    response.raise_for_status() #stops with error if page is missing

    return response.json()


def html_to_text(html):
    """Turn HTML into clean text, one line per paragraph or heading"""

    soup = BeautifulSoup(html or "", "html.parser")
    lines = [line.strip() for line in 
             soup.get_text("\n").splitlines()]
    return "\n".join(line for line in lines if line)



def body_html(details):
    """Most pages keep their HTML in details ['body]."""
    body = details.get("body")
    if isinstance(body, str):
        return body
    if isinstance(body, list):
        for item in body:
            if item.get("content_type") == "text/html":
                return item.get("content", "")

    return "" 



def get_sections(data):
    """Split a page into sections, each with its own title, link and text."""

    details = data.get("details", {})
    base_path = data.get("base_path")

    sections = []

    #1. "Guide" pages (like / student-visa) have several parts, each with its own URL

    for i, part in enumerate(details.get("parts", [])):
        url = SITE_URL + base_path if i == 0 else f"{SITE_URL}{base_path}/{part['slug']}"
        sections.append({
            "title":f"{data['title']}:{part['title']}",
            "url": url,
            "text": html_to_text(part.get("body", "")),
        })


    #2. Most other pages have one main body

    html = body_html(details)
    if html:
        sections.append({"title": data["title"],"url":SITE_URL + base_path, "text": html_to_text(html)})


    #3. "Publication" pages keep the real content in html attachments, so fetch those too
    for att in details.get("attachments", []):
        if att.get("attachment_type") != "html" or not att.get("url"):
            continue
        att_path = att["url"].replace(SITE_URL, "")
        try:
            att_data = get_json(att_path)
        except requests.RequestException as error:
            print(f"   could not fetch attachment {att_path}: {error}")
            continue
        sections.append({
            "title": att.get("title") or att_data.get("title", ""),
            "url": SITE_URL + att_path,
            "text": html_to_text(body_html(att_data.get("details", {}))),
        })
        time.sleep(0.2)  # being polite to GOV.UK's servers

    # Drop near-empty sections
    return [s for s in sections if len(s["text"]) > 50]
          
    
def get_change_history(data, keep=20):
    """The newest change notes, newest first."""
    history = data.get("details", {}).get("change_history", [])
    history = sorted(history, key=lambda c: c.get("public_timestamp", ""), reverse=True)
    return [{"date": c.get("public_timestamp", "")[:10], "note": c.get("note", "").strip()}
            for c in history[:keep]]


def file_name(path):
    """/student-visa -> student-visa.json, /guidance/a/b -> guidance__a__b.json"""
    return path.strip("/").replace("/", "__") + ".json"


def fetch_page(path, route):
    data = get_json(path)
    if data.get("schema_name") == "redirect":
        print(f"   {path} is a redirect, skipping")
        return None
    return {
        "path": path,
        "route": route,
        "title": data.get("title", ""),
        "url": SITE_URL + data["base_path"],
        "public_updated_at": data.get("public_updated_at", ""),
        "change_history": get_change_history(data),
        "sections": get_sections(data),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }


def save_page(page):
    out_dir = Path(RAW_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / file_name(page["path"])
    out_file.write_text(json.dumps(page, indent=2, ensure_ascii=False), encoding="utf-8")



def main():
    for path, route in PAGES:
        print(f"Fetching {path}")
        try:
            page = fetch_page(path, route)
        except requests.RequestException as error:
            print(f" FAILED:{error}")
            continue
        if page:
            save_page(page)
            words = sum(len(s["text"].split()) for s in page["sections"])
            print(f"  saved {len(page['sections'])}sections,{words} words" f"last updated{page['public_updated_at'][:10]}")

            time.sleep(0.3)  # being polite to GOV.UK's servers

if __name__ == "__main__":
    main()