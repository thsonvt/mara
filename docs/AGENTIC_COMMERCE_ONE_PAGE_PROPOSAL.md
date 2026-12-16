# When AI makes the shortlist, which products disappear?

*Agentic commerce for retail CEOs and CIOs · [Executive one-pager](../output/pdf/Agentic-Commerce-One-Page-Proposal.pdf) · [Brief with technical diagrams](../output/pdf/Agentic-Commerce-Executive-and-Technical-Brief.pdf)*

> “Find a waterproof rain jacket in size M under $160.”

Six jackets in our [sample catalog](../helpers/data/products.json) qualified. MongoDB’s Multi-Agent Retail Advisor (MARA) recommended three. Every recommendation met the brief. **The most revealing product was a $99 jacket the AI never saw.**

![The shortlisted $129 REI Co-op Rainier has underarm vents. The $99 North Face Venture 2, omitted from the search results, describes the same feature as pit zips.](./mara-jacket-comparison.png)

## For the CEO · Is a smaller sale worth winning?

Imagine the shopper adds, “I get hot climbing uphill. What’s the least I can spend for underarm vents?”

The $129 REI Rainier on the shortlist has them. So does The North Face’s $99 Venture 2, whose description calls them “pit zips.” To uncover that $30 saving, the agent would have to recognize that the shopper’s goal has changed, search beyond its first three picks and connect two terms for the same feature.

Some shoppers might trade down from $129. Others might leave without buying if they never see the $99 option. **Which group is larger, and what happens to margin?**

[McKinsey estimates](https://www.mckinsey.com/capabilities/quantumblack/our-insights/the-automation-curve-in-agentic-commerce) that AI agents could mediate $3 trillion to $5 trillion in global consumer commerce by 2030. Retailers can feel that shift even at the first level of AI assistance. Shoppers delegate comparison, giving the agent influence over which brands they consider while keeping the final say on fit, style and price.

## For the CIO · Where did the $99 jacket disappear?

In the [recorded jacket search](./ARCHITECTURE.md#4-trace-one-shopping-request), a planner asked one AI agent for shopper preferences and another to search the catalog. The search agent specified size M but left the price limit blank. Two of the [five search results](../backend/app/common/tools.py#L157) cost $169 and $199.95. The $99 jacket never reached the planner. The full exchange took 36.2 seconds and seven model requests.

![Six jackets met all requirements. The search returned three qualifying jackets and two over budget. The advisor recommended the three qualifying results.](./mara-jacket-search.png)

**Traceability changes the fix.** The final answer looked right. The recorded call to `search_products` showed `max_price: null`. The $99 jacket was already absent from the tool’s response. Start by checking how the agent translates the shopper’s limit into a filter, then replay the search and compare the candidates. A price filter alone may still miss one of six qualifying jackets in a five-result search.

## Who can use a customer fact, and who can change it?

Suppose the shopper adds, “It’s a gift. My friend wears M.” The [planner](../backend/app/agents/planner_agent.py) should keep M for this request. The [product specialist](../backend/app/agents/product_agent.py) can use it to filter the catalog. The [profile specialist](../backend/app/agents/profile_agent.py) has the tool to save long-term preferences. Saving M as the shopper’s own size could quietly spoil the next visit.

![In the local demo, FastAPI calls the planner. The planner delegates first to Profile for preferences and then to Product for catalog matches. The planner returns three recommendations.](./mara-agent-workflow.png)

[MongoDB’s MARA design](https://www.mongodb.com/company/blog/innovation/5-trillion-shift-preparing-retail-backends-for-age-of-ai-agents) gives the agents shared context. **Each business domain still needs an owner.** Merchandising defines product attributes. The customer controls saved preferences. Only inventory can confirm whether a size can ship. The demo shares database access, so enforce write permissions in the service and test that a gift search leaves the profile unchanged before a live pilot.

## What to monitor before the holiday rush

In the [local trace](./ARCHITECTURE.md#4-trace-one-shopping-request), use the session ID and timestamps to match MongoDB’s tool inputs, results and timings with LiteLLM’s model records in PostgreSQL. The model requests totaled **28.9 seconds**. The profile, memory and search tools together took **23 milliseconds**. For this request, test whether fewer model calls preserve accuracy before buying more database capacity.

![The recorded turn took 36.2 seconds. Three planner calls and two calls to each specialist totaled 28.9 seconds. Three business tools totaled 23 milliseconds.](./mara-trace-timing.png)

For a pilot, track the **95th-percentile time to a useful answer**, failed workflows and model calls per turn. Alert when explicit price limits go missing or a temporary preference becomes a permanent write. If responses slow down, compare model latency with search latency and database CPU before deciding which part to scale.

## How MongoDB Atlas Infinite handles a holiday surge

A Black Friday promotion can send thousands of shoppers to the same catalog. Each conversation can trigger several preference lookups, searches and trace writes, even if the retailer adds no new products.

**[Atlas Infinite](https://www.mongodb.com/products/updates/now-in-public-preview-atlas-infinite-built-for-extreme-elasticity-and-ai-scale/) is MongoDB’s new Atlas deployment option**, introduced in public preview on AWS in September 2026. Its [architecture separates database compute from durable storage](https://www.mongodb.com/docs/atlas/infinite/atlas-infinite-architecture/). With auto-scaling enabled, Atlas can raise the compute tier for the rush and lower it afterward without copying the dataset. [Storage capacity grows independently](https://www.mongodb.com/docs/atlas/infinite/atlas-infinite-storage/) as the retailer retains more sessions and traces.

![Proposed holiday design. Database compute increases during a promotion and falls afterward. The same managed storage layer retains catalog, profile and session data throughout.](./mara-atlas-infinite.png)

**Proposed load test.** The recorded run used Atlas Local. Replay a holiday traffic spike and recovery against Atlas Infinite, measuring latency, errors and cost per successful recommendation. Test Search and model capacity separately. Increasing database compute cannot speed up a model call.

## Fund one category pilot

Bring ten anonymized shopper questions. I’ll use them to compare today’s search, improved filters and an AI advisor. Advance to a controlled customer trial only if the advisor respects constraints and meets agreed response times. Expand if it improves **contribution margin per eligible session** after returns and operating costs, including visits that end without a sale.

[Executive brief](./AGENTIC_COMMERCE_EXECUTIVE_BRIEF.md) · [MARA reference implementation](https://github.com/mongodb-industry-solutions/multi-agent-retail-advisor-with-memory)

*Product photos from [Men’s Journal](https://www.mensjournal.com/shopping/rei-co-op-rainier-rain-jacket-sale) and [ANA Mall](https://anamall.ana.co.jp/shop/g/g0265-nf0a2vd3-584250/). Prices come from the sample catalog. [Photo reuse rights](../frontend/public/gear/sources.txt) remain unverified.*
