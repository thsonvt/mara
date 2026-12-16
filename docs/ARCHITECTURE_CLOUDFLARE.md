# MARA on Cloudflare

[Open the Plantis demo](https://demo.plantis.dev/mara) · [Local Qwen architecture](./ARCHITECTURE.md) · [Public source](../public-demo/)

**Production snapshot · 12 December 2026 · [Pages deployment d025c126](https://d025c126.plantis-mara.pages.dev/mara)**

A shopper can describe a trip, compare jackets and try a size before adding an item to a demo cart. The browser handles shopping. **Cloudflare Workers AI runs Google Gemma 4** to rank matching jackets and explain the trade-offs. The public demo makes at most one inference call per question and can still produce a shortlist without AI.

**Gateway status.** The [production handler](../public-demo/functions/api/advise.js) routes each model call through Cloudflare AI Gateway using the `default` gateway and the metadata tag `app=plantis-mara`. The local LiteLLM proxy is separate. [Section 6](#6-cloudflare-ai-gateway) explains how to match a storefront answer to a Gateway log.

## 1. Four views of the public demo

| View | Local MARA | Public Plantis demo |
|---|---|---|
| Technology | Next.js, FastAPI, Google ADK, MongoDB, LiteLLM and PostgreSQL | HTML, CSS and JavaScript, a Pages Function, AI Gateway, Workers AI and D1 |
| Domain | Customer preferences, long-term memory and discovery across 135 sample products | Three synthetic shopper profiles, saved preferences and past shortlists across six fictional jackets |
| Agent behavior | Planner delegates to Profile and Product over A2A. Qwen3 4B runs in llama.cpp. | Code applies known filters. Gemma ranks candidates and explains its selection. There are no separate planner or specialist services. |
| Deployment | Eight Docker containers plus a model server on the Mac | One Pages project with two managed bindings. Visitors need no connection to the Mac. |

### Technology and request flow

```mermaid
flowchart TD
  Q["Shopper asks for a jacket"] --> B["Browser checks size, budget and material"]
  B -->|No matches| N["Suggest changing the criteria"]
  B -->|Candidates| F["POST /api/advise"]
  F --> V["Validate input and recheck catalog IDs"]
  V --> D{"D1 allows this attempt?"}
  D -->|Yes| GW["AI Gateway · default"]
  GW --> AI["Workers AI runs Google Gemma 4"]
  D -->|No or unavailable| R["Browser ranks by catalog rules"]
  AI --> C{"Usable advice and eligible IDs?"}
  C -->|Yes| S["Display up to three picks with catalog prices"]
  C -->|No| R
  R --> S
```

The diagram follows valid shopping requests. Invalid input receives an HTTP error. The browser also falls back to its own ranking if the network fails or its 12-second wait expires. The timeout limits the shopper's wait. An inference already in progress may still consume quota.

## 2. Business responsibilities and data

Consider a gift request for a waterproof jacket in size M under $160.

| Decision | Owner | Boundary |
|---|---|---|
| Which jackets qualify? | [Shared catalog and filter rules](../public-demo/site/mara/catalog.js) | Recognized sizes, price phrases and recycled-material terms restrict the eligible set. “Under” excludes the exact limit. These rules cover a limited vocabulary. |
| Which options best suit the trip? | [Gemma through the Pages Function](../public-demo/functions/api/advise.js) | The model receives the current question, effective shopper preferences and eligible product details. The function discards unknown IDs, removes duplicates and keeps up to three. It cannot verify every claim in the explanation. |
| What price and size does the shopper see? | [Storefront](../public-demo/site/mara/store.js) | Cards use catalog values. A sample size does not guarantee inventory. No order or payment is submitted. |
| What carries into the next question? | Browser tab | Follow-ups containing phrases such as “which one” can reuse the previous shortlist IDs. The model receives no full transcript. A gift size never updates a customer profile. |

### Demonstrate personalization

1. In **Shop as**, switch between Alice Chen, Bob Martinez and Carol Kim. Ask each shopper’s first suggested question about the next hiking trip. In an isolated test using the real Gateway and Gemma, Alice led with Canyon Cielo for storm protection, Bob with Harbor Watertight for price and Carol with Rainier Ridge for recycled fabric and ventilation. Rankings can vary.
2. As Alice, choose **Remember I prefer lightweight jackets.** Start a new chat, then repeat the hiking question. Harbor Watertight became the first pick in both the Gemma test and the public catalog fallback. An explicit size or price in a new question overrides the usual default. Recognized gift requests skip personal defaults and history updates.
3. Refresh on the same browser and origin. Select the same shopper. Ask **What did you recommend last time?** or open **Memory** to revisit one of the last three shortlists. Use **Forget** to clear that shopper’s learned preferences and episodes.

[Browser memory](../public-demo/site/mara/memory.js) stores a size, budget or priority when a supported “Remember” instruction is used, plus timestamps and product IDs for up to three prior shortlists. Recall is local. The next ranking request sends the profile ID and structured preferences to the function. No transcript is sent. This illustrates MongoDB MARA’s memory concepts using browser storage. Anyone sharing the browser can switch profiles. Data does not sync across devices, browsers or hostnames.

The storefront keeps the cart, saved items and visible conversation in tab memory. **Clear chat** resets the conversation and recommendations. Refreshing the page also clears the cart and saved items. D1 stores daily usage counters. The application does not write prompts, answers or raw IP addresses to D1. Live questions still go to Cloudflare for processing.

## 3. Deployment and environments

```mermaid
flowchart LR
  L["Plantis website on Netlify"] -.->|Visitor link| U["demo.plantis.dev/mara"]
  U --> P["Cloudflare Pages · plantis-mara"]
  P --> S["Static storefront and catalog"]
  P -->|Only /api/advise| F["Pages Function"]
  F -->|QUOTA| DB[("D1 · plantis-mara-quota")]
  F -->|AI binding| G["AI Gateway · default"]
  G --> M["Workers AI · Gemma 4"]
```

The dotted link is the intended landing-page entry point. The landing site has an independent release cycle. Namecheap points `demo` to `plantis-mara.pages.dev` by CNAME. [Pages routing](../public-demo/site/_routes.json) sends only the advisor path to the function. The [root redirect](../public-demo/site/_redirects) opens `/mara`.

| Deployment surface | What it contains |
|---|---|
| [Static site](../public-demo/site/) | [Page](../public-demo/site/mara.html), styles, sample products and jacket images. No access to local customer profiles or internal trace endpoints. |
| [Function](../public-demo/functions/api/advise.js) | Same-origin JSON POST handler. Accepts a question of up to 280 characters and valid catalog indexes in a body of up to 1,536 bytes. The origin check is not user authentication. |
| `AI` | Workers AI binding for `@cf/google/gemma-4-26b-a4b-it`. Google created the model. Cloudflare serves inference. No separate Google Gemini API key is used. |
| `QUOTA` | D1 binding for [the quota table](../public-demo/quota.sql). The application reserves an attempt before invoking the model. |

The public release uses direct upload from [public-demo](../public-demo/). The local project's Drone and Helm staging and production files do not control it. Release and rollback commands are in [the deployment runbook](./ARCHITECTURE.md#34-hosting-a-public-plantis-demo). Verify bindings separately before using a preview environment.

## 4. Trace one shopping request

> Find a waterproof jacket in size M under $160.

```mermaid
sequenceDiagram
    participant B as Browser
    participant F as Pages Function
    participant D as D1
    participant A as AI Gateway
    participant G as Workers AI
    B->>F: Question, profile and catalog IDs
    F->>F: Four eligible jackets
    F->>D: Reserve visitor and global attempts
    D-->>F: Allowed
    F->>A: Question, preferences and candidates
    A->>G: Run Gemma 4
    G-->>A: Ranked IDs and advice
    A-->>F: Result and log ID
    F-->>B: Validated shortlist in AI mode
    B->>B: Attach names, prices and images
```

In a synthetic Gateway test before the shopper update and an isolated quota database, four jackets qualified. Summit Traverse exceeded the budget and Fern Creek lacked size M. The live response selected Canyon Cielo ($135), Harbor Watertight ($79.95) and Rainier Ridge ($129). Midnight Drift ($149) also qualified. Eligibility and the model's top three are different results.

### Reproduce the check

1. Open [the demo](https://demo.plantis.dev/mara) and submit the question above. In the browser's Network panel, open the `advise` request and inspect `mode`, `picks` and `advice`. A successful model answer displays **Live AI · Catalog prices**. Ranking can vary.
2. Ask for a jacket under $50. No sample item qualifies. The browser should display a no-match message without sending a model request.
3. Run `cd public-demo && node --test test.mjs` from the repository root. The [tests](../public-demo/test.mjs) cover constraints, request validation, model fallback, Gateway routing, metadata-only logging options and daily limits using local SQLite and a simulated model.

For an aggregate usage check, run this from `public-demo/` with an authorized Cloudflare CLI session.

```sh
wrangler d1 execute plantis-mara-quota --remote --command="SELECT day, calls FROM quota WHERE bucket = 'global'"
```

This gives the last active UTC day and its reserved attempts. A failed model call can count. There is no per-conversation transcript or token breakdown in this table. The local DBeaver view covers local traffic only.

## 5. Cost, reliability and what to test

- **Daily controls.** The function allows 10 attempts per IP-derived bucket and 150 globally per UTC day. Shared networks and hash collisions can share a bucket. Each counter update is atomic. A visitor attempt can be consumed even when the subsequent global check refuses the request.
- **Bounded inference.** Each call requests JSON and caps output at 140 completion tokens. The [Workers AI allowance](https://developers.cloudflare.com/workers-ai/platform/pricing/) is measured in neurons across the account. The application's request limits do not guarantee an account-wide bill of zero.
- **Fallback.** If quota is unavailable, model output is unusable or the request fails, the browser uses keyword overlap and price. The UI labels this **Catalog rules only**. For an unrelated question, the current fallback can still suggest jackets.
- **Next evaluation.** Compare live ranking with the rules-only shortlist for the same hiking, commuting and gift requests. Measure constraint violations, unsupported claims, time to the first useful result and fallback frequency. Treat an invented feature or a budget violation as a failure.

## 6. Cloudflare AI Gateway

**Find a request.** Open [Cloudflare AI Gateway](https://dash.cloudflare.com/?to=/:account/ai/ai-gateway) in the account that owns the Pages project. Choose **default → Logs**. Refresh the storefront and submit a shopping question. Expand **Gateway request ID** beneath the answer and match it to the log. The browser Network panel also shows this ID in the `cf-aig-log-id` response header on `POST /api/advise`.

```mermaid
flowchart LR
  F["Pages Function"] -->|One ranking request| A["AI Gateway · default"]
  A -->|Inference| W["Workers AI · Gemma 4"]
  A -->|Metadata only| L["Gateway logs"]
  F -->|Response header| B["Browser · Gateway request ID"]
```

The [AI binding](https://developers.cloudflare.com/ai-gateway/usage/worker-binding-methods/) provides both routing and the returned log ID. The third argument of `env.AI.run` selects the gateway, skips the cache and tags the request. The [payload collection header](https://developers.cloudflare.com/changelog/post/2026-03-17-collect-log-payload-header/) disables storage of request and response bodies in Gateway logs. Cloudflare still processes the question for inference.

| Evidence from the isolated test on 12 December 2026 | Value |
|---|---|
| Gateway log ID | `01a26a89-ff7c-761e-b6ce-1d629d2ed71d` |
| Time | 21:55:58 Singapore time (13:55:58 UTC) |
| Model and tag | `@cf/google/gemma-4-26b-a4b-it`, `app=plantis-mara` |
| Gateway result | HTTP 200, 1,228 ms, 277 input tokens, 46 output tokens |
| Payload collection | `collect_log_payload=false` |

The measurement covers one Gateway request, excluding browser rendering. The test used the real Cloudflare binding with a local D1 instance. A log is one model call. It does not include the browser's catalog filtering or D1 operations.

**Missing logs.** Requests from before the routing change are not backfilled. No matching items or a quota rejection prevents inference. A browser timeout or rejected model output can still leave a Gateway log if inference already started. Check the timestamp and model when the browser received no ID. Local Qwen traffic remains in LiteLLM.

## 7. Reference links

- [Cloudflare Pages custom domains](https://developers.cloudflare.com/pages/configuration/custom-domains/) explains the external CNAME and certificate validation.
- [Pages Functions bindings](https://developers.cloudflare.com/pages/functions/bindings/) explains how the function receives Workers AI and D1.
- [Gemma 4 model contract](https://developers.cloudflare.com/workers-ai/models/gemma-4-26b-a4b-it/) describes the hosted model and request fields.
- [MongoDB's MARA blueprint](https://www.mongodb.com/docs/atlas/architecture/current/solutions-library/retail-multi-agent-advisor/) describes the specialist agents and shared memory in the reference implementation.
