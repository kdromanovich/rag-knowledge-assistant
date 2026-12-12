from fastapi.testclient import TestClient

import app.service as rag_service
from app.main import app
from app.evaluation import CASES, DOCUMENTS, evaluate, fixture_vector


async def fake_embed_texts(texts: list[str]) -> list[list[float]]:
    return [fixture_vector(t, rag_service.settings.embedding_dim) for t in texts]


async def fake_answer_with_context(question: str, context: str) -> str:
    assert question
    assert "S1" in context
    return "The answer is grounded in the indexed document [S1]."


def test_rag_api_round_trip_with_postgres_pgvector_and_redis(monkeypatch):
    monkeypatch.setattr(rag_service, "embed_texts", fake_embed_texts)
    monkeypatch.setattr(rag_service, "answer_with_context", fake_answer_with_context)

    headers = {"x-api-key": "test-key"}
    document_text = DOCUMENTS["launch-plan.txt"]

    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["database"] == "ok"
        assert health.json()["redis"] == "ok"

        unauthorized = client.post(
            "/v1/chat",
            json={"question": "What is the launch plan?"},
        )
        assert unauthorized.status_code in {401, 403}

        ingest = client.post(
            "/v1/documents",
            headers=headers,
            files={"file": ("launch-plan.txt", document_text.encode(), "text/plain")},
        )
        assert ingest.status_code == 200, ingest.text
        ingest_body = ingest.json()
        assert ingest_body["filename"] == "launch-plan.txt"
        assert ingest_body["chunks_created"] >= 1

        first = client.post(
            "/v1/chat",
            headers=headers,
            json={"question": "What is the launch plan?", "top_k": 3},
        )
        assert first.status_code == 200, first.text
        first_body = first.json()
        assert first_body["cached"] is False
        assert first_body["sources"]
        assert first_body["sources"][0]["filename"] == "launch-plan.txt"
        assert "[S1]" in first_body["answer"]

        second = client.post(
            "/v1/chat",
            headers=headers,
            json={"question": "What is the launch plan?", "top_k": 3},
        )
        assert second.status_code == 200
        assert second.json()["cached"] is True

        ids = {"launch-plan.txt": ingest_body["document_id"]}

        def upload(name):
            response = client.post(
                "/v1/documents", headers=headers,
                files={"file": (name, DOCUMENTS[name].encode(), "text/plain")},
            )
            assert response.status_code == 200, response.text
            ids[name] = response.json()["document_id"]

        def query(question, k=2):
            response = client.post(
                "/v1/chat", headers=headers, json={"question": question, "top_k": k}
            )
            assert response.status_code == 200, response.text
            return response.json()

        for name in ("overview.txt", "shipping.txt", "support.txt"):
            upload(name)

        question = CASES[0][0]
        assert query(question)["sources"][0]["document_id"] == ids["overview.txt"]
        assert query(question)["cached"] is True

        # Abort after executing the revision upsert. PostgreSQL must roll back both writes.
        advance = rag_service.advance_corpus_revision

        async def interrupt(session):
            await advance(session)
            raise RuntimeError("Interrupted before commit")

        with monkeypatch.context() as patch:
            patch.setattr(rag_service, "advance_corpus_revision", interrupt)
            aborted = client.post(
                "/v1/documents", headers=headers,
                files={"file": ("aborted.txt", b"refund", "text/plain")},
            )
            assert aborted.status_code == 503
        assert query(question)["cached"] is True

        upload("refund.txt")
        fresh = query(question)
        assert fresh["cached"] is False
        assert fresh["sources"][0]["document_id"] == ids["refund.txt"]
        assert query(question)["cached"] is True

        def rank(question, k):
            sources = query(question, k)["sources"]
            assert len(sources) == k
            for i, source in enumerate(sources, 1):
                assert source["source_id"] == f"S{i}"
                assert source["document_id"] == ids[source["filename"]]
            return [source["filename"] for source in sources]

        report = evaluate(rank)
        assert report["metrics"] == {"hit@1": 1.0, "recall@2": 1.0, "mrr@2": 1.0}, report
