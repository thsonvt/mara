# Can you explain an AI recommendation?

**Agentic commerce for retail CTOs and CAIOs**

> “Find a waterproof jacket in size M under $160 for a friend.”

A good advisor can find the right jacket today and still get tomorrow’s recommendation wrong. What happens if it saves the friend’s size as the shopper’s own?

**For the CTO**, the test is whether the team can trace a wrong recommendation to the step that produced it. **For the CAIO**, it’s whether the advisor respects the shopper’s instructions across visits, including what it may remember.

The [MARA demo](https://demo.plantis.dev/mara) lets shoppers compare sample jackets. Four of the six meet this request. Which should the shopper see first?

## What does Google Gemma add to a catalog search?

[![Google’s Gemma 4 model family.](./mara-gemma-4.png)](./mara-gemma-4.png)

Imagine the shopper adds, “My friend cycles home after dark.” The size and price limits stay the same. Now the reflective trim on the $149 Midnight Drift matters more than the underarm vents on the $129 Rainier Ridge.

**The store decides which jackets qualify. Gemma helps explain which one fits the trip.** The demo runs [Google’s Gemma 4 open model on Cloudflare Workers AI](https://developers.cloudflare.com/workers-ai/models/gemma-4-26b-a4b-it/). It asks the model to rank up to three matches and explain the first choice. The store checks the selected items against the eligible list and displays catalog prices. If AI is unavailable, catalog rules still produce a shortlist.

_Image from [Google’s Gemma 4 overview](https://gemma.ai/models/gemma-4/). The cycling example illustrates a trade-off. Rankings can vary._

## How do three agents answer one shopper?

The public demo ranks matches with one call to Gemma. In a separate test of [MongoDB’s Multi-Agent Retail Advisor (MARA)](https://www.mongodb.com/docs/atlas/architecture/current/solutions-library/retail-multi-agent-advisor/), we used **Google’s Agent Development Kit (ADK)** to define three agents, the instructions each follows and the tools each can use.

[![FastAPI sends the request to the Planner Agent. The Profile Agent returns shopper context to Planner. Planner then asks the Product Agent for catalog matches and returns its shortlist to FastAPI.](./mara-adk-sequence.svg)](./mara-adk-sequence.svg)

FastAPI manages the conversation. The Planner uses [ADK’s AgentTool](https://adk.dev/tools-custom/function-tools/#agent-as-a-tool) to call each specialist over the [Agent2Agent (A2A) protocol](https://adk.dev/a2a/quickstart-consuming/). Each specialist returns its findings to the Planner, which writes the answer.

**What does the shopper gain from that extra work?** Suppose the shopper is buying for themselves and prefers recycled fabric. Profile can retrieve that preference. Product can check size, waterproofing and price against the catalog. The Planner can then explain why a recycled jacket ranks higher among eligible options. The $160 ceiling still applies.

## Who decides what the advisor remembers?

[![The App receives a gift request. The Planner consults Profile for relevant preferences and Product for catalog matches, then returns a shortlist to the App.](./mara-domain.svg)](./mara-domain.svg)

**The same fact has two different meanings.** For Product, size M narrows this search. For Profile, it says nothing about the shopper’s usual size. The Planner coordinates the two specialists. The App shows the choices and leaves the purchase to the shopper.

A retailer can test that boundary directly. Ask for a gift, then shop for yourself. Check both the new recommendations and the saved preferences. A second boundary matters at checkout. The catalog can list size M, but only an inventory check can confirm that it can ship today.

## Why did one jacket make the shortlist?

In the three-agent test, all three recommendations met the shopper’s budget. **The trace told a second story.** Two of the five jackets returned by the search tool cost more than the shopper wanted to spend. The team could see where to check the price filter before changing how the AI ranked the jackets.

[![One recommendation links two records. The application identifies tool actions, outcomes and the shopper-facing explanation. The AI gateway supplies model response status, latency and token usage.](./mara-agents.svg)](./mara-agents.svg)

In this design, a shared reference connects the model response to the tools the advisor called. A reviewer can check the stated reason for a recommendation against catalog evidence without recording the model’s private reasoning.

**One answer took seven model requests and three business tool calls.** Profile made two lookups, one for the shopper’s profile and one for previously saved preferences. Product searched the catalog. The model requests took about 29 seconds of the 36.2-second test. Before expanding, compare those results with one advisor using the same tools. Can it deliver an equally accurate shortlist faster?

## How would you know if shoppers were waiting on AI?

Suppose shoppers start abandoning the advisor during a holiday sale. **Cloudflare AI Gateway measures the model call.** The public demo routes its AI requests through the gateway and [records timing, response status and token usage](https://developers.cloudflare.com/ai-gateway/observability/logging/) without saving questions or answers in gateway logs.

[![Cloudflare’s example AI Gateway dashboard shows requests, errors, token use and estimated costs. All figures are illustrative.](./mara-cloudflare-gateway.png)](./mara-cloudflare-gateway.png)

_Example dashboard from [Cloudflare](https://blog.cloudflare.com/announcing-ai-gateway/). Cloudflare supplied the sample figures._

Compare the time shoppers wait for a shortlist with the time the model takes to respond. If both rise together, investigate the model call. If the model stays fast, use the application trace to check catalog searches and other steps. That distinction helps the CTO decide where extra capacity would help.

## When is the advisor ready for shoppers?

[![In the proposed rollout, staging tests App, Planner, Profile and Product with synthetic shoppers. Only the tested release moves to production. Customer records stay separate.](./mara-production.svg)](./mara-production.svg)

In staging, replay the gift request and a search with a strict price limit. Compare the saved profile before and after each test. An unauthorized change should block release, even if the shortlist looks correct.

In production, start with a small group and compare the advisor with existing search. Monitor incorrect recommendations, unintended profile changes and time to a useful answer.

## What should scale on Black Friday?

The catalog may be the same size on Friday as it was on Thursday. Thousands more shoppers can still ask for comparisons at once. **MongoDB’s new Atlas Infinite architecture lets a retailer increase database compute without moving the catalog.** Storage capacity grows independently as the retailer keeps more records.

[![MongoDB Atlas Infinite connects an application to primary, standby and optional read-only compute nodes. A separate managed storage layer handles replication, backups and point-in-time recovery.](./mara-atlas-infinite.png)](./mara-atlas-infinite.png)

_Official [Atlas Infinite architecture diagram from MongoDB](https://www.mongodb.com/company/blog/product-release-announcements/atlas-infinite-now-backed-by-99-point-995-percent-uptime-sla). The public MARA demo uses a sample catalog. Atlas Infinite is a proposed option._

MongoDB offers [Atlas Infinite in public preview on AWS](https://www.mongodb.com/docs/atlas/infinite/atlas-infinite-landing/). The primary handles writes. A standby can take over if the primary fails. Retailers can add read-only nodes for extra lookups and direct eligible reads to them. All use the [same managed storage layer](https://www.mongodb.com/docs/atlas/infinite/atlas-infinite-architecture/), which keeps copies of the data and coordinates failover.

Before the sale, replay peak demand and the return to normal traffic. Check how long shoppers wait and what each successful recommendation costs as compute scales up and back down. Test search and AI capacity separately.

**Should the retailer expand the pilot?** Compare contribution margin per eligible session after returns and operating costs. Include shoppers who leave without buying.
