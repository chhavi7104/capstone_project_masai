"""Policy search: hand-written cosine similarity over mock embeddings of the advisories."""
import math

from advisories import ADVISORIES
from mock_llm import mock_embed


def cosine_similarity(a, b):
    """Dot product divided by the product of the magnitudes; 0.0 if either magnitude is 0."""
    dot = sum(x * y for x, y in zip(a, b))
    mag_a = math.sqrt(sum(x * x for x in a))
    mag_b = math.sqrt(sum(y * y for y in b))
    if mag_a == 0 or mag_b == 0:
        return 0.0
    return dot / (mag_a * mag_b)


_ADVISORY_VECTORS = [
    (adv, mock_embed(adv["title"] + " " + adv["text"])) for adv in ADVISORIES
]


def search_advisories(query, top_k=3):
    query_vector = mock_embed(query)
    hits = [
        {"id": adv["id"], "title": adv["title"],
         "score": round(cosine_similarity(query_vector, vector), 4)}
        for adv, vector in _ADVISORY_VECTORS
    ]
    hits.sort(key=lambda h: (-h["score"], h["id"]))
    return hits[:top_k]
