# MARA architecture decision records

**Why three services?** The project demonstrates real agent-to-agent calls. It uses three agent roles, four Python processes including the API, and one shared local language model. Keeping separate responsibilities is useful even if a future version runs them in a single process.

Start with [ADR 001](001-agent-services.md) beside the [component diagram](../mara-local-components.png). Follow [Alice’s request](../mara-alice-search.png) through [ADR 003](003-delegation.md) and [ADR 006](006-search.md). For a customer architecture review, read [ADR 014](014-comparison.md) before recommending a deployment.

## Decision register

| ADR | Question addressed | Status |
|---|---|---|
| [001](001-agent-services.md) | [Run three agents as separate A2A services](001-agent-services.md) | Implemented |
| [002](002-gateway.md) | [Give the browser one FastAPI entry point](002-gateway.md) | Implemented |
| [003](003-delegation.md) | [Keep Planner in control of both specialists](003-delegation.md) | Implemented |
| [004](004-mongo.md) | [Use one local MongoDB database for seven collections](004-mongo.md) | Implemented |
| [005](005-conversation.md) | [Separate session history from durable shopper memory](005-conversation.md) | Implemented |
| [006](006-search.md) | [Use local text search with structured catalog filters](006-search.md) | Implemented |
| [007](007-inference.md) | [Route local model calls through LiteLLM to Qwen](007-inference.md) | Implemented |
| [008](008-tracing.md) | [Correlate model requests and tool calls by session](008-tracing.md) | Implemented |
| [009](009-failures.md) | [Keep technical exceptions out of shopper replies](009-failures.md) | Implemented |
| [010](010-storefront.md) | [Show the advisor’s ordered shortlist in the storefront](010-storefront.md) | Implemented |
| [011](011-delivery.md) | [Build one backend image and configure four runtime roles](011-delivery.md) | Configured |
| [012](012-public-demo.md) | [Run the public storefront independently of the local lab](012-public-demo.md) | Implemented |
| [013](013-authorization.md) | [Bind requests and agent tools to a verified shopper](013-authorization.md) | Proposed |
| [014](014-comparison.md) | [Measure service boundaries separately from model calls](014-comparison.md) | Proposed |

## How to read these records

Recorded on 16 December 2026 from the working tree based on `e9182de`, including local changes. The checkout is shallow. The original project explicitly describes the A2A demonstration goal. The remaining rationale, alternatives and review criteria are a retrospective engineering assessment. Recording dates indicate when these notes were written.

- **Implemented** describes code present in the named scope. A code path alone does not establish a live deployment or production readiness.
- **Configured** covers deployment definitions. The local containers were inspected. The cluster was not accessed.
- **Proposed** covers a recommendation or experiment awaiting review. No implementation or benchmark result is implied.

## What you can verify locally

From the repository root, compare these two views.

```sh
curl -fsS http://127.0.0.1:3100/api/agents | python3 -m json.tool
```

```sh
docker compose -f docker-compose.yml -f compose.local.yaml ps
```

The first shows the URLs and tools the agents advertise. The second shows what Docker publishes to the Mac. A container’s exposed port metadata may differ from the Uvicorn listener. Use the [Compose commands](../../docker-compose.yml) and agent cards to resolve that difference. Discovery alone does not prove successful inference.

For a new decision, assign the next number and document context, choice, alternatives, consequences, evidence and a review trigger. If a decision changes, link a superseding record so the original reasoning remains available. See the [AWS ADR process](https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/adr-process.html).

[Architecture guide](../ARCHITECTURE.md) · [Mac setup](../../LOCAL.md) · [Learning sprint](../MARA_FDE_SPRINT.md)
