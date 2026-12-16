# How a retail AI advisor earns a place in the shopping journey

*An executive brief for retail CEOs and CIOs · Architecture services for agentic commerce*

> “Find a waterproof rain jacket in size M under $160. Include the product name and price.”

A shopper has told you exactly what matters. How much work will they still have to do on your site? They may open a dozen product pages to distinguish waterproof from water-resistant, check sizes and compare prices. Each page asks them to keep track of what they learned on the last one.

**The first opportunity is to turn that request into a shortlist the shopper can trust.** I would start with one category where customers struggle to compare products, give the advisor access to verified catalog facts, and leave the purchase decision with the shopper.

## What is at stake for a retailer?

McKinsey estimates that AI agents could mediate **$3 trillion to $5 trillion in global consumer commerce by 2030**. MongoDB highlighted the upper end in [*The $5 Trillion Shift*, published November 11, 2026](https://www.mongodb.com/company/blog/innovation/5-trillion-shift-preparing-retail-backends-for-age-of-ai-agents). [McKinsey’s underlying research](https://www.mckinsey.com/capabilities/quantumblack/our-insights/the-agentic-commerce-opportunity-how-ai-agents-are-ushering-in-a-new-era-for-consumers-and-merchants) covers goods and excludes services and business-to-business commerce.

The figure describes spending that agents could help direct. A retailer has a more immediate question. **When a shopper asks an assistant to narrow the field, will the right products from our catalog make the list?** A jacket described only as “weather ready” may be difficult to recommend with confidence. A catalog that records waterproofing, sizes, price and materials gives the assistant evidence for its answer.

For the CEO, the test is whether more shoppers find a suitable product and complete a profitable purchase. For the CIO, the test is whether the business can verify each recommendation, control what the advisor remembers and correct mistakes.

## Start with three shopping decisions

| What the shopper asks | What the advisor should do | How the retailer can check it |
|---|---|---|
| “Which jackets meet my requirements?” | Apply the hard constraints first, then explain the differences among the matches. | Compare every recommendation with the catalog record and current price. |
| “I usually prefer recycled fabrics. What would you pick?” | Rank suitable options using a preference the shopper agreed to save. Explain how it affected the order. | Check that the preference never overrides the shopper’s price ceiling or required size. |
| “This one is for a friend who wears M.” | Apply size M to this search and preserve the shopper’s own size. | Compare the saved profile before and after the conversation. |

The first case was tested locally. The other two are acceptance tests I would include in a retailer pilot. They expose a risk that a polished answer can hide. An advisor can recommend the right gift today and quietly make tomorrow’s recommendations worse by remembering the wrong size.

On [McKinsey’s automation curve](https://www.mckinsey.com/capabilities/quantumblack/our-insights/the-automation-curve-in-agentic-commerce), I would place this service at **Level 1, Assist**. The shopper delegates research and comparison. Moving to **Level 2, Assemble** would require a purchase-ready basket with verified stock, prices and delivery options. Running three agents behind the scenes gives the retailer no additional authority to buy on a customer’s behalf.

## What the MongoDB blueprint demonstrates

I tested the jacket request against the 135-product sample catalog in MongoDB’s **Multi-Agent Retail Advisor (MARA)**. The advisor returned three options. Each matched the waterproof, size and price requirements in the [demo catalog](../helpers/data/products.json).

| Recommended jacket | Demo price | A difference the shopper can use |
|---|---:|---|
| Columbia Watertight II | $79.95 | Lowest price of the three, with a packable design. |
| REI Co-op Rainier | $129.00 | Recycled shell with underarm vents for active use. |
| Cotopaxi Cielo | $135.00 | Recycled ripstop nylon with a PFC-free finish. |

The catalog lists size M for each jacket. A retailer would need a live inventory check before promising that a specific item can ship today.

**The answer was accurate on the tested constraints. It also took 36.2 seconds.** The [recorded run](./ARCHITECTURE.md#4-trace-one-shopping-request) involved seven model requests and three calls to business tools. The model requests accounted for about 29 seconds in total. Before investing in a wider rollout, I would compare this design with one advisor calling the same tools directly. One local run establishes feasibility. Conversion, margin and customer patience still need to be measured.

## How the components work together

The shopper sees one conversation. Behind it, the retailer needs to answer three questions. What matters to this customer? Which products actually qualify? Can we explain how the answer was reached?

![The retail application sends the request to a planner. The planner asks Profile for customer context, asks Product for catalog matches and returns three recommendations.](./mara-agents.png)

1. **The storefront receives the request.** MARA uses a Next.js storefront and a Python FastAPI service to manage the conversation. In a retailer pilot, I would connect this service to the existing storefront and use the retailer’s identity system to determine which customer records it may access.
2. **The planner coordinates the work.** [Google’s Agent Development Kit (ADK)](https://adk.dev/) defines each agent’s instructions and tools. The planner calls two specialists over the Agent-to-Agent (A2A) protocol, then writes the recommendation. Its role is to interpret the shopper’s intent and explain trade-offs.
3. **The specialists check the facts.** Profile retrieves customer preferences. Product turns the request into a catalog query. A language model can interpret “something for heavy rain,” while the catalog supplies the waterproof attribute and price. The retailer decides what qualifies as a match.
4. **MongoDB provides shared context.** [MongoDB’s MARA reference architecture](https://www.mongodb.com/docs/atlas/architecture/current/solutions-library/retail-multi-agent-advisor/) uses Atlas for product information, customer memory, conversation history and records of tool activity. It supports search by meaning, structured filters and optional reranking. The local test used full-text search and filters, so it provides no comparison of search quality with Atlas vector search.
5. **The model gateway makes usage visible.** In the local implementation, [LiteLLM Gateway](https://docs.litellm.ai/docs/simple_proxy) routes requests from all three agents to one Qwen language model. PostgreSQL records model usage and latency. A shared session ID connects those records to MongoDB’s tool history. This lets the team distinguish slow model responses from slow product searches.

The [original MARA implementation](https://github.com/mongodb-industry-solutions/multi-agent-retail-advisor-with-memory) provides the starting point. The [architecture guide](./ARCHITECTURE.md) shows the local adaptations and production deployment design. For a retailer, the key integration decision is which existing system owns each fact. Merchandising owns product attributes, pricing owns the current offer, inventory owns availability, and the customer controls which preferences persist.

## How I would structure the engagement

**I help retail leaders decide where an AI advisor deserves investment, then build the evidence for that decision.** I would bring merchandising, digital commerce and technology leads together around one category and deliver three things.

| Stage | What I deliver | Decision it supports |
|---|---|---|
| Discovery | A review of unsuccessful searches, a map of missing catalog attributes and a baseline for the current shopping journey. | Would better product data or search filters solve the problem on their own? |
| Working pilot | An advisor connected to an approved catalog sample, a diagram of system responsibilities and repeatable tests for accuracy, memory and response time. | Which design meets the retailer’s requirements with the least complexity? |
| Investment review | A comparison with existing search, an operating cost estimate and a rollout plan with named owners and rollback criteria. | Expand, revise or stop? |

For a controlled customer trial, compare similar groups using the current search experience and the advisor. Measure **contribution margin per eligible shopping session** after returns and incremental operating costs. Include shoppers who leave without buying. Track shortlist accuracy, time to a useful answer and unintended memory changes alongside that commercial result.

I would pause the pilot on any cross-customer data exposure or unauthorized profile change. Expansion requires evidence of commercial improvement within agreed accuracy and response-time limits.

**Start with one category and ten anonymized shopper questions that your current search experience struggles to answer.** In an architecture discovery session, I’ll map the decisions, identify which systems can supply reliable answers and define the smallest pilot that could justify further investment.
