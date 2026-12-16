# ADR 004 · Use one local MongoDB database for seven collections

**Implemented** · Local lab · Recorded 16 December 2026 · [Decision index](README.md)

## Context

One workstation must support search, persistent conversation state and an inspectable tool history.

## Decision

Use MongoDB Atlas Local with PyMongo and named Docker volumes. The four Python services access database `mara`. Group the seven collections by purpose.

| Purpose | Collections |
|---|---|
| Transcript and model context | `sessions`, `adk_events` |
| Profile and learned facts | `users`, `user_memory` |
| Knowledge | `products` |
| Workflow checkpoints | `agent_state` |
| Tool audit | `tool_invocations` |

Docker clients resolve `mongo:27017`. Mac clients use the [loopback connection](../../LOCAL.md#inspect-mongodb-on-this-mac). PostgreSQL separately holds LiteLLM records.

## Alternatives

A database per service permits stronger data ownership but needs separate operations and a mechanism to correlate evidence. An in-memory demo would lose evidence on restart.

## Consequences

The lab has a small operational footprint. Shared schemas and outages affect multiple services. The unauthenticated loopback mapping lets local processes change the sample data. Keep real customer information out of this environment.

## When to revisit

Introduce scoped identities, retention and explicit ownership before handling customer records. Split storage if services require independent recovery, scaling or release schedules.

## Evidence

[Mongo access](../../backend/app/common/mongo.py) · [Compose volumes and port mappings](../../compose.local.yaml) · [Component diagram](../mara-local-components.png)
