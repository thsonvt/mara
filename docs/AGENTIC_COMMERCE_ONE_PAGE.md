# Can an AI advisor help shoppers choose?

*Agentic commerce for retail CEOs and CIOs*

> “Find a waterproof rain jacket in size M under $160.”

A shopper has already told you what matters. Can your storefront turn that request into a shortlist they can trust, with a clear reason to choose one jacket over another?

## The opportunity

[McKinsey](https://www.mckinsey.com/capabilities/quantumblack/our-insights/the-automation-curve-in-agentic-commerce) estimates AI agents could mediate **$3 trillion to $5 trillion** in global consumer goods commerce by 2030. [MongoDB’s retail analysis](https://www.mongodb.com/company/blog/innovation/5-trillion-shift-preparing-retail-backends-for-age-of-ai-agents) highlights the challenge for retailers. A description like “weather ready” leaves an advisor guessing. Verified waterproofing, size and price data can put the right jacket on the shortlist.

## What the pilot must prove

I tested [MongoDB’s Multi-Agent Retail Advisor (MARA)](https://www.mongodb.com/docs/atlas/architecture/current/solutions-library/retail-multi-agent-advisor/) against a 135-product sample catalog. All three recommended jackets met the shopper’s requirements. The least expensive cost $79.95. The $129 option offered a recycled shell and underarm vents.

**The trade-off was speed.** One local run took 36.2 seconds and seven model requests. Before expanding, I would test whether a simpler advisor can deliver equally accurate answers faster. Live availability and sales impact remain untested.

## How the advisor works

- **Understand the shopper.** A planner built with Google’s Agent Development Kit asks a profile specialist for relevant preferences. A gift recipient’s size should apply only to this search.
- **Check the catalog.** A product specialist queries MongoDB. The planner explains the trade-offs, and the shopper chooses what to buy.
- **Trace the decision.** In the local demo, LiteLLM Gateway routes requests to the language model. A shared session ID links model activity to product searches and profile access.

## Start with one category

Bring ten anonymized questions that shoppers struggle to answer today. In a discovery session, I’ll map the data gaps and design a pilot against your current search experience. We’ll use **contribution margin per shopping session**, response time and recommendation accuracy to decide whether to expand.

[MongoDB reference implementation](https://github.com/mongodb-industry-solutions/multi-agent-retail-advisor-with-memory) · [Full executive brief](./AGENTIC_COMMERCE_EXECUTIVE_BRIEF.md) · [Architecture and test evidence](./ARCHITECTURE.md)
