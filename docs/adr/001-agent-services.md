# ADR 001 · Run three agents as separate A2A services

**Implemented** · Local and cluster design · Recorded 16 December 2026 · [Decision index](README.md)

## Context

MARA teaches how one agent discovers and delegates work to another over a real network. A shopper could get a recommendation from a single Python process. The [project overview](../../README.md) and [server entry point](../../backend/app/services/planner_server.py) explicitly identify remote interoperability as a goal.

## Decision

Run Planner, Profile and Product as separate HTTP services. Each service exposes an Agent Card. Planner wraps each remote specialist in an ADK `AgentTool`. The tools and instructions define the role. The process boundary makes the remote call observable and lets another compatible caller reuse the service.

| Role | Local Docker address | Responsibility |
|---|---|---|
| FastAPI | `orchestrator:8080` | Validate the request, manage sessions and call Planner |
| Planner | `planner-agent-service:8081` | Decide which specialist to call and write the answer |
| Profile | `profile-agent-service:9091` | Read preferences and manage durable facts |
| Product | `product-agent-service:9092` | Translate shopping needs into catalog searches |

A **port** identifies a listener at a network address. Two servers sharing the same host address normally need different ports. Separate containers have their own addresses and can reuse a port. MARA’s [cluster settings](../../environment/production-planner.yaml) show that all three can listen on 8080 and advertise port 80 through distinct service names. Changing a port alone leaves the agent architecture intact.

## Alternatives

One process can host three ADK agents. That retains specialist prompts and removes remote discovery and HTTP hops. One advisor with profile and search functions also removes specialist reasoning steps. These are two different simplifications. Neither demonstrates the current remote protocol end to end.

## Consequences

Separate processes allow targeted restarts and scaling. They add network failures, timeouts, version compatibility and trace correlation. Shared Python code, one MongoDB database, one local inference server and a coordinated pipeline limit autonomy. A shared gateway outage can still stop every agent. Describe this as a distributed multi-agent demo with microservice-style boundaries.

**Example.** If Product becomes a search API used by several storefronts, independent deployment may be valuable. If the model queue dominates latency, adding Product replicas alone may simply lengthen that queue.

## When to revisit

Keep this topology while teaching A2A. For a new retail product, begin with the smallest design that passes the shopping tests. Require evidence of reuse, separate release schedules, isolated permissions or different scaling needs before adding network boundaries. Use [ADR 014](014-comparison.md) to test costs.

## Evidence

[Agent definitions](../../backend/app/agents/planner_agent.py) · [Local services](../../docker-compose.yml) · [Docker networking](https://docs.docker.com/compose/how-tos/networking/) · [Microsoft on service autonomy and operational cost](https://learn.microsoft.com/en-us/azure/architecture/guide/architecture-styles/microservices)
