# ADR 013 · Bind requests and agent tools to a verified shopper

**Proposed** · Required design review before using real customer records · Recorded 16 December 2026 · [Decision index](README.md)

## Context

The local picker supplies a user ID and the client can supply a session ID. Some database operations select records by session ID alone. Gateway keys identify an agent role. None of these establishes shopper ownership.

## Decision

Resolve the user from verified server-side authentication. Check ownership before continuing a chat, reading a trace or profile, listing or starring sessions and resetting memory. Carry trusted identity to specialists, scope database operations to the owner and reject an unauthorized memory write before mutation. Restrict diagnostic payloads to authorized operators.

## Alternatives

Relying on model instructions, hidden UI controls or separate ports leaves ownership to the caller. A private network reduces exposure but still needs authorization at the resource boundary.

## Consequences

This adds identity propagation and test work. The existing lab remains suitable for synthetic examples only. Separate agents could later use distinct database roles if a real permissions boundary is needed.

## When to revisit

Review with two synthetic principals. Require owner success, rejection without a verified identity, no data returned to another shopper and zero unauthorized writes or downstream calls. Keep this record proposed until those checks pass.

## Evidence

[Current FastAPI routes](../../backend/app/services/orchestrator.py) · [Memory writes](../../backend/app/common/tools.py) · [OWASP object-level authorization guidance](https://owasp.org/API-Security/editions/2023/en/0xa1-broken-object-level-authorization/)
