# Cuts every saved page into chunks, turns each chunk into an embedding,
# and stores them in ChromaDB with metadata (route, link, last-updated date).
# Run:  python -m src.build_index

import hashlib
import json
from functools import lru_cache
from pathlib import Path

import chromadb
from chromadb.utils import embedding_functions
from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.config import RAW_DIR

CHROMA_DIR = "data/chroma"
COLLECTION_NAME = "govuk_visa"
EMBED_MODEL = "all-MiniLM-L6-v2"   # small, free, runs on a laptop (beat bge-small in Week 2)
CHUNK_SIZE = 1000                  # characters per chunk (beat 500 in Week 2)
CHUNK_OVERLAP = 150                # characters shared between neighbouring chunks
FINGERPRINT_FILE = Path(CHROMA_DIR) / "built_from.txt"


@lru_cache(maxsize=1)
def get_collection():
    """Open (or create) the ChromaDB collection. Cached so the model loads only once."""
    client = chromadb.PersistentClient(path=CHROMA_DIR)
    embed_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name=EMBED_MODEL, normalize_embeddings=True
    )
    return client.get_or_create_collection(name=COLLECTION_NAME, embedding_function=embed_fn)


def get_splitter():
    return RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)


def chunk_page(page, splitter):
    ids, docs, metas = [], [], []
    for s_i, section in enumerate(page["sections"]):
        for c_i, chunk in enumerate(splitter.split_text(section["text"])):
            ids.append(f"{page['path']}#{s_i}-{c_i}")
            # Put the section title in front of the chunk, so the chunk "knows" its topic
            docs.append(f"{section['title']}\n\n{chunk}")
            metas.append({
                "page_path": page["path"],
                "route": page["route"],
                "page_title": page["title"],
                "section_title": section["title"],
                "url": section["url"],
                "updated": page.get("public_updated_at", "")[:10],
            })
    return ids, docs, metas


def index_page(collection, page, splitter):
    """Replace all chunks of one page. We reuse this for the weekly update check."""
    collection.delete(where={"page_path": page["path"]})
    ids, docs, metas = chunk_page(page, splitter)
    for start in range(0, len(ids), 200):  # add in batches
        collection.add(
            ids=ids[start:start + 200],
            documents=docs[start:start + 200],
            metadatas=metas[start:start + 200],
        )
    return len(ids)


def raw_fingerprint():
    """A short code that changes whenever the saved pages or the settings change."""
    h = hashlib.sha256(f"{EMBED_MODEL}|{CHUNK_SIZE}|{CHUNK_OVERLAP}".encode())
    for file in sorted(Path(RAW_DIR).glob("*.json")):
        page = json.loads(file.read_text(encoding="utf-8"))
        h.update(json.dumps([page["path"], page["route"], page["public_updated_at"], page["sections"]]).encode())
    return h.hexdigest()


def write_fingerprint():
    FINGERPRINT_FILE.parent.mkdir(parents=True, exist_ok=True)
    FINGERPRINT_FILE.write_text(raw_fingerprint())


def ensure_index():
    """Used by the app: rebuild only if the pages changed since the last build."""
    collection = get_collection()
    up_to_date = FINGERPRINT_FILE.exists() and FINGERPRINT_FILE.read_text() == raw_fingerprint()
    if not up_to_date or collection.count() == 0:
        main()
    return collection


def main():
    splitter = get_splitter()
    collection = get_collection()
    for file in sorted(Path(RAW_DIR).glob("*.json")):
        page = json.loads(file.read_text(encoding="utf-8"))
        n = index_page(collection, page, splitter)
        print(f"{page['path']}: {n} chunks")
    write_fingerprint()
    print(f"\nDone. The collection now holds {collection.count()} chunks.")


if __name__ == "__main__":
    main()