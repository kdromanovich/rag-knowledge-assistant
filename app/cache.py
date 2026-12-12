import hashlib
import json
import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.config import get_settings

settings = get_settings()
redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
logger = logging.getLogger(__name__)


def cache_key(question: str, top_k: int, *, revision: str) -> str:
    inputs = {
        "revision": revision,
        "question": question.strip(),
        "top_k": top_k,
        "chat": settings.openai_chat_model,
        "embedding": settings.openai_embedding_model,
    }
    raw = json.dumps(inputs, sort_keys=True).encode()
    return "rag:answer:v2:" + hashlib.sha256(raw).hexdigest()


async def get_cached(key: str) -> dict | None:
    try:
        value = await redis_client.get(key)
        return json.loads(value) if value else None
    except RedisError as exc:
        logger.warning("Redis cache read failed: %s", exc)
        return None


async def set_cached(key: str, payload: dict) -> None:
    try:
        await redis_client.set(key, json.dumps(payload), ex=settings.cache_ttl_seconds)
    except RedisError as exc:
        logger.warning("Redis cache write failed: %s", exc)
