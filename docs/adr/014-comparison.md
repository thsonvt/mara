# ADR 014 · Measure service boundaries separately from model calls

**Proposed** · Local experiment, unrun · Recorded 16 December 2026 · [Decision index](README.md)

## Context

In Alice’s recorded turn, the stored question and reply were 32.465 seconds apart. Seven LiteLLM durations summed to 30.958 seconds. The three tool durations were 1, 0 and 84 ms. The gateway timings include inference and other work. Subtracting them from wall time cannot isolate A2A overhead.

## Decision

Compare three variants with the same model, catalog, machine and initial shopper state.

| Variant | Design | What the comparison tells us |
|---|---|---|
| A | Current three agents over A2A | Baseline |
| B | Same three agents and prompts in one process | A versus B estimates the effect of remote boundaries if tool decisions and model calls remain comparable |
| C | One advisor calls the same Python tools directly | B versus C tests the value of specialist model reasoning |

Run five fresh sessions per variant for each of the two [existing evaluation prompts](../ARCHITECTURE.md#5-architecture-decisions-i-would-test). Use an isolated dataset, reset test memory, rotate variant order and record model calls, tokens, tool arguments, elapsed time, eligibility, grid order and memory changes.

## Alternatives

A direct A-to-C comparison is faster to build but changes both network layout and the number of reasoning steps. More replicas alone cannot answer either question.

## Consequences

The three-way test costs 30 turns. Five repetitions per prompt are exploratory and cannot establish tail latency. Failure cases must be reported even if the median improves.

## When to revisit

Disqualify any design that invents products, violates hard constraints or saves a gift size as a personal preference. For passing variants, the existing sprint proposes a 25% median improvement as a trial threshold. Keep A for teaching A2A. For a customer deployment choose the simplest passing design consistent with measured latency and operational requirements.

## Evidence

[Alice’s observed turn](../ARCHITECTURE.md#4-trace-one-shopping-request) · [Original service decision](001-agent-services.md) · [Anthropic on workflows and agents](https://www.anthropic.com/research/building-effective-agents)
