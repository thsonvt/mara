# ADR 009 · Keep technical exceptions out of shopper replies

**Implemented** · Local error handling · Recorded 16 December 2026 · [Decision index](README.md)

## Context

A gateway failure may carry provider errors and stack traces through the agent chain. The shopper needs a short recovery message. Operators need the failure reason.

## Decision

The shared ADK callback logs the exception and returns a friendly model response. FastAPI separately records failures raised by its runner. Catalog retrieval can fall back when its preferred search fails.

## Alternatives

Returning provider exceptions directly exposes implementation details. A typed failure result could retain a safe shopper message and an explicit machine-readable failure signal.

## Consequences

The callback can turn a model failure into ordinary text. In the recorded model outage, three failed Planner requests resulted in zero tools and a completed workflow. The frontend proxy is configured for 180 seconds and the A2A client for 600 seconds. These settings do not establish a single end-to-end deadline. In text-only mode the fallback path can repeat a failed text lookup.

## When to revisit

Before relying on completion metrics, test model outage, search outage and empty results separately. Preserve explicit failure status, bound retries by the remaining deadline and avoid replaying memory writes without deduplication. Those improvements are open.

## Evidence

[on_model_error](../../backend/app/common/errors.py) · [_run_planner and _finish_chat](../../backend/app/services/orchestrator.py) · [HTTP client](../../backend/app/common/a2a.py) · [Proxy](../../frontend/next.config.ts)
