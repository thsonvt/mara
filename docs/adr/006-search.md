# ADR 006 · Use local text search with structured catalog filters

**Implemented** · Local retrieval and hosted alternative · Recorded 16 December 2026 · [Decision index](README.md)

## Context

The lab needs repeatable catalog queries without external embedding calls. The upstream implementation also supports semantic retrieval.

## Decision

With `MARA_TEXT_ONLY=1`, Product calls the Python function `search_products`. It constructs a MongoDB aggregation with text search over name, description and brand, optional exact filters, a limit of five and a projection. The separate vector path can try reranking, vector-only retrieval and then text search.

## Alternatives

Vector retrieval can help with indirect wording but adds model and index dependencies. A strict catalog filter alone gives predictable eligibility but omits relevance ranking.

## Consequences

A good answer can conceal missing filters. In Alice’s trace, size and category reached MongoDB. The price and waterproof flags were null. Product’s model excluded two expensive jackets from the five candidates. The optional price operator is inclusive, whereas “under $160” is strict. Ranking five candidates first can miss valid cheaper items.

## When to revisit

Before promising strict constraints, validate extracted fields and enforce them before limiting results. Test a jacket at exactly $160 and a non-waterproof jacket. Measure recall against the direct catalog query. This change remains prospective.

## Evidence

[_build_filters and _text_search](../../backend/app/common/tools.py) · [Verified filter comparison](../../LOCAL.md#inspect-mongodb-on-this-mac) · [Seed and indexes](../../helpers/seed.py)
