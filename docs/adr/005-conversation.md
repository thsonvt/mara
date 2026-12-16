# ADR 005 · Separate session history from durable shopper memory

**Implemented** · Local ADK workflow · Recorded 16 December 2026 · [Decision index](README.md)

## Context

“Which of those is cheapest?” depends on the previous turn. “I prefer recycled fabrics” may be useful across future conversations.

## Decision

Keep a display transcript in `sessions`. Persist ADK events through `MongoSessionService` so remote context can be recovered. The app uses its own session ID and remote agents use A2A context IDs. Profile reads `users` and `user_memory` and can append learned facts under a shopper ID.

## Alternatives

Replaying only the chat bubbles is simpler but discards structured agent events. Copying every message into long-term memory can turn temporary needs into permanent facts.

## Consequences

These records support different readers and lifetimes. A message can exist in several stores. Memory writes use an append operation, so replay can create duplicates. Resetting learned memory does not erase transcripts, events or gateway logs.

## When to revisit

Test resuming after restart, a gift request and a repeated memory update. Define retention and correction behavior and how ambiguous facts get confirmed before using real data.

## Evidence

[MongoSessionService and build_a2a_runner](../../backend/app/common/session_service.py) · [Memory tools](../../backend/app/common/tools.py) · [Session APIs](../../backend/app/services/orchestrator.py)
