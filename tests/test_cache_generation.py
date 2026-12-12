import asyncio
from types import SimpleNamespace

import app.api as api
from app.cache import cache_key
from app.schemas import ChatRequest


def test_cache_partitions():
    key = cache_key("policy", 2, revision="first")
    assert key == cache_key(" policy  ", 2, revision="first")
    assert key != cache_key("policy", 2, revision="second")
    assert key != cache_key("policy", 1, revision="first")


def test_late_response_cannot_overwrite_current_generation(monkeypatch):
    db = SimpleNamespace(revision="old")
    entries = {}

    async def revision(session):
        return session.revision

    async def read(key):
        return entries.get(key, {}).copy() or None

    async def write(key, data):
        entries[key] = data.copy()

    async def scenario():
        started = asyncio.Event()
        release = asyncio.Event()

        async def fake_chat(session, question, top_k):
            label = session.revision
            if label == "old":
                started.set()
                await release.wait()
            return label, []

        monkeypatch.setattr(api, "chat", fake_chat)
        question = ChatRequest(question="What is the refund window?")
        pending = asyncio.create_task(api.ask(question, db))
        await asyncio.wait_for(started.wait(), timeout=2)
        db.revision = "current"
        fresh = await api.ask(question, db)
        assert fresh.answer == "current" and not fresh.cached
        release.set()
        assert (await pending).answer == "old"
        cached = await api.ask(question, db)
        assert cached.answer == "current" and cached.cached
        assert len(entries) == 2

    monkeypatch.setattr(api, "read_corpus_revision", revision)
    monkeypatch.setattr(api, "get_cached", read)
    monkeypatch.setattr(api, "set_cached", write)
    asyncio.run(scenario())
