# ADR 010 · Show the advisor’s ordered shortlist in the storefront

**Implemented** · Local storefront · Recorded 16 December 2026 · [Decision index](README.md)

## Context

The catalog can show ten jackets, the search tool can return five and the answer can recommend three. Displaying all ten obscures the recommendation.

## Decision

FastAPI matches normalized full names from recorded search results against the latest answer in first-mention order. Chat and trace return `recommendedNames`. React intersects those names with the loaded jacket catalog, selects Advisor picks and retains All for browsing. Cart and saved items stay in browser storage by selected demo user.

## Alternatives

Showing raw search results includes items that the answer discarded. Stable product IDs in a structured response would avoid inferring selections from prose.

## Consequences

This works for old chats without migrating the database. A shortened name can miss, a rejected item mentioned in prose can match, and a previous search in the same session can contribute names. If nothing matches, the UI returns to browsing. The cart is a demo and reserves no stock.

## When to revisit

Adopt validated product IDs before adding variants, localized names or checkout. Keep tests for duplicates, reordered recommendations, invalid results and restored sessions.

## Evidence

[_recommended_names](../../backend/app/services/orchestrator.py) · [Storefront](../../frontend/app/components/Storefront.tsx) · [Chat state](../../frontend/app/chat/page.tsx) · [Tests](../../backend/tests/test_recommendations.py)
