# ADR 007 · Route local model calls through LiteLLM to Qwen

**Implemented** · Mac and Docker · Recorded 16 December 2026 · [Decision index](README.md)

## Context

Three agents need tool-capable inference and attribution by role, with a local model running outside Docker.

## Decision

ADK’s LiteLLM adapter calls the private proxy. Separate role keys identify Planner, Profile and Product. The proxy resolves `mara-qwen` to llama.cpp on the Mac. Its PostgreSQL database records model requests. The model service is started separately from Compose.

## Alternatives

Direct llama.cpp clients reduce dependencies but remove centralized role-based request logs. A hosted model changes data handling, cost and availability.

## Consequences

Routing and accounting are centralized. All roles share a model endpoint and depend on the gateway. The local proxy stores payloads. Treat it as a synthetic-data lab. An agent card can be reachable while the model is down.

## When to revisit

Check the host model separately from agent discovery. Change provider or capacity only after comparing tool accuracy, cost, latency and data constraints on the same tasks.

## Evidence

[Model factory](../../backend/app/common/model.py) · [Gateway mapping](../../litellm.yaml) · [Local runtime](../../LOCAL.md)
