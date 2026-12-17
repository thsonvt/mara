"""Orchestrator service — the frontend-facing REST API (port 8080).

Preserves the exact HTTP contract the Next.js frontend depends on
(``/api/chat``, ``/api/trace``, ``/api/agents``, ``/api/profile``, ``/api/sessions``).

The chat workflow is a faithful port of the Java ``WorkflowOrchestrator``: it does
the MongoDB bookkeeping (sessions, agent_state) and then delegates to the Planner
— but now the Planner is reached over **A2A** (RemoteA2aAgent), not in-process.
Every hop from here on is a real network A2A call:

    orchestrator --A2A--> planner --A2A--> {profile, product}

Run: ``uvicorn app.services.orchestrator:app --host 0.0.0.0 --port 8080``
"""
from __future__ import annotations

import asyncio
import json
import re
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

import anyio
from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from google.adk.agents.remote_a2a_agent import (
    AGENT_CARD_WELL_KNOWN_PATH,
    RemoteA2aAgent,
)
from google.adk.runners import Runner
from google.genai import types
from pydantic import BaseModel, Field
from pymongo import DESCENDING

from ..common import config, context, mongo
from ..common.a2a import make_session_forwarding_client
from ..common.session_service import ADK_EVENTS, MongoSessionService

APP_NAME = "retail-advisor"

# --- The orchestrator is an A2A client of the Planner ----------------------
_httpx_client = make_session_forwarding_client()
_remote_planner = RemoteA2aAgent(
    name="PlannerAgent",
    description="Retail advisor orchestrator agent.",
    agent_card=f"{config.PLANNER_AGENT_URL}{AGENT_CARD_WELL_KNOWN_PATH}",
    httpx_client=_httpx_client,
    use_legacy=False,
)
_session_service = MongoSessionService()
_runner = Runner(
    app_name=APP_NAME,
    agent=_remote_planner,
    session_service=_session_service,
    # The Mongo session service has no session document — a session exists once
    # it has events — so the Runner must create it on the first turn.
    auto_create_session=True,
)


async def _run_planner(input_text: str, user_id: str, session_id: str) -> str:
    """Run the remote Planner via A2A and return its final synthesized text.

    One ADK session per conversation, keyed by the same ``session_id`` we persist
    in MongoDB. The Runner creates it on first use (``auto_create_session``) and
    reuses it thereafter, which is what makes the chat continuous: the Planner
    keeps its own session, addressed by the A2A ``context_id`` that we replay from
    the previous turn's events — so the model sees the whole conversation, not
    just the latest message. (A fresh session per turn would drop that
    ``context_id`` and the Planner would start over every time.)

    RemoteA2aAgent can report failures through the event error or the A2A
    task status. Raise here so the caller records a failed turn.
    """
    final: str | None = None
    last_error: str | None = None
    async for event in _runner.run_async(
        user_id=user_id,
        session_id=session_id,
        new_message=types.Content(role="user", parts=[types.Part(text=input_text)]),
    ):
        if event.error_message:
            last_error = event.error_message
            continue
        # ADK can put exception text in a failed task's final message.
        match event.custom_metadata:
            case {"a2a:response": {"status": {"state": "TASK_STATE_FAILED"}}}:
                raise RuntimeError("Remote planner task failed.")
        if event.is_final_response() and event.content and event.content.parts:
            text = event.content.parts[0].text
            if text and text.strip():
                final = text.strip()
    if final is None:
        raise RuntimeError(last_error or "Planner returned no final response.")
    return final


# --- API models (mirror the Java records / frontend TS interfaces) ---------
class ChatRequest(BaseModel):
    userId: str = Field(..., max_length=50, pattern=r"^[a-zA-Z0-9_-]+$")
    message: str = Field(..., min_length=1, max_length=2000)
    sessionId: str | None = Field(default=None, pattern=r"^[0-9a-fA-F-]{36}$")
    model: str | None = None


class ChatResponse(BaseModel):
    reply: str
    sessionId: str
    toolCallCount: int
    recommendedNames: list[str]


# --- helpers ---------------------------------------------------------------
def _clean(doc: dict | None) -> dict:
    if not doc:
        return {}
    out = dict(doc)
    out.pop("_id", None)
    return out


def _iso(value: Any) -> str:
    return value.isoformat() if isinstance(value, datetime) else ""


# --- app -------------------------------------------------------------------
@asynccontextmanager
async def _lifespan(_app: FastAPI):
    yield
    # Close the shared A2A client on shutdown to avoid leaking sockets.
    await _httpx_client.aclose()


app = FastAPI(title="Retail Advisor — A2A Orchestrator", lifespan=_lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/api/chat/models")
def chat_models() -> dict[str, str]:
    return config.BEDROCK_MODELS if config.BEDROCK_ENABLED else {}


def _begin_chat(session_id: str, req: ChatRequest) -> None:
    if req.model is not None and req.model not in chat_models():
        raise HTTPException(400, "This model is unavailable. Start a new chat.")
    session = mongo.init_session(session_id, req.userId, req.model)
    if session["user_id"] != req.userId or session.get("model") != req.model:
        raise HTTPException(409, "Start a new chat to change shopper or model.")
    mongo.append_message(session_id, "user", req.message)
    mongo.create_agent_state(session_id, "product_advisor")
    mongo.update_step(session_id, "planning")


def _recommended_names(reply: str, calls: list[dict]) -> list[str]:
    """Keep catalog names from search results in first-mention order, including follow-ups."""
    def normalized(value: str) -> str:
        return re.sub(r"[\W_]+", " ", value.casefold()).strip()

    def phrase(value: str) -> str:
        return r"\b" + value.replace(" ", r"\W+") + r"\b"

    text = reply.casefold().replace("_", " ")
    verified = {}
    brands = {}
    prices = {}
    for call in calls:
        if call.get("tool_name") != "search_products" or call.get("error"):
            continue
        try:
            rows = json.loads(call["output"])
        except (KeyError, TypeError, ValueError):
            continue
        if not isinstance(rows, list):
            continue
        for row in rows:
            name = row.get("name") if isinstance(row, dict) else None
            if isinstance(name, str) and name:
                verified[name] = normalized(name)
                brand = row.get("brand")
                if isinstance(brand, str) and brand.strip():
                    brands[name] = normalized(brand)
                if type(row.get("price")) in (float, int):
                    prices[name] = row["price"]

    suffix = re.compile(
        r" (?:(?:(?:rain|down|fleece|softshell) )?jacket|hiking boot|approach shoe|"
        r"trail (?:running )?shoe|trekking poles|sleeping bag|backpack|daypack|headlamp)$"
    )
    positions = {}
    priced_mentions = {}
    for name, full in verified.items():
        if not full:
            continue
        pattern = phrase(full)
        short = suffix.sub("", full)
        brand = brands.get(name)
        # A short model can also prefix another variant from an earlier search.
        if (brand and short != full and short.startswith(brand + " ")
                and sum((other + " ").startswith(short + " ") for other in verified.values()) == 1):
            pattern += "|" + phrase(short) + r"(?=\s*(?:$|[^\w\s]|and\b|or\b|is\b))"
        if match := re.search(pattern, text):
            positions[name] = match.start()

        # Bundle summaries can omit words inside a model name. Require the
        # adjacent price and at least two model tokens in catalog order.
        if not brand or name not in prices or not full.startswith(brand + " "):
            continue
        priced = (phrase(brand.removeprefix("the ")) + r"((?:[ \t-]+\w+){2,8})"
                  r"\**[ \t]*(?:\(|[–—:-])?[ \t]*\$(\d{1,6}(?:\.\d\d)?)(?!\d|\.\d)")
        for mention in re.finditer(priced, text):
            words = normalized(mention[1])
            if float(mention[2]) != prices[name] or not suffix.sub("", " " + words):
                continue
            model = iter(full.removeprefix(brand).split())
            if all(word in model for word in words.split()):
                priced_mentions.setdefault(mention.start(), set()).add(name)
    for index, matches in priced_mentions.items():
        if len(matches) == 1:
            name, = matches
            positions[name] = min(index, positions.get(name, index))
    return sorted(positions, key=positions.__getitem__)


def _finish_chat(session_id: str, reply: str, failed: bool) -> ChatResponse:
    mongo.append_message(session_id, "assistant", reply)
    calls = mongo.find_tool_invocations(session_id)
    # Don't overwrite a "failed" agent_state with "completed" — the trace
    # endpoint must keep reporting the failure for this run.
    if not failed:
        mongo.complete_agent_state(
            session_id,
            {
                "tool_calls": len(calls),
                "agents_invoked": ["PlannerAgent", "ProductAgent", "ProfileAgent"],
            },
        )
    return ChatResponse(
        reply=reply, sessionId=session_id, toolCallCount=len(calls),
        recommendedNames=_recommended_names(reply, calls),
    )


@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    session_id = req.sessionId or str(uuid.uuid4())
    full_input = f"User ID: {req.userId}\nUser message: {req.message}"

    # The synchronous PyMongo bookkeeping runs in a worker thread so it never
    # blocks the asyncio event loop that drives the (awaited) A2A calls.
    await anyio.to_thread.run_sync(_begin_chat, session_id, req)

    # Stamp the session id so the A2A client forwards it downstream (X-Session-Id),
    # letting the specialist tools correlate their tool_invocations to this session.
    token = context.set_session_id(session_id)
    model_token = context.model_override.set(req.model)
    failed = False
    try:
        await anyio.to_thread.run_sync(mongo.update_step, session_id, "executing")
        reply = await _run_planner(full_input, req.userId, session_id)
        await anyio.to_thread.run_sync(mongo.update_step, session_id, "synthesizing")
    except Exception as e:  # noqa: BLE001
        await anyio.to_thread.run_sync(mongo.fail_agent_state, session_id, str(e))
        reply = "I'm sorry, I encountered an issue while processing your request. Please try again."
        failed = True
    finally:
        context.model_override.reset(model_token)
        context.reset_session_id(token)

    return await anyio.to_thread.run_sync(_finish_chat, session_id, reply, failed)


def _adk_event_view(doc: dict) -> dict:
    """Project a stored ADK event down to the fields worth showing in the UI."""
    data = doc.get("event_data") or {}
    parts = (data.get("content") or {}).get("parts") or []
    text = "\n".join(
        p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text")
    ).strip()
    return {
        "event_id": doc.get("event_id"),
        "author": data.get("author"),
        "timestamp": doc.get("timestamp"),
        "text": text,
    }


@app.get("/api/trace/{session_id}")
def get_trace(session_id: str) -> dict:
    # The model's own conversation, persisted by MongoSessionService in adk_events
    # (keyed by the same sessionId as the app transcript).
    adk_events = list(
        mongo.col(ADK_EVENTS)
        .find({"app_name": APP_NAME, "session_id": session_id})
        .sort("timestamp", 1)
    )
    session = _clean(mongo.find_session(session_id))
    calls = mongo.find_tool_invocations(session_id)
    messages = session.get("messages", [])
    last = messages[-1] if messages else {}
    return {
        "session": session,
        "recommendedNames": _recommended_names(last["content"], calls) if last.get("role") == "assistant" else [],
        "agentState": _clean(mongo.find_agent_state(session_id)),
        "toolInvocations": [_clean(t) for t in calls],
        "adkEvents": [_adk_event_view(e) for e in adk_events],
        # A small sample of the catalog, so the "knowledge" collection is visible.
        "products": [_clean(p) for p in mongo.col(mongo.PRODUCTS).find().limit(3)],
    }


async def _fetch_card(base_url: str) -> dict | None:
    try:
        resp = await _httpx_client.get(f"{base_url}{AGENT_CARD_WELL_KNOWN_PATH}", timeout=5.0)
        resp.raise_for_status()
        return resp.json()
    except Exception:  # noqa: BLE001 — a specialist may be starting up
        return None


@app.get("/api/agents")
async def list_agents() -> list[dict]:
    """A2A discovery: fetch each agent's real, spec-shaped card from its
    well-known endpoint (concurrently) and adapt it to the shape the frontend
    renders."""
    raw_cards = await asyncio.gather(
        *(
            _fetch_card(base_url)
            for base_url in (
                config.PLANNER_AGENT_URL,
                config.PROFILE_AGENT_URL,
                config.PRODUCT_AGENT_URL,
            )
        )
    )
    return [_adapt_card(card) for card in raw_cards if card is not None]


def _card_endpoint(card: dict) -> str:
    # a2a-sdk (protocol 0.3+) advertises the reachable endpoint via
    # supportedInterfaces; older/simple cards may use a top-level url.
    for iface in card.get("supportedInterfaces") or []:
        if iface.get("url"):
            return iface["url"]
    return card.get("url", "")


def _adapt_card(card: dict) -> dict:
    skills = [
        {
            "name": s.get("name", ""),
            "description": s.get("description", ""),
            "inputSchema": {},
            "outputDescription": "",
        }
        for s in (card.get("skills") or [])
        # Drop ADK's synthetic "model" skill; keep the real tool-backed skills.
        if s.get("name") and s.get("name") != "model"
    ]
    return {
        "name": card.get("name", ""),
        "description": card.get("description", ""),
        "version": card.get("version", ""),
        "endpoint": _card_endpoint(card),
        "skills": skills,
    }


def _catalog(query: dict) -> list[dict]:
    fields = {key: 1 for key in (
        "name", "brand", "category", "price", "description", "size_options",
        "rating", "reviews_count", "attributes.eco_friendly", "attributes.waterproof",
    )}
    return list(mongo.col(mongo.PRODUCTS).find(query, {"_id": 0, **fields}).sort("name", 1))


@app.get("/api/products")
def products() -> list[dict]:
    return _catalog({})


@app.get("/api/rain-jackets")
def rain_jackets() -> list[dict]:
    return _catalog({"category": "rain_jackets", "attributes.waterproof": True})


@app.get("/api/profile/{user_id}")
def get_profile(user_id: str) -> dict:
    user = mongo.col(mongo.USERS).find_one({"_id": user_id})
    memory = mongo.col(mongo.USER_MEMORY).find_one({"user_id": user_id})
    return {"user": _clean(user), "memory": _clean(memory)}


@app.delete("/api/profile/{user_id}/memory", status_code=204)
def reset_memory(user_id: str) -> Response:
    mongo.col(mongo.USER_MEMORY).delete_one({"user_id": user_id})
    return Response(status_code=204)


@app.get("/api/sessions/user/{user_id}")
def list_sessions(user_id: str) -> list[dict]:
    result: list[dict] = []
    cursor = (
        mongo.col(mongo.SESSIONS)
        .find({"user_id": user_id})
        .sort("updated_at", DESCENDING)
        .limit(20)
    )
    for doc in cursor:
        messages = doc.get("messages") or []
        preview = ""
        for msg in messages:
            if msg.get("role") == "user":
                content = msg.get("content") or ""
                preview = content[:120] + "…" if len(content) > 120 else content
                break
        result.append(
            {
                "sessionId": doc.get("session_id"),
                "preview": preview,
                "messageCount": len(messages),
                "createdAt": _iso(doc.get("created_at")),
                "updatedAt": _iso(doc.get("updated_at")),
                "starred": bool(doc.get("starred")),
            }
        )
    return result


@app.put("/api/sessions/{session_id}/star", status_code=204)
def star_session(session_id: str, starred: bool) -> Response:
    mongo.col(mongo.SESSIONS).update_one(
        {"session_id": session_id}, {"$set": {"starred": starred}}
    )
    return Response(status_code=204)
