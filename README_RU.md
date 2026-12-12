# RAG Knowledge Assistant

[![CI](https://github.com/kdromanovich/rag-knowledge-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/kdromanovich/rag-knowledge-assistant/actions/workflows/ci.yml)

Production-oriented reference backend RAG на **Python, FastAPI, PostgreSQL, pgvector, Redis и OpenAI**. Сервис принимает документы, разбивает их на фрагменты, строит embeddings, выполняет векторный поиск и отвечает только на основе найденного контекста со ссылками на источники.

## Что демонстрирует проект

- Python backend и FastAPI;
- SQLAlchemy 2 и PostgreSQL;
- векторный поиск через pgvector;
- OpenAI embeddings и Responses API;
- Redis-кеширование;
- API-key авторизацию;
- обработку PDF/TXT/Markdown;
- Docker Compose;
- unit + integration tests, Ruff и GitHub Actions.

## Архитектура

```mermaid
flowchart LR
    U[Клиент] --> API[FastAPI]
    API --> ING[Загрузка документов]
    ING --> CH[Chunking]
    CH --> EMB[Embeddings]
    EMB --> PG[(PostgreSQL + pgvector)]
    U --> Q[Вопрос]
    Q --> API
    API --> RET[Vector retrieval]
    RET --> PG
    RET --> LLM[OpenAI]
    LLM --> A[Ответ + ссылки S1/S2]
```

## Что реально проверяет CI

GitHub Actions поднимает PostgreSQL с pgvector и Redis. Integration-тест проходит через FastAPI: проверяет API-key, загрузку документа, запись embeddings в pgvector, vector retrieval, сборку grounded-ответа и повторный ответ из Redis cache. Вызовы OpenAI в CI заменены детерминированными test doubles, поэтому платный API-ключ для проверки не нужен.

## Запуск

```bash
cp .env.example .env
# Добавить OPENAI_API_KEY
docker compose up --build
```

Swagger: `http://localhost:8000/docs`.

## Основные endpoints

- `GET /health`
- `POST /v1/documents`
- `POST /v1/chat`

## Статус проекта

Это portfolio/reference implementation, а не заявление о customer production deployment. Для internet-facing production потребуются миграции, object storage, tenant/ACL isolation, background ingestion, tracing, secrets management и API gateway/WAF.

## Как проверить качество поиска

Команда `python -m app.evaluation` строит локальный JSON-отчёт для пяти вопросов и пяти документов. Общая инструкция конкурирует с отдельными правилами доставки и возврата. Для каждого вопроса виден первый релевантный источник. Hit@1 показывает долю попаданий на первом месте, Recall@2 — среднюю долю найденных целевых источников среди первых двух результатов, MRR@2 — средний обратный ранг первого попадания с нулём за промах. Векторы заданы по ключевым словам. Эти цифры характеризуют только тестовый набор и логику ранжирования.

Команда `pytest -q` требует отдельной чистой базы PostgreSQL с pgvector и Redis по примеру CI. Тест загружает документы через API, сверяет ID источников и дважды задаёт один вопрос. Прерванная загрузка сохраняет прежний кеш, успешная загрузка заставляет повторить поиск.

## Версия базы знаний

При старте создаётся и инициализируется таблица `corpus_revision`. Новая версия записывается в той же транзакции, что и фрагменты документа. Запрос читает версию один раз до обращения в Redis. Запоздалый ответ заполняет только свой раздел кеша. Старые ключи удаляются по TTL. Цена такого решения — одно короткое чтение PostgreSQL даже при попадании в кеш.

На время обновления остановите загрузку документов и переведите все экземпляры API на новую версию. При восстановлении базы из копии обновите токен до открытия доступа. Любое удаление, переиндексация или изменение документов в обход API также требует смены версии в той же транзакции. Решение рассчитано на общую базу знаний.
