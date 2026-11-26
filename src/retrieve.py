# Finds the chunks closest in meaning to a question.
# Test run:  python -m src.retrieve

from src.build_index import get_collection


def retrieve(question, k=5, route=None):
    """Return the k closest chunks. route can be 'student', 'graduate', 'skilled_worker' or None."""
    collection = get_collection()
    where = {"route": route} if route else None
    result = collection.query(query_texts=[question], n_results=k, where=where)
    hits = []
    for doc, meta, dist in zip(result["documents"][0], result["metadatas"][0], result["distances"][0]):
        hits.append({"text": doc, "distance": round(dist, 3), **meta})
    return hits


if __name__ == "__main__":
    test_questions = [
        "How many hours can I work during term time on a Student visa?",
        "Can I switch from a Student visa to a Graduate visa?",
        "How long does the Graduate visa last?",
        "What is the minimum salary for a Skilled Worker visa?",
        "How do I check if an employer is a licensed sponsor?",
    ]
    for q in test_questions:
        print("\n" + "=" * 80 + f"\nQ: {q}")
        for hit in retrieve(q, k=3):
            print(f"  [{hit['distance']}] {hit['section_title']}")
            print(f"      {hit['url']}  (updated {hit['updated']})")
            print(f"      {hit['text'][:150].replace(chr(10), ' ')}...")