# ADR 012 · Run the public storefront independently of the local lab

**Implemented** · Public demo source only · Recorded 16 December 2026 · [Decision index](README.md)

## Context

A visitor needs a usable jacket demo while the Mac is offline. The local stack contains inspectable sessions and detailed prompt logs.

## Decision

The Cloudflare variant uses a small browser catalog, a Pages Function, D1 quota counters and one optional Workers AI ranking call through AI Gateway. Code checks eligibility, validates returned IDs and can fall back to catalog ranking. The function does not call the local A2A services.

## Alternatives

Publishing the local stack would preserve the multi-agent experience while exposing more dependencies and requiring a separate access-control design.

## Consequences

The public path can keep serving a shortlist when AI is unavailable. It uses a different catalog and model and cannot serve as a controlled latency benchmark for local MARA. This record describes source code, without asserting the current deployment revision.

## When to revisit

Revisit when public users need cross-device identity, persistent shopping histories or the full catalog. Evaluate those requirements separately from a desire to demonstrate A2A.

## Evidence

[Pages handler](../../public-demo/functions/api/advise.js) · [Catalog rules](../../public-demo/site/mara/catalog.js) · [Demo tests](../../public-demo/test.mjs) · [Cloudflare architecture](../ARCHITECTURE_CLOUDFLARE.md)
