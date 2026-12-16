# ADR 003 · Keep Planner in control of both specialists

**Implemented** · Local ADK workflow · Recorded 16 December 2026 · [Decision index](README.md)

## Context

The same size can mean a durable shopper preference or a temporary filter for a gift. Profile manages personal facts. Product searches merchandise.

## Decision

The Planner prompt asks for Profile first, Product second and a further Profile call when there is something worth saving. Planner chooses calls using the model. Profile returns a summary to Planner. Planner sends Product a separate natural-language request over A2A. Product has only the search tool. Planner writes the final reply.

In Alice’s observed turn the request to Product was “waterproof rain jacket size M under $160”. The full shopper profile was not included in that request.

## Alternatives

A Profile-to-Product chain would make Profile responsible for routing shopping questions. A fixed Python workflow could guarantee call order where flexibility is unnecessary.

## Consequences

One agent owns the response. Serial model calls add cost and delay. An instruction to refresh memory is a behavioral expectation, not an enforced execution order. Separate tool lists also do not establish database access control.

## When to revisit

Test a gift, a price comparison and a preference correction. If all follow the same predictable steps, consider explicit code for those steps.

## Evidence

[Planner](../../backend/app/agents/planner_agent.py) · [Profile](../../backend/app/agents/profile_agent.py) · [Product](../../backend/app/agents/product_agent.py) · [Observed sequence](../mara-alice-search.png)
