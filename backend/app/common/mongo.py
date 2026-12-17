"""MongoDB access layer — the shared agentic data plane.

A faithful port of the Java ``mongodb`` package (MongoCollections + the three
repositories). Field names and document shapes are kept identical so existing
seeded data, the frontend, and the trace endpoint continue to work unchanged.

Uses the synchronous PyMongo driver; callers that touch these from async code
run them via ``def`` route handlers / sync ADK tools so Starlette/ADK offload
them to a worker thread rather than blocking the event loop.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from pymongo import ASCENDING, MongoClient

from . import config

log = logging.getLogger(__name__)

# --- Collection + index names (was MongoCollections.java) ---
PRODUCTS = "products"
USERS = "users"
USER_MEMORY = "user_memory"
SESSIONS = "sessions"
AGENT_STATE = "agent_state"
TOOL_INVOCATIONS = "tool_invocations"

VECTOR_INDEX_NAME = "product_vector_index"
SEARCH_INDEX_NAME = "product_text_index"

_client: MongoClient | None = None


def get_client() -> MongoClient:
    global _client
    if _client is None:
        _client = MongoClient(config.MONGODB_URI)
    return _client


def get_db():
    return get_client()[config.MONGODB_DATABASE]


def col(name: str):
    return get_db()[name]


def _now() -> datetime:
    return datetime.now(UTC)


# --- sessions (was SessionRepository) ---
def init_session(session_id: str, user_id: str, model: str | None = None) -> dict:
    sessions = col(SESSIONS)
    session = sessions.find_one({"session_id": session_id}, {"user_id": 1, "model": 1})
    if session is None:
        session = {
            "session_id": session_id,
            "user_id": user_id,
            "model": model,
            "messages": [],
            "created_at": _now(),
            "updated_at": _now(),
        }
        sessions.insert_one(session)
    return session


def append_message(session_id: str, role: str, content: str) -> None:
    col(SESSIONS).update_one(
        {"session_id": session_id},
        {
            "$push": {"messages": {"role": role, "content": content, "timestamp": _now()}},
            "$set": {"updated_at": _now()},
        },
    )


def find_session(session_id: str) -> dict | None:
    return col(SESSIONS).find_one({"session_id": session_id})


# --- agent_state (was AgentStateRepository) ---
def create_agent_state(session_id: str, workflow_type: str) -> None:
    # Upsert keyed by session_id: the frontend reuses a sessionId across turns, so
    # inserting unconditionally would create duplicate agent_state docs (and make
    # find_agent_state return an arbitrary one). Reset the state fields instead;
    # preserve created_at and clear any stale error from a prior failed turn.
    now = _now()
    col(AGENT_STATE).update_one(
        {"session_id": session_id},
        {
            "$set": {
                "workflow_type": workflow_type,
                "status": "running",
                "current_step": "initializing",
                "context": {},
                "updated_at": now,
            },
            "$setOnInsert": {"created_at": now},
            "$unset": {"error": ""},
        },
        upsert=True,
    )


def update_step(session_id: str, step: str) -> None:
    col(AGENT_STATE).update_one(
        {"session_id": session_id},
        {"$set": {"current_step": step, "updated_at": _now()}},
    )


def complete_agent_state(session_id: str, context: dict[str, Any]) -> None:
    col(AGENT_STATE).update_one(
        {"session_id": session_id},
        {
            "$set": {
                "status": "completed",
                "current_step": "done",
                "context": context,
                "updated_at": _now(),
            }
        },
    )


def fail_agent_state(session_id: str, error_message: str) -> None:
    col(AGENT_STATE).update_one(
        {"session_id": session_id},
        {"$set": {"status": "failed", "error": error_message, "updated_at": _now()}},
    )


def find_agent_state(session_id: str) -> dict | None:
    return col(AGENT_STATE).find_one({"session_id": session_id})


# --- tool_invocations (was ToolInvocationRepository) ---
def log_tool_invocation(
    session_id: str,
    agent_name: str,
    tool_name: str,
    input_json: str,
    output: str,
    latency_ms: int,
    error: str | None = None,
) -> None:
    doc = {
        "session_id": session_id,
        "agent_name": agent_name,
        "tool_name": tool_name,
        "input": input_json,
        "output": output,
        "latency_ms": latency_ms,
        "timestamp": _now(),
    }
    if error is not None:
        doc["error"] = error
    col(TOOL_INVOCATIONS).insert_one(doc)


def find_tool_invocations(session_id: str) -> list[dict]:
    return list(
        col(TOOL_INVOCATIONS)
        .find({"session_id": session_id})
        .sort("timestamp", ASCENDING)
    )


def _build_filters(
    max_price: float | None,
    size: str | None,
    waterproof: bool | None,
    eco_friendly: bool | None,
    category: str | None,
) -> list[dict]:
    filters: list[dict] = []
    if max_price is not None:
        filters.append({"price": {"$lte": max_price}})
    if size is not None:
        filters.append({"size_options": size})
    if waterproof is True:
        filters.append({"attributes.waterproof": True})
    if eco_friendly is True:
        filters.append({"attributes.eco_friendly": True})
    if category is not None:
        filters.append({"category": category.strip(' ,“”"')})
    return filters


def _execute(pipeline: list[dict]) -> list[dict]:
    results = list(col(PRODUCTS).aggregate(pipeline))
    for doc in results:
        doc.pop("_id", None)
    return results


def _vector_search(
    query, max_price, size, waterproof, eco_friendly, category, rerank: bool = True
) -> list[dict]:
    if config.TEXT_ONLY:
        return _text_search(query, max_price, size, waterproof, eco_friendly, category)
    pre_filters = _build_filters(max_price, size, waterproof, eco_friendly, category)
    vector_stage: dict = {
        "index": VECTOR_INDEX_NAME,
        "path": "search_text",
        "query": query,
        # Asymmetric retrieval: embed the query with a lighter/cheaper model than
        # the corpus. Valid because Voyage 4 models share one embedding space.
        "model": config.VOYAGE_QUERY_MODEL,
        "numCandidates": 200,
        # When reranking, pull a candidate pool; the reranker then narrows to 5.
        "limit": config.RERANK_CANDIDATES if rerank else 5,
    }
    if pre_filters:
        vector_stage["filter"] = {"$and": pre_filters}

    pipeline: list[dict] = [
        {"$vectorSearch": vector_stage},
        {"$addFields": {"vectorScore": {"$meta": "vectorSearchScore"}}},
    ]
    if rerank:
        # Native reranking ($rerank): reorder the candidates in-pipeline with a
        # Voyage reranker — no external API call, no round-trip.
        pipeline += [
            {
                "$rerank": {
                    "model": config.RERANK_MODEL,
                    "query": {"text": query},
                    "path": ["name", "description", "brand"],
                    "numDocsToRerank": config.RERANK_CANDIDATES,
                }
            },
            {"$addFields": {"rerankScore": {"$meta": "score"}}},
        ]
    pipeline += [
        {"$limit": 5},
        {"$project": {"_id": 0, "search_text": 0}},
    ]
    return _execute(pipeline)


def _text_search(query, max_price, size, waterproof, eco_friendly, category) -> list[dict]:
    filters = _build_filters(max_price, size, waterproof, eco_friendly, category)
    pipeline: list[dict] = [
        {
            "$search": {
                "index": SEARCH_INDEX_NAME,
                "compound": {
                    "should": [
                        {"text": {"query": query, "path": ["name", "description", "brand"]}}
                    ]
                },
            }
        }
    ]
    if filters:
        pipeline.append({"$match": {"$and": filters}})
    pipeline.append({"$limit": 5})
    pipeline.append({"$project": {"_id": 0, "search_text": 0}})
    return _execute(pipeline)


def search_products(query, max_price, size, waterproof, eco_friendly, category):
    # Preferred path: asymmetric vector search + native reranking. Degrade
    # gracefully so the demo stays alive if native reranking isn't enabled
    # (Preview) or the index hasn't been migrated to the Voyage 4 models.
    try:
        return _vector_search(
            query, max_price, size, waterproof, eco_friendly, category, rerank=True
        )
    except Exception as rerank_err:  # noqa: BLE001
        log.warning("Vector+rerank failed (%s); retrying vector-only", rerank_err)
        try:
            return _vector_search(
                query, max_price, size, waterproof, eco_friendly, category, rerank=False
            )
        except Exception as vec_err:  # noqa: BLE001
            log.warning("Vector search failed (%s); falling back to text search", vec_err)
            return _text_search(query, max_price, size, waterproof, eco_friendly, category)


def catalog(rain_only=False):
    query = {"category": "rain_jackets", "attributes.waterproof": True} if rain_only else {}
    fields = {key: 1 for key in (
        "name", "brand", "category", "price", "description", "size_options",
        "rating", "reviews_count", "attributes.eco_friendly", "attributes.waterproof",
    )}
    return list(col(PRODUCTS).find(query, {"_id": 0, **fields}).sort("name", 1))


def sample_products():
    return list(col(PRODUCTS).find().limit(3))


def get_user(user_id):
    return col(USERS).find_one({"_id": user_id})


def get_memory(user_id):
    return col(USER_MEMORY).find_one({"user_id": user_id})


def reset_memory(user_id):
    col(USER_MEMORY).delete_one({"user_id": user_id})


def append_facts(user_id, facts):
    col(USER_MEMORY).update_one(
        {"user_id": user_id},
        {
            "$push": {"facts": {"$each": facts}},
            "$set": {"updated_at": _now()},
        },
        upsert=True,
    )


def trace_events(app_name, user_id, session_id):
    return list(col("adk_events").find(
        {"app_name": app_name, "user_id": user_id, "session_id": session_id}
    ).sort("timestamp", ASCENDING))


def list_sessions(user_id):
    for doc in col(SESSIONS).find({"user_id": user_id}).sort("updated_at", -1).limit(20):
        messages = doc.get("messages") or []
        doc["message_count"] = len(messages)
        doc["preview"] = next((m.get("content") for m in messages if m.get("role") == "user"), "")
        yield doc


def star_session(session_id, starred):
    col(SESSIONS).update_one({"session_id": session_id}, {"$set": {"starred": starred}})
