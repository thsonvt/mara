# ADR 008 · Correlate model requests and tool calls by session

**Implemented** · Local observability · Recorded 16 December 2026 · [Decision index](README.md)

## Context

A single shopper message can involve several network calls and several model completions. A model may request multiple tools at once.

## Decision

Propagate `X-Session-Id` through the A2A HTTP client. ASGI middleware restores the request context for the tool audit and resets it afterward. Pass `litellm_session_id` to the gateway. Inspect `tool_invocations` for tool inputs, outputs and latency, `agent_state` for the latest workflow checkpoint and PostgreSQL for model requests.

## Alternatives

A single HTTP metric cannot distinguish a successful fallback message from successful inference. Per-turn IDs and distributed spans would also separate simultaneous turns but require propagation and storage changes.

## Consequences

In Alice’s 16 December turn the gateway recorded seven successful requests and MongoDB recorded three tools. The app’s tool count accumulates over a session. Its completed-state agent list is fixed in code. Neither field proves exactly which agents ran on one turn. Session IDs correlate records and confer no permissions.

## When to revisit

Add a turn ID and parent span when overlapping requests, retries or per-turn service targets matter. Verify two tools then one tool produce a session total of three. Minimize logged payloads before using customer data.

## Evidence

[A2A client](../../backend/app/common/a2a.py) · [Session middleware](../../backend/app/services/session_middleware.py) · [Gateway query](../../helpers/gateway_trace.sql) · [Trace API](../../backend/app/services/orchestrator.py)
