"""Small, auditable ranking fixture. No model credentials or database required."""

import json
import math
import re

DOCUMENTS = {
    "launch-plan.txt": "The launch plan starts with a controlled pilot.",
    "overview.txt": "Contact the orders team about shipping or refund requests.",
    "shipping.txt": "Shipping takes two business days.",
    "support.txt": "Reach support via the web portal.",
    "refund.txt": "A refund is available within fourteen days.",
}
# Expected sources by filename. The API test also checks the actual document ID.
CASES = [
    ("What is the refund window?", {"refund.txt"}),
    ("How long does shipping take?", {"shipping.txt"}),
    ("How can I reach support?", {"support.txt"}),
    ("What is the launch plan?", {"launch-plan.txt"}),
    ("Which team handles shipping and refund requests?", {"overview.txt"}),
]


def fixture_vector(text: str, dimension: int = 1536) -> list[float]:
    """Deterministic feature axes for ranking tests, with one out-of-vocabulary axis."""
    words = set(re.findall(r"[a-z]+", text.lower()))
    axes = [float(term in words) for term in ("launch", "shipping", "support", "refund")]
    axes.append(float(not any(axes)))
    if dimension < len(axes):
        raise ValueError("Fixture requires at least five dimensions")
    return axes + [0.0] * (dimension - len(axes))


def evaluate(rank, k: int = 2) -> dict:
    """Macro-average retrieval metrics over a callback returning ranked filenames."""
    if k < 1:
        raise ValueError("k must be positive")
    rows = []
    for question, expected in CASES:
        ranked = list(rank(question, k))[:k]
        first = next((i for i, name in enumerate(ranked, 1) if name in expected), None)
        rows.append({
            "question": question,
            "expected": sorted(expected),
            "ranked": ranked,
            "first_hit": first,
            "recall": len(expected.intersection(ranked)) / len(expected),
        })
    return {
        "metrics": {
            "hit@1": sum(r["first_hit"] == 1 for r in rows) / len(rows),
            f"recall@{k}": sum(r["recall"] for r in rows) / len(rows),
            f"mrr@{k}": sum(1 / r["first_hit"] for r in rows if r["first_hit"]) / len(rows),
        },
        "cases": rows,
    }


def reference_rank(question: str, k: int) -> list[str]:
    """Independent cosine ranking for validating the fixture before running pgvector."""
    q = fixture_vector(question)

    def cosine(name: str) -> float:
        d = fixture_vector(DOCUMENTS[name])
        dot = sum(a * b for a, b in zip(q, d, strict=True))
        return dot / (math.hypot(*q) * math.hypot(*d))

    return sorted(DOCUMENTS, key=cosine, reverse=True)[:k]


if __name__ == "__main__":
    print(json.dumps(evaluate(reference_rank), indent=2))
