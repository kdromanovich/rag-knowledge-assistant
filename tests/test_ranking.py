from app.evaluation import CASES, DOCUMENTS, evaluate, fixture_vector, reference_rank


def test_reference_ranking():
    assert len({tuple(fixture_vector(text)) for text in DOCUMENTS.values()}) == len(DOCUMENTS)
    assert evaluate(reference_rank)["metrics"] == {"hit@1": 1.0, "recall@2": 1.0, "mrr@2": 1.0}


def test_metrics_detect_wrong_order_and_no_evidence():
    answers = {q: next(iter(expected)) for q, expected in CASES}
    late = evaluate(lambda q, k: ["distractor.txt", answers[q]])
    assert late["metrics"] == {"hit@1": 0.0, "recall@2": 1.0, "mrr@2": 0.5}
    missed = evaluate(lambda q, k: [])
    assert missed["metrics"] == {"hit@1": 0.0, "recall@2": 0.0, "mrr@2": 0.0}
