"""The four storage-backed ADK tools.

A faithful port of the Java ``tools`` package. Each tool writes an audit record
to ``tool_invocations`` stamped with the originating session id, which in this
distributed A2A topology arrives via the ``X-Session-Id`` header set by the
orchestrator and stashed in a contextvar (see ``services`` + ``common.context``).

Tools are plain **synchronous** functions so ADK runs them in a worker thread —
that keeps the synchronous database calls off the asyncio event loop. A parameter
annotated ``tool_context: ToolContext`` is injected by ADK and hidden from the LLM.
"""
from __future__ import annotations

import json
import time
from typing import Any

from google.adk.tools import ToolContext

from . import context
from .storage import db


# --- helpers ---------------------------------------------------------------
def _resolve_session_id(tool_context: ToolContext | None) -> str | None:
    """Session id for the audit log: header-propagated contextvar first, then
    fall back to the ADK invocation's session id if present."""
    sid = context.get_session_id()
    if sid:
        return sid
    try:
        if tool_context is not None and tool_context.session is not None:
            return tool_context.session.id
    except (AttributeError, RuntimeError):
        return None
    return None


def _dumps(value: Any) -> str:
    return json.dumps(value, default=str)


def _sanitize(doc: dict) -> dict:
    doc.pop("_id", None)
    return doc


def _audit(
    tool_context: ToolContext | None,
    agent_name: str,
    tool_name: str,
    args: dict,
    result: str,
    start: float,
    error: str | None,
) -> None:
    latency_ms = int((time.time() - start) * 1000)
    session_id = _resolve_session_id(tool_context)
    if session_id:
        db.log_tool_invocation(
            session_id, agent_name, tool_name, _dumps(args), result, latency_ms, error
        )


# --- ProductAgent tool -----------------------------------------------------
def search_products(
    query: str,
    max_price: float | None = None,
    size: str | None = None,
    waterproof: bool | None = None,
    eco_friendly: bool | None = None,
    category: str | None = None,
    tool_context: ToolContext = None,
) -> dict:
    """Search the product catalog using search terms and structured filters.

    Returns the most relevant products matching the query and filters.

    Args:
        query: Natural language search query for product discovery.
        max_price: Maximum price in USD (optional).
        size: Shoe size or clothing size (optional, e.g. '10' or 'M').
        waterproof: Filter for waterproof products (optional).
        eco_friendly: Filter for eco-friendly / sustainable products (optional).
        category: Product category slug (optional): rain_jackets, fleece_jackets,
            down_jackets, softshell_jackets, hiking_pants, trail_shorts, base_layers,
            hiking_boots, trail_shoes, approach_shoes, sandals, backpacks,
            trekking_poles, headlamps, socks, sleeping_bags, gloves_headwear.
    """
    start = time.time()
    args = {
        "query": query,
        "max_price": max_price,
        "size": size,
        "waterproof": waterproof,
        "eco_friendly": eco_friendly,
        "category": category,
    }
    error = None
    try:
        result = _dumps(db.search_products(query, max_price, size, waterproof, eco_friendly, category))
    except Exception as e:  # noqa: BLE001
        error = str(e)
        result = '{"error": "Product search failed"}'
    _audit(tool_context, "ProductAgent", "search_products", args, result, start, error)
    return {"result": result}


# --- ProfileAgent tools ----------------------------------------------------
def get_user_profile(user_id: str, tool_context: ToolContext = None) -> dict:
    """Retrieve a user's profile including their preferences, sizes, experience level, and favorite brands.

    Args:
        user_id: The user's unique identifier.
    """
    start = time.time()
    error = None
    try:
        user = db.get_user(user_id)
        if user is None:
            result = '{"error": "User not found"}'
        else:
            result = _dumps(_sanitize(user))
    except Exception as e:  # noqa: BLE001
        error = str(e)
        result = '{"error": "Failed to retrieve user profile"}'
    _audit(tool_context, "ProfileAgent", "get_user_profile", {"user_id": user_id}, result, start, error)
    return {"result": result}


def get_user_memory(user_id: str, tool_context: ToolContext = None) -> dict:
    """Retrieve long-term memory facts about a user — past preferences, purchase history hints, stated interests, and prior interaction context.

    Args:
        user_id: The user's unique identifier.
    """
    start = time.time()
    error = None
    try:
        memory = db.get_memory(user_id)
        if not memory:
            result = _dumps(
                {"user_id": user_id, "facts": [], "note": "No memory stored for this user yet"}
            )
        else:
            result = _dumps(_sanitize(memory))
    except Exception as e:  # noqa: BLE001
        error = str(e)
        result = '{"error": "Failed to retrieve user memory"}'
    _audit(tool_context, "ProfileAgent", "get_user_memory", {"user_id": user_id}, result, start, error)
    return {"result": result}


def update_user_memory(
    user_id: str, new_facts: list[str], tool_context: ToolContext = None
) -> dict:
    """Persist new facts about the user into long-term memory.

    Call this when you learn something meaningful: a new preference, size, brand
    interest, activity, or budget constraint.

    Args:
        user_id: The user's unique identifier.
        new_facts: List of concise fact strings to add to the user's long-term memory.
    """
    start = time.time()
    args = {"user_id": user_id, "new_facts": new_facts}
    error = None
    try:
        facts = [str(f) for f in (new_facts or [])]
        db.append_facts(user_id, facts)
        result = _dumps({"status": "ok", "user_id": user_id, "facts_added": len(facts)})
    except Exception as e:  # noqa: BLE001
        error = str(e)
        result = '{"error": "Failed to update user memory"}'
    _audit(tool_context, "ProfileAgent", "update_user_memory", args, result, start, error)
    return {"result": result}
