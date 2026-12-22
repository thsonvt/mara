# Multi-Agent Retail Advisor with Memory

**MARA v1.0.0** is an independent adaptation of [MongoDB Industry Solutions’ Multi-Agent Retail Advisor with Memory](https://github.com/mongodb-industry-solutions/multi-agent-retail-advisor-with-memory). It adds a local shopping demo, a Qwen setup and AWS deployment guides.

The code is available under the [MIT License](LICENSE). See [License and credits](#license-and-credits) for MongoDB’s copyright notice and the separate terms for photography.

**AWS migration** · [Aurora PostgreSQL, staging and production](environment/README.md) · [Learning plan](docs/AURORA_MIGRATION.md). [GitHub Actions CI and manual promotion](deploy/aws/DELIVERY.md) are separate. AWS delivery requires setup and approval.

Start with the [local Mac guide](LOCAL.md), [architecture](docs/ARCHITECTURE.md) and [decision records](docs/adr/README.md). This version runs Qwen through LiteLLM with Atlas Local text search. The upstream hosted configuration below describes another runtime. The inherited Drone and Helm files target the original infrastructure.

**Phase 1** · [Enable Amazon Bedrock for new chats](LOCAL.md#phase-1--amazon-bedrock). Choose Nova 2 Lite or Claude Haiku 4.5 while keeping the application and its databases on the Mac. New chats default to Qwen.

A retail product advisor multi-agent system demonstrating:

- **Google ADK** agent patterns (a Planner orchestrating specialist sub-agents)
- **A2A (Agent-to-Agent) protocol** — each agent is an independent service that publishes a spec-compliant AgentCard at `/.well-known/agent-card.json` and communicates over **JSON-RPC 2.0**. Every agent hop is a real network call, not an in-process function call.
- **MongoDB as the agentic data plane** — product catalog, user profiles, long-term memory, session history, orchestration state, and tool audit log all live in MongoDB Atlas

The LLM is provider-agnostic via LiteLLM — swap `LLM_MODEL` (e.g. `claude-sonnet-4-5`, or a prefixed `openai/gpt-4o`) to change.

→ **[Setup instructions](docs/SETUP.md)** · **[Demo flow](docs/DEMO.md)** · **[Architecture decisions](docs/adr/README.md)**

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.13 |
| Agent framework | Google ADK 2.5 (Python) |
| Agent-to-agent | A2A protocol via `a2a-sdk` (JSON-RPC 2.0 over HTTP) |
| API layer | FastAPI (orchestrator) · Starlette/uvicorn (A2A servers) |
| LLM | Anthropic (Claude) via LiteLLM |
| Embeddings | Atlas Auto-Embeddings — Voyage 4 asymmetric (`voyage-4-large` docs / `voyage-4-lite` queries) + native `$rerank` (`rerank-2.5`) |
| Database | MongoDB Atlas (Vector Search + full-text Search) |
| Frontend | Next.js 16 · React 18 · TypeScript · Tailwind CSS 4 |

---

## How It Works

### Real A2A: every agent is an independent service

There are **four backend services**, each an independent A2A agent (except the orchestrator, which is the A2A client / REST gateway):

| Service | Port | Role |
|---|---|---|
| `orchestrator` | 8080 | Frontend-facing REST API (`/api/*`) + MongoDB bookkeeping. Calls the Planner over A2A. |
| `planner-agent-service` | 8081 | **PlannerAgent** — the orchestration agent, exposed as an A2A entrypoint. Fans out to the specialists over A2A. |
| `profile-agent-service` | 9091 | **ProfileAgent** — user profile + long-term memory. |
| `product-agent-service` | 9092 | **ProductAgent** — catalog search (vector + text). |

Each agent publishes a spec-shaped AgentCard at `http://<host>:<port>/.well-known/agent-card.json` and accepts A2A `message/send` calls over JSON-RPC 2.0. The Planner **discovers** the specialists from their well-known cards (ADK's `RemoteA2aAgent` + `A2ACardResolver`) and calls them as remote tools — a genuine network hop between opaque agents.

Because the Planner is itself an A2A service, **any A2A-compatible orchestrator can discover and call it** — the claim is now backed by a real, spec-compliant endpoint.

### Agents and delegation

The **PlannerAgent** receives the user's message and decides — via the LLM — which specialists to call and in what order. Each specialist is exposed to the Planner as a remote tool, so the LLM drives delegation without hardcoded routing.

- **ProfileAgent** — fetches the user's stored preferences and long-term memory facts, and writes new facts back after the conversation.
- **ProductAgent** — runs a hybrid search against the catalog: Atlas Vector Search first (semantic similarity via Atlas Auto-Embeddings), with automatic fallback to Atlas full-text search if the vector query fails.

### Session correlation across services

Because tools now run in separate processes from the Planner, the originating chat `session_id` is propagated across every A2A hop via an `X-Session-Id` HTTP header. Each specialist stamps that id onto its `tool_invocations` audit records, so the Trace panel reconstructs the full cross-service execution from one session id.

### Conversation continuity (short-term memory)

A chat is more than one message at a time. The orchestrator reuses **one ADK session per conversation**, keyed by the same `sessionId` it stores in MongoDB, so the model sees the whole thread rather than just the latest message. `MongoSessionService` persists those events in the `adk_events` collection, so context survives restarts and is shared across replicas. (Long-term memory is a separate concern — see `user_memory` below.)

### MongoDB as the data and memory plane

MongoDB Atlas is not just the product database — it is the substrate the entire agent system runs on:

- **Vector Search** powers semantic product retrieval with pre-filter support (price, size, waterproof, category).
- **user_memory** gives agents persistent, updateable long-term memory per user — facts learned in one session survive to the next.
- **adk_events** persists the model's per-conversation context (short-term memory), so a follow-up lands in context and survives a restart.
- **agent_state** tracks the workflow lifecycle, making executions inspectable.
- **tool_invocations** is a full audit log of every tool call with inputs, outputs, and latency — written by whichever specialist service ran the tool, correlated by session id.

### Search: vector-first with text fallback

**Primary — Atlas Vector Search with Voyage 4 asymmetric embedding:** the query is passed as plain text to `$vectorSearch`; Atlas vectorizes server-side — no embedding API calls from the app. The catalog is embedded once with the flagship **`voyage-4-large`**, while each query is embedded with the ~6× cheaper **`voyage-4-lite`** via the stage's `model` override (valid because Voyage 4 models share one embedding space). Structured filters are pushed inside the `$vectorSearch` stage.

**Then — native reranking:** a `$rerank` stage reorders the vector-search candidates with a Voyage reranker (**`rerank-2.5`**) — entirely inside the aggregation pipeline, no external API — before returning the top matches. Each result carries both `vectorScore` and `rerankScore`.

**Fallback — Atlas full-text Search:** if vector search or reranking is unavailable (index not migrated, reranking Preview not enabled, tier too low), the tool degrades gracefully — vector-only, then `$search` across `name`, `description`, and `brand`. The Trace panel reveals which path was taken.

> Model names are env-configurable (`VOYAGE_DOC_MODEL`, `VOYAGE_QUERY_MODEL`, `RERANK_MODEL`). Native reranking needs an Atlas cluster on MongoDB 8.3+ with the **Native Reranking Preview** enabled in Project Settings; re-seed with `python helpers/seed.py --force` after changing the embedding model.

### The UI

The chat interface is split into two panels: a chat window (left) and a live debug panel (right) with **Agents** (live-discovered AgentCards), **Trace** (every tool invocation), and **MongoDB** (raw documents — including the persisted `adk_events`) tabs. The frontend is unchanged by the rewrite — it talks to the orchestrator over the same REST contract.

---

## Architecture

```
Frontend (Next.js :3000)
    │  POST /api/chat, GET /api/trace, GET /api/agents, ...
    ▼
orchestrator (:8080)  ── MongoDB bookkeeping (sessions, agent_state, adk_events)
    │  A2A: message/send  (X-Session-Id forwarded)
    ▼
planner-agent-service (:8081)   PlannerAgent
    │                        ├── A2A ──▶ profile-agent-service (:9091)  ProfileAgent
    │                        │             ├─ get_user_profile   → users
    │                        │             ├─ get_user_memory    → user_memory
    │                        │             └─ update_user_memory → user_memory
    │                        └── A2A ──▶ product-agent-service (:9092)  ProductAgent
    │                                      └─ search_products (Atlas Vector Search → text fallback) → products
    ▼
MongoDB Atlas  ── tool_invocations written by each specialist, keyed by session_id
```

**MongoDB collections used per request:**

| Collection | What goes in |
|---|---|
| `sessions` | Full conversation history (append per turn) |
| `adk_events` | The model's turn-by-turn conversation context, replayed to the LLM |
| `agent_state` | Workflow status: running → completed |
| `tool_invocations` | Every tool call: agent, tool, input, output, latency_ms |
| `user_memory` | Long-term facts learned about the user (upserted) |
| `products` | Catalog with `search_text` auto-embedded by Atlas (read-only at query time) |
| `users` | User profiles (read-only at query time) |

---

## Running

```bash
docker compose up -d          # builds + starts all 5 services
docker compose logs -f orchestrator
```

Then open http://localhost:3000. See **[docs/SETUP.md](docs/SETUP.md)** for environment configuration and one-time data seeding.

The A2A cards are curl-able directly:

```bash
curl http://localhost:8081/.well-known/agent-card.json   # planner
curl http://localhost:9091/.well-known/agent-card.json   # profile
curl http://localhost:9092/.well-known/agent-card.json   # product
```

---

## REST API (orchestrator, :8080)

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/chat` | Send a message: `{userId, message, sessionId?}` |
| `GET` | `/api/trace/{sessionId}` | Full trace: session + tool invocations + agent state |
| `GET` | `/api/agents` | Live A2A discovery — fetches each agent's real well-known card |
| `GET` | `/api/profile/{userId}` | User profile + memory |
| `DELETE` | `/api/profile/{userId}/memory` | Reset a user's long-term memory |
| `GET` | `/api/sessions/user/{userId}` | Recent sessions for a user |
| `PUT` | `/api/sessions/{sessionId}/star` | Star/unstar a session |

## License and credits

MongoDB published the [original MARA code under MIT](https://github.com/mongodb-industry-solutions/multi-agent-retail-advisor-with-memory/blob/eecf5681c50f2f461877415ba583264983841be6/LICENSE). This adaptation uses the same [MIT License](LICENSE).

- Copyright (c) 2026 MongoDB
- Copyright (c) 2026 thsonvt (original contributions and modifications)

When distributing copies or substantial portions of the software, include the [full license](LICENSE) with both copyright notices. See [NOTICE.md](NOTICE.md) for the upstream revisions and third-party materials.

### Photography

The forest banner is [*Pine forest in thick mist* by Alex Kulikov](https://unsplash.com/photos/pine-forest-in-thick-mist-GvvhfzaiEHg), used under the [Unsplash License](https://unsplash.com/license).

The table lists the sites where the storefront jacket photos were found. The [source log](frontend/public/gear/sources.txt) includes each image URL. The MIT License excludes these photos. Permission to redistribute the jacket photos remains unverified.

| Storefront photo | Source page |
|---|---|
| Cotopaxi Cielo | [Chalkr](https://chalkr.de/jacken/cotopaxi-cielo-rain-jacket-hardshelljacke.html) |
| Columbia Watertight II | [Valhalla Pure Outfitters](https://vpo.ca/products/watertight-ii-jacket-mens) |
| REI Co-op Rainier | [Men’s Journal](https://www.mensjournal.com/shopping/rei-co-op-rainier-rain-jacket-sale) |
| Patagonia Torrentshell 3L | [Consortium](https://www.consortium.co.uk/patagonia-torrentshell-3l-jacket-current-blue-85240-cubl-146734.html) |
| Marmot PreCip Eco | [MODIVO](https://modivo.pl/p/marmot-kurtka-przeciwdeszczowa-precip-eco-41500-zielony-regular-fit-0000300616017) |
| The North Face Venture 2 | [ANA Mall](https://anamall.ana.co.jp/shop/g/g0265-nf0a2vd3-584250/) · [Image hosted by Modern Blue](https://www.modern-blue.com/cabinet/img563/nf0a2vd355.jpg) |
| Outdoor Research Helium | [Backcountry](https://www.backcountry.com/outdoor-research-helium-jacket-mens) |
| Arc’teryx Beta LT | [COEF](https://coef.nl/arc-teryx-beta-lt-jacket-blauw-00005716) |
| Salomon Bonatti | [The Tribe Concept](https://thetribeconcept.com/products/bonatti-salomon-wp-jacket-surf-the-web) |
| Arc’teryx Zeta SL | [Boardparadise](https://www.boardparadise.com/shop-by-brand/arcteryx/activewear/arcteryx-zeta-sl-jacket-mens-yukon/) |
