# ADR 002 · Give the browser one FastAPI entry point

**Implemented** · Local and cluster design · Recorded 16 December 2026 · [Decision index](README.md)

## Context

The browser needs chat, catalog, history and trace data. It should not have to discover specialist addresses or store model credentials.

## Decision

Next.js proxies `/api/*` to FastAPI. Python validates `ChatRequest`, creates or reuses the session, records state, calls the ADK runner and returns the reply, session ID, tool count and ordered product names. Synchronous MongoDB bookkeeping runs in a worker thread on the async chat path.

## Alternatives

Calling the three agents from React would put workflow and retry decisions in every client. Having FastAPI select every tool directly would make the shopping sequence deterministic but remove the Planner exercise.

## Consequences

A stable API hides A2A details. FastAPI sits on every chat path and must handle long-running requests. The local proxy targets Docker DNS. The cluster frontend builds with a loopback target because the sidecar shares the pod.

## When to revisit

Review streaming or an asynchronous job endpoint if slow turns regularly exceed the request deadline. An additional endpoint requires cancellation and replay semantics.

## Evidence

[Next.js proxy](../../frontend/next.config.ts) · [chat, _begin_chat and _finish_chat](../../backend/app/services/orchestrator.py) · [Client contract](../../frontend/app/lib/api.ts)
