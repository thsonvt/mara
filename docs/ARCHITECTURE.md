# MARA architecture

Read the [architecture decision records](./adr/README.md) for the rationale and alternatives. Start with [why Planner, Profile and Product run as separate services](./adr/001-agent-services.md).

For the deployed Plantis storefront, see [MARA on Cloudflare](./ARCHITECTURE_CLOUDFLARE.md). It covers Workers AI, Google Gemma 4, D1 and AI Gateway request logs.

*Multi-Agent Retail Advisor · 12 December 2026 · Working tree based on `e9182de`, including local overrides*

**MARA has three agents.** Planner coordinates the recommendation. Profile and Product are specialists. A fourth deployment called App runs the user interface and the API that manages the conversation. All three agents can use the same language model.

## 1. Four views of MARA

Use this document as the central guide to MARA. Choose a diagram below to follow the technology, a business rule, a conversation or a deployment.

| Question | Where to look | What it tells you |
|---|---|---|
| **Technology** · What implements the application? | [Local request flow](#technology-and-request-flow) | Next.js and React serve the chat. Python runs FastAPI and Google ADK. |
| **Domain** · What does the retailer need to do? | [Two meanings of size M](#2-business-responsibilities-and-domain-driven-design) | Customer preferences and product discovery apply different rules to the same request. |
| **Agents** · Who makes each decision? | [One shopping turn](#4-trace-one-shopping-request) | One coordinator, PlannerAgent, delegates to two specialists, ProfileAgent and ProductAgent. |
| **Deployment** · Where does each part run? | [Four production releases](#3-deployment-and-environments) | Staging and production each define four Helm releases. App contains two services, bringing the total to five per environment. |

### How to tell an agent from a service

Each agent has its own ADK `LlmAgent` definition, instructions, tools and network identity. The [local discovery endpoint](http://127.0.0.1:3100/api/agents) returned three Agent Cards. All three use the same local Qwen model. Their different instructions and tools determine what they can do.

The two coordination roles are easy to confuse. **FastAPI orchestrates the request** by validating it, tracking the session and calling Planner. **Planner orchestrates the advice** by choosing specialist calls and composing the answer. Only Planner makes model-driven decisions in that pair.

### Technology and request flow

```mermaid
flowchart TD
  UI["Next.js chat"] -->|POST /api/chat| API["FastAPI orchestrator"]
  API -->|A2A| P["Planner"]
  P -->|A2A| C["Profile"]
  P -->|A2A| S["Product"]
  API -->|Sessions and traces| DB[("MongoDB")]
  C -->|Preferences and memory| DB
  S -->|Catalog search| DB
  P --> G["LiteLLM Gateway"]
  C --> G
  S --> G
  G --> Q["llama.cpp · Qwen3 4B"]
  G -->|Model request logs| PG[("PostgreSQL")]
```

*Local request path, simplified. Arrows show calls and writes. All four backend services also use MongoDB for agent session events.*

1. **The browser sends one message.** [React and Next.js](../frontend/package.json) render the [chat page](../frontend/app/chat/page.tsx). A [Next.js rewrite](../frontend/next.config.ts) forwards `/api/*` requests to FastAPI.
2. **The application tracks the conversation.** The [orchestrator](../backend/app/services/orchestrator.py) validates the request, creates or reuses a session ID, records workflow state and invokes the planner. It serves the UI's profile, history, agent discovery and trace endpoints.
3. **The planner decides which specialist to call.** The [Python backend](../backend/requirements.txt) uses Google ADK 2.5.0. The [planner](../backend/app/agents/planner_agent.py) discovers remote agents through their Agent Cards and exposes them to the model as tools. Agent-to-Agent (A2A) calls travel over HTTP. The planner retains control of the final answer.
4. **The specialists use ordinary functions.** The [Profile agent](../backend/app/agents/profile_agent.py) reads preferences and can save durable facts. The [Product agent](../backend/app/agents/product_agent.py) converts shopping criteria into parameters for a MongoDB search. The database applies filters such as size and price.
5. **Each model request has its own record.** Locally, the [ADK model adapter](../backend/app/common/model.py) calls a separate [LiteLLM proxy](../litellm.yaml). The proxy routes `mara-qwen` to llama.cpp and stores request details in PostgreSQL. An agent can call the same model several times in one turn.

## 2. Business responsibilities and domain-driven design

![A size M jacket for a friend has two implications. Customer preferences should keep the shopper's saved size unchanged. Product discovery should filter the catalog to size M.](./mara-domain.png)

[Open full-size diagram](./mara-domain.png) · [Edit in the private Excalidraw workspace](https://app.excalidraw.com/s/8fAwH215Qqk/6z7s2cQ6RTR)

**Read each branch as a business rule.** The shopper is buying a gift. Size M should guide the search without changing the shopper's own size. This is the intended behavior to evaluate in [section 5](#5-architecture-decisions-i-would-test). The branches describe two responsibilities, independent of when the agents execute.

A **business capability** describes something the retailer does. A **bounded context** is the scope within which a term has a consistent meaning and a particular set of rules. Consider “size M”. In a customer profile it might be a preference, in a catalog it is an available option, and in an inventory system it would identify a stock variant at a location. A catalog match alone cannot promise stock.

| Responsibility | Decision and data | Architectural assessment |
|---|---|---|
| Customer preferences | Profile reads `users` and `user_memory`. It decides whether a fact merits saving across conversations. | Candidate domain boundary. A request for a gift in size M should not silently become the shopper's preferred size. |
| Product discovery | Product searches `products` using text and structured constraints locally. | Candidate domain boundary. Search ranking can change while the meaning of a customer preference stays stable. |
| Recommendation | Planner combines customer context and product matches into advice. | Application workflow. Its prompt prescribes profile lookup first, catalog search next and an optional memory update. The model chooses the actual calls. |
| Conversation lifecycle | FastAPI manages `sessions`, `agent_state` and trace retrieval. ADK persists `adk_events`. Specialists log `tool_invocations`. | Shared application infrastructure. A session is useful across capabilities without needing a separate “Session Agent”. |

**Where the separation is incomplete.** The processes share a backend image, [MongoDB access code](../backend/app/common/mongo.py) and collections. The orchestrator's `get_profile` reads profile data directly and `reset_memory` deletes memory directly. A change to the memory schema or deletion policy can therefore affect both Profile and FastAPI. If separate teams take ownership, put profile reads, updates and resets behind one tested interface before splitting databases.

**A useful design test.** Ask what would change if the retailer added in-store pickup. Product discovery could still find a jacket. Checking whether a particular store can reserve it would need inventory rules and an authoritative stock system. Start with a stock lookup tool. Consider a specialist agent only if choosing among stores, substitutions and delivery options calls for independent judgment.

### How much shopping does MARA do for the customer?

**My assessment is Level 1, Assist**, on [McKinsey’s commerce automation curve](https://www.mckinsey.com/capabilities/quantumblack/our-insights/the-automation-curve-in-agentic-commerce) (28 January 2026). In the jacket example, the shopper delegates research and comparison. MARA returns three options. The shopper chooses and buys. Level 2 would require assembling a purchase-ready basket and checking constraints such as inventory, final pricing and delivery. The number of agents behind the answer does not determine how much authority the shopper has delegated.

[MongoDB’s retail backend article](https://www.mongodb.com/company/blog/innovation/5-trillion-shift-preparing-retail-backends-for-age-of-ai-agents) (11 November 2026) cites McKinsey’s estimate that agents could mediate $3–5 trillion in global consumer commerce by 2030. This is a forecast of commerce influenced by agents. It includes assistance and does not establish how much agents will spend autonomously.

For the implementation, compare [MongoDB’s MARA reference architecture](https://www.mongodb.com/docs/atlas/architecture/current/solutions-library/retail-multi-agent-advisor/) with the [upstream repository](https://github.com/mongodb-industry-solutions/multi-agent-retail-advisor-with-memory) at [the reviewed revision](https://github.com/mongodb-industry-solutions/multi-agent-retail-advisor-with-memory/tree/e9182de155a53cec288dff913a944d5831fa6d81). The reference explains how the specialists share context. The code shows which actions they can take. Section 3 identifies the local overrides.

## 3. Deployment and environments

The [AWS environments](../environment/README.md) use a single EKS release per session with separate Aurora clusters for staging and production. The sections below describe the inherited Kanopy deployment.

### Original Kanopy deployment

![Four production releases. Inside App, Next.js calls the FastAPI sidecar. FastAPI calls PlannerAgent, which consults ProfileAgent for shopper preferences and ProductAgent for catalog matches.](./mara-production.png)

[Open full-size diagram](./mara-production.png) · [Edit in the private Excalidraw workspace](https://app.excalidraw.com/s/8fAwH215Qqk/70IfH6V4Ejd)

**Read left to right.** Each dashed box represents a Helm release configured by one production YAML file. The two containers in App communicate over localhost. Blue arrows follow an example chat across Agent-to-Agent (A2A) endpoints. The numbers show the planner's usual order of calls. Results return to Planner, which sends one answer back through App. A new durable preference can trigger another Profile call.

The [Drone pipeline](../.drone.yml) defines staging from the `staging` branch and production from `main`. These are deployment definitions. Live cluster state, credentials, replica counts and traffic were outside this review.

### How to read the four production files

| Release | Staging values | Production values | What to inspect in production |
|---|---|---|---|
| **App** | [staging-app](../environment/kanopy/staging-app.yaml) | [production-app](../environment/kanopy/production-app.yaml) | `sidecarContainers` puts FastAPI beside Next.js. The [API](../backend/app/services/orchestrator.py) uses the planner URL for chat and all three URLs for discovery. Drone sets the frontend proxy target at build time. |
| **Planner** | [staging-planner](../environment/kanopy/staging-planner.yaml) | [production-planner](../environment/kanopy/production-planner.yaml) | `SERVICE=planner` selects the [coordinator](../backend/app/agents/planner_agent.py). `PROFILE_AGENT_URL` and `PRODUCT_AGENT_URL` tell it where to discover the two remote tools. |
| **Profile** | [staging-profile](../environment/kanopy/staging-profile.yaml) | [production-profile](../environment/kanopy/production-profile.yaml) | `SERVICE=profile` selects the [memory specialist](../backend/app/agents/profile_agent.py). Its tools read customer data and can update long-term memory. It has no catalog search tool. |
| **Product** | [staging-product](../environment/kanopy/staging-product.yaml) | [production-product](../environment/kanopy/production-product.yaml) | `SERVICE=product` selects the [catalog specialist](../backend/app/agents/product_agent.py). This file specifies `voyage-4-large` for documents, `voyage-4-lite` for queries and `rerank-2.5` for ranking. Those settings concern retrieval. The chat model comes from `LLM_MODEL`. |

**Why four releases for five services?** Inside the app pod the frontend can reach its sidecar at `localhost:8080`. Each agent has its own Kubernetes Service, advertising port 80 to A2A callers while listening on 8080 inside its container. The [backend entrypoint](../backend/docker-entrypoint.sh) selects a role from `SERVICE`. The shared code and pipeline still couple releases operationally.

| Local setup verified on this Mac | Cluster configuration or reference design |
|---|---|
| [Base Compose](../docker-compose.yml) plus [local override](../compose.local.yaml) run five application containers, MongoDB Atlas Local, LiteLLM and PostgreSQL. llama.cpp runs on the host. | The four releases reference external database and model settings through secrets. The YAML alone cannot identify the active provider or establish whether the local gateway exists there. |
| The frontend proxies to `orchestrator:8080` across Docker networking. Planner, Profile and Product listen internally on 8081, 9091 and 9092. | The frontend proxy target is baked into the cluster build. Each agent advertises internal service DNS for agent traffic. |
| [Local settings](../local.env) enable `MARA_TEXT_ONLY=1`. The [search function](../backend/app/common/tools.py) uses Atlas Search text matching and structured filters. | [MongoDB's MARA reference](https://www.mongodb.com/docs/atlas/architecture/current/solutions-library/retail-multi-agent-advisor/) describes Voyage vector retrieval with optional reranking. The repository contains this path. Its use in staging or production remains unverified. |

### 3.1 What happens when a change ships?

Follow a change to the [planner instructions](../backend/app/agents/planner_agent.py). Even a one-line prompt edit travels inside the shared Python image. In [Drone](../.drone.yml), each branch has its own build and four Helm deployment steps.

| Pipeline setting | Staging | Production |
|---|---|---|
| Push trigger | `staging` | `main` |
| Build | Frontend and backend images tagged `git-<short SHA>` | Fresh builds in separate ECR repositories tagged `git-<short SHA>-prod` |
| Release order in the file | App → Planner → Profile → Product | App → Planner → Profile → Product |
| Kubernetes target | Staging API and deployment token | Separate production API and deployment token |
| CPU request per application container | 100 millicores | 150 millicores |

**The most important gap is release identity.** Both pipelines use commit-based tags in their Helm overrides. Production rebuilds the images, so passing staging alone cannot establish which image bytes will run in production. The pipeline file contains no explicit staging-success prerequisite, agent evaluation step, production approval or automated rollback. Repository protections and external platform controls could add some of these checks.

### 3.2 What the local checks established

I rendered all eight sets of values with Helm using `mongodb/web-app` 4.30.0, the corresponding Drone overrides and `e9182de` as a sample tag. Both environments rendered four Deployments and five application containers each. The Service ports matched the roles above, and all six agent addresses matched their Service names.

**Readiness needs attention.** Each rendered Deployment requested one replica and a rolling update. None of the ten rendered containers had startup, readiness or liveness probes. The app's `services[0].probes=true` selects a service port while the chart's global `probes.enabled` defaults to false. Check the final manifests after any platform overrides. A single replica offers no spare capacity during an unexpected pod failure.

The local Compose configuration, three Agent Cards, filtered catalog lookup, Qwen health and LiteLLM database connection passed. These checks establish local functionality. They do not exercise cluster ingress, real secret bindings, hosted retrieval, failover or rollback.

### 3.3 Recommended deployment sequence

These are proposed changes for MARA. The vendor links explain the practices behind them. The existing Drone and Helm setup can implement them.

1. **Build once and record the release.** Capture both image digests, source revision, chart version, model version, prompt revision and search index definition. Promote the tested images by digest, copying them across repositories if required. Keep environment settings separate. [Google Cloud Deploy](https://docs.cloud.google.com/deploy/docs/promote-release) illustrates promoting an existing release and optionally requiring approval at the next target.
2. **Verify environment isolation.** Check that staging credentials resolve to a separate dataset and model account or key. Use synthetic shoppers. Both environments use the same logical database name, which alone tells us nothing about where the data resides. [MongoDB Atlas](https://www.mongodb.com/docs/atlas/architecture/current/hierarchy/) describes project boundaries for application environments.
3. **Check readiness and compatibility in staging.** Add lightweight checks for the frontend, sidecar and agents. Keep model calls out of liveness probes. Test Agent Card discovery and a complete chat separately. Rehearse a new planner talking to the previous specialists because the four releases can briefly run different versions. [Kubernetes probe guidance](https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/) explains how readiness controls traffic.
4. **Evaluate the shopper outcome on every change.** Repeat the two cases in section 5 against a fixed catalog. Check the actual database after each trial. Block promotion on invented products, invalid filters, an unintended memory write or a failed workflow, even if the chat endpoint returns HTTP 200. [Anthropic](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) explains repeated trials and regression tests. [OpenAI](https://developers.openai.com/api/docs/guides/evaluation-best-practices) recommends continuous evaluation and adding newly discovered failures to the test set.
5. **Expose production traffic gradually.** Start with an internal cohort or a separate canary deployment. Keep a conversation on one release. Compare task success, failed tool calls, 95th-percentile chat latency and tokens per completed chat with the previous release. Define limits and minimum sample sizes before rollout. A one-replica rolling update alone provides no controlled comparison. [Microsoft Azure](https://learn.microsoft.com/en-us/azure/well-architected/operational-excellence/safe-deployments) describes progressive exposure with health checks between stages.
6. **Rehearse recovery.** Stop expansion when a limit is breached. Route traffic back to the last verified release, restore compatible image and configuration versions across affected services, then repeat the smoke checks. An image rollback leaves saved shopper preferences in place. Review unintended writes separately. [AWS Well-Architected](https://docs.aws.amazon.com/wellarchitected/latest/framework/ops04-bp02.html) recommends testing rollback and automating it against predefined failure conditions.

**First change I would make.** Add a staging check that verifies all three Agent Cards, submits one synthetic request and confirms the stored trace reached `completed`. The [orchestrator's exception handler](../backend/app/services/orchestrator.py) can return a normal HTTP response with an apology after a planner failure. Checking only HTTP status would miss that failure.

### 3.4 Hosting a public Plantis demo

**Public demo, 12 December 2026.** The Plantis landing page stays on Netlify. The [public Trail Store](https://demo.plantis.dev/mara) runs independently on [Cloudflare Pages](https://plantis-mara.pages.dev/mara). Namecheap maps only the `demo` subdomain by CNAME to `plantis-mara.pages.dev`. Cloudflare serves the storefront at `/mara`. The [public implementation](../public-demo/) is separate from the local three-agent system described in sections 1–4.

| Visitor action | What runs | What persists |
|---|---|---|
| Browse jackets, choose a size or save an item | The browser reads a [six-jacket sample catalog](../public-demo/site/mara/catalog.js) with original illustrative jacket images. | Cart, selections and displayed chat history live in the tab until refresh. |
| Switch shoppers and recall prior picks | [Shop as and Memory](./ARCHITECTURE_CLOUDFLARE.md#demonstrate-personalization) separate Alice, Bob and Carol. | Browser storage holds explicit preferences and up to three dated shortlists per demo shopper on this origin. |
| Ask for a recommendation | The [Pages Function](../public-demo/functions/api/advise.js) filters candidates and routes ranking through Cloudflare AI Gateway to Gemma 4 on Workers AI. It accepts only eligible IDs. Prices come from the catalog. | The question, profile ID and structured preferences are sent to Cloudflare. Gateway logs contain request metadata with payload collection disabled. D1 stores quota counters only. |
| Reach a limit or encounter a model error | The browser applies local catalog rules and labels the result. | D1 stores counters by UTC day and bucket. Addresses on the same network may share a quota. |

The public version does not expose the local FastAPI routes, customer histories, MongoDB, model gateway, traces or private deployment settings. The public demo illustrates product discovery. Use the local system for a full agent walkthrough.

**How to release changes.** From `public-demo/`, run `node --test test.mjs` and then `wrangler pages deploy site --project-name plantis-mara --branch main`. The Pages production bindings are `AI` (Workers AI) and `QUOTA` (D1, `plantis-mara-quota`, [schema](../public-demo/quota.sql)). Deploy from this directory so Wrangler finds the sibling `functions/` folder. Never publish the repository root. For rollback, choose a known-good production deployment in Cloudflare Pages and verify a sample chat afterward.

#### Hosting alternatives considered

The local [Compose stack](../compose.local.yaml) has eight containers and a separate model server. I tested a static Next.js export in a temporary copy with the backend rewrite removed. The build produced a 13 MB output directory with a chat page. It contained neither the catalog records nor the API. The [storefront](../frontend/app/components/Storefront.tsx) requests jackets at runtime. A successful frontend build alone would leave visitors without products or answers.

| Component | Low-cost public option | What changes |
|---|---|---|
| Storefront | [Netlify Next.js](https://docs.netlify.com/build/frameworks/framework-setup-guides/nextjs/overview/) or static assets | Ship a curated, cleared demo catalog. Keep the cart and saved items in the visitor's browser. |
| FastAPI and three ADK agents | [Vercel supports FastAPI](https://vercel.com/docs/frameworks/backend/fastapi) as a function. [Netlify Functions](https://docs.netlify.com/build/functions/get-started/) can implement a small TypeScript API. | A single recommendation endpoint can replace the multi-agent path for a simplified demo. Retaining the four Python processes requires separate hosting or a redesign of routing and service discovery. |
| MongoDB and Atlas Search | A read-only catalog file or a dedicated [Atlas Free cluster](https://www.mongodb.com/docs/atlas/reference/free-shared-limitations/) | The sample products occupy about 146 KB before indexes. A file supports filtering. Live Atlas queries require a separate database and server-side credentials. |
| LiteLLM, PostgreSQL and llama.cpp | A hosted model with a hard quota, or guided shopping without inference | The Mac's local model address cannot serve a cloud deployment. Keep full gateway logs and administrative tools private. |

**Cost decision.** The existing site uses a legacy Starter team. [Netlify's legacy rates](https://docs.netlify.com/manage/billing/billing-for-legacy-plans/legacy-pricing-plans/) include 100 GB monthly bandwidth and 300 build minutes, then charge $55 per additional 100 GB and $7 per additional 500 minutes. The team's API reports that [Netlify AI Gateway](https://docs.netlify.com/build/ai-gateway/overview/) is unavailable on its plan. [Vercel Hobby](https://vercel.com/pricing) excludes commercial use. Pro starts at $20 per month before additional usage and external services.

**Cloudflare cost controls.** The demo limits AI attempts to 10 per daily IP-derived bucket and 150 total per UTC day, with 280 input characters and 140 completion tokens per request. If the quota database is unavailable, the function skips inference. The limits apply to this application. [Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/) describes a shared allowance of 10,000 neurons per day. Other workloads, [function requests](https://developers.cloudflare.com/workers/platform/pricing/) and [D1 operations](https://developers.cloudflare.com/d1/platform/pricing/) can affect account usage. There is no account-wide spending guarantee.

## 4. Trace one shopping request

### Alice’s jacket search from browser to database and back

[Open the editable Excalidraw diagram](https://app.excalidraw.com/s/8fAwH215Qqk/8bqlpmT3hB9) · [View the local export](./mara-alice-search.png)

![Alice’s query travels through FastAPI and the planner. Two specialists retrieve customer context and five search results. Three recommendations reach the storefront.](./mara-alice-search.png)

On 16 December, local session `d36ca4d2` took 32.5 seconds from the stored question to the stored answer. Here is how the seven model calls split the work.

1. **Before the first model call**, Next.js sends the question and selected user ID to [FastAPI](../backend/app/services/orchestrator.py). Python creates or reuses a session, appends the message, tracks progress and starts the ADK runner. It forwards the session ID for tracing.
2. **Calls 1–3**. [Planner](../backend/app/agents/planner_agent.py) selects Profile through an ADK AgentTool over A2A. Profile requests two Python tools, reads Alice’s preferences and reports size M, hiking interests and no saved facts. It returns the summary to Planner.
3. **Calls 4–6**. Planner asks Product for “waterproof rain jacket size M under $160”. Product calls [search_products](../backend/app/common/tools.py). Python cleans the category and builds this MongoDB aggregation, shown with the search expression abbreviated.

```js
[
  { $search: { /* text "waterproof rain jacket" across name, description and brand */ } },
  { $match: { $and: [{ size_options: "M" }, { category: "rain_jackets" }] } },
  { $limit: 5 },
  { $project: { _id: 0, search_text: 0 } }
]
```

The tool received `max_price=null` and `waterproof=null`. All five results happened to be waterproof. Product’s model response explicitly excluded the $169 and $199.95 jackets. A strict budget guarantee would require validating price in code. The existing optional price filter uses an inclusive upper bound.

4. **Call 7**. Planner writes the reply. FastAPI matches names in that reply to recorded search results. The [storefront](../frontend/app/components/Storefront.tsx) uses `recommendedNames` to order cards from its separately loaded rain-jacket catalog.

| Purpose | What this run used |
|---|---|
| Short-term context | MongoDB `sessions` holds the transcript. `adk_events` persists model context for later turns. |
| Long-term preferences | `users` stores Alice’s profile. `user_memory` had no learned facts. No memory write occurred. |
| Catalog knowledge | MongoDB Atlas Local searches `products` on the Mac. The local path uses text search. |
| Workflow state | `agent_state` records planning, executing, synthesizing and completion. |
| Observability | MongoDB `tool_invocations` recorded three calls. LiteLLM logged seven requests to local Qwen in PostgreSQL. SQL is used to inspect the gateway logs. |

### Compact agent sequence from the earlier run

![FastAPI calls PlannerAgent, which gets shopper context from ProfileAgent, asks ProductAgent for matches and returns three jacket recommendations to FastAPI.](./mara-agents.png)

[Open full-size diagram](./mara-agents.png) · [Edit in the private Excalidraw workspace](https://app.excalidraw.com/s/8fAwH215Qqk/8Vhd5pfmDYE)

**Read from top to bottom.** This sequence summarizes an observed local chat. Solid arrows show calls, loops group each specialist's tool work, and dotted arrows show results. FastAPI is the application entry point. The other three columns are the agents. The table below counts the individual model requests behind these interactions.

The local test asked for a waterproof rain jacket in size M under $160. The three recommended jackets matched the catalog constraints. The [MARA trace](http://127.0.0.1:3100/api/trace/e4701a93-ab90-4da0-8916-09afcce3f83a) recorded a completed workflow in **36.2 seconds**. PostgreSQL recorded **seven** successful model requests. MongoDB recorded **three** specialist tool invocations.

| Model request | Agent | What the model returned |
|---|---|---|
| 1 | Planner | A request to consult Profile |
| 2 | Profile | Two tool calls, `get_user_profile` and `get_user_memory` |
| 3 | Profile | A summary of customer context |
| 4 | Planner | A request to consult Product |
| 5 | Product | One tool call, `search_products` |
| 6 | Product | A summary of matching products |
| 7 | Planner | The shopper-facing answer |

One model response can request multiple tools. A later model call interprets their results. This explains the different counts. The seven requests are an observation from this turn, not a fixed workflow limit.

### Reproduce the check in DBeaver

Open **MARA LiteLLM Logs → Databases → litellm → Schemas → public → Views → mara_requests → Data**. The custom read-only view joins LiteLLM request logs to agent key aliases. Its `messages` column reads the saved request payload because the raw `messages` field was empty in the sampled rows. The view lives in the local PostgreSQL volume and is not provisioned by Compose.

```sql
SELECT time_sgt, agent, status, latency_ms,
       jsonb_path_query_array(response, '$.tool_calls[*].function.name') AS requested_tools,
       prompt_tokens, completion_tokens
FROM public.mara_requests
WHERE session_id = 'e4701a93-ab90-4da0-8916-09afcce3f83a'
ORDER BY time_sgt;
```

For another conversation, substitute its ID from [MARA Chat](http://127.0.0.1:3100/chat). Compare the same ID in [LiteLLM Logs](http://127.0.0.1:4000/ui/logs/). The [A2A client](../backend/app/common/a2a.py) forwards `X-Session-Id`, and the local model adapter forwards `litellm_session_id`. The [ADK session service](../backend/app/common/session_service.py) also uses A2A context IDs for remote agents. A chat session can span multiple turns, so use timestamps to isolate one turn. Use synthetic data because local gateway logs retain prompts and responses.

## 5. Architecture decisions I would test

- **Keep the current topology for teaching A2A.** The agent cards, remote calls and separate request histories make delegation observable. Keep the two specialist responsibilities even if their deployment changes.
- **Measure the value of the model calls.** The three recorded tool durations were 2 ms, 0 ms and 21 ms. Seven gateway requests totaled about 29 seconds. The first experiment should target repeated model calls. These measurements cover one local run and do not establish production performance.
- **Make memory ownership explicit.** Validate the authenticated shopper's right to read, change or reset memory at the service boundary before using real customer records. Separate agent keys identify callers at the gateway. They do not establish shopper identity.

**Proposed experiment, not yet run.** Compare today's three agents against one advisor calling the same profile and search functions directly. Keep Qwen, catalog, sample profile and hardware fixed. Run five fresh sessions per variant for each of two requests, resetting test memory between runs in an isolated dataset.

1. “Find a waterproof rain jacket in size M under $160.”
2. “I am buying a gift. Find a waterproof rain jacket in size M under $160. My own size is unchanged.”

Reject a variant if it invents a product, violates a filter or changes the shopper's size. For passing runs, compare median elapsed time, model calls and token counts. I would trial the simpler workflow if it preserves all checks and cuts median latency by at least 25%. That threshold is a proposed decision rule for this demo.

## 6. Does domain-driven design still apply to AI agents?

**Yes. Use the domain boundary to decide what a fact means and who can change it. Decide separately whether that work needs a reasoning agent.** In MARA, “find a size M jacket for a friend” gives Product a search constraint. It gives Profile no reason to change the shopper's saved size. That rule should hold whether one model or three handle the request.

| Guidance | What still applies to MARA | What to verify |
|---|---|---|
| [Fowler on bounded contexts](https://martinfowler.com/bliki/BoundedContext.html) (2014) and [Microsoft on domain analysis](https://learn.microsoft.com/en-us/azure/architecture/microservices/model/domain-analysis) (2026) | Define customer preferences and catalog availability independently. Agree on what crosses the boundary. | Can Product use a temporary size filter without gaining permission to update a profile? |
| [Anthropic on effective agents](https://www.anthropic.com/research/building-effective-agents) (December 2024) and [Google Cloud on agent design](https://docs.cloud.google.com/architecture/choose-design-pattern-agentic-ai-system) (reviewed November 2026) | Use a predictable sequence for known steps. Dynamic delegation earns its cost when the next step depends on the request. | How often does the planner need to change the prescribed order? Compare latency and answer quality using the experiment in section 5. |
| [Microsoft on agent orchestration](https://learn.microsoft.com/en-us/azure/architecture/ai-ml/guide/ai-agent-design-patterns) | Specialization can help when one agent struggles to choose tools or when permissions must differ. | Can a single advisor use narrowly scoped tools safely? Separate agents still need enforced access controls. |

**My recommendation for MARA.** Keep search and memory updates separate. Let the advisor search independently, ask the shopper before saving an ambiguous preference, and enforce write permissions in application code. Evaluate both the answer and the resulting memory. A correct jacket recommendation with an incorrect profile update still fails the test. These are proposed safeguards, not verified behavior of the demo.

## 7. Recommended reading order

The following sources cover different decisions. The mapping to MARA is my assessment. Dates are shown where the source provided them. Links were checked on 12 December 2026.

| Read | Primary source | Question to bring back to MARA |
|---|---|---|
| 1 | [MongoDB Atlas Architecture Center · Memory Data Layer for Multi-Agent Retail Advisor](https://www.mongodb.com/docs/atlas/architecture/current/solutions-library/retail-multi-agent-advisor/) | How do conversation history, durable preferences and product knowledge differ? Compare the reference search path with this Mac. |
| 2 | [AWS Prescriptive Guidance · Decompose by business capability](https://docs.aws.amazon.com/prescriptive-guidance/latest/modernization-decomposing-monoliths/decompose-business-capability.html) | Which retailer activities stay stable when technology changes? AWS recommends involving people who understand the business. |
| 3 | [Martin Fowler · Bounded Context](https://martinfowler.com/bliki/BoundedContext.html) · 15 Jan 2014 | When does the same term need different models? Try “size” across customer preferences and inventory. |
| 4 | [Microsoft Azure · Use domain analysis to model microservices](https://learn.microsoft.com/en-us/azure/architecture/microservices/model/domain-analysis) · updated 25 Feb 2026 | Which business rules belong together, and what information should cross the boundary? |
| 5 | [Microsoft Azure · Identify microservice boundaries](https://learn.microsoft.com/en-us/azure/architecture/microservices/model/microservice-boundaries) | Could one service change without a coordinated release? Microsoft advises broader initial boundaries when the split is uncertain. |
| 6 | [Google Cloud · Choose a design pattern for your agentic AI system](https://docs.cloud.google.com/architecture/choose-design-pattern-agentic-ai-system) · reviewed 13 Nov 2026 | Compare sequential execution with a coordinator that chooses the next step dynamically. How much freedom does MARA's planner need? |
| 7 | [Microsoft Azure · AI agent orchestration patterns](https://learn.microsoft.com/en-us/azure/architecture/ai-ml/guide/ai-agent-design-patterns) | Are instruction complexity, competing tools or permission requirements strong enough to justify multiple agents? |
| 8 | [OpenAI · A practical guide to building agents, pp. 14–18 (PDF)](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf#page=14) | Compare a tool-using agent with the manager pattern. MARA wraps remote specialists in `AgentTool` and keeps synthesis with the planner. |
| 9 | [Anthropic · Building effective agents](https://www.anthropic.com/research/building-effective-agents) · Erik S. and Barry Zhang, 19 Dec 2024 | Does dynamic delegation improve results enough to justify its latency? Use the workflow examples to design the comparison above. |
