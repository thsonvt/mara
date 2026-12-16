# MARA hands-on sprint for the PALO IT technical rounds

**15–19 December 2026 · 3 focused hours a day · synthetic customers only**

Your client wants shoppers to get reliable recommendations without exposing another shopper’s history. By Friday, show a reproducible answer, a controlled failure, an access decision and a tested release on AWS. Saturday is for rehearsal. These exercises come from the recruiter screen and the current checkout. The interview format is still unknown.

**How to practise** — Predict the result, write the first test yourself, implement the smallest change, then use Codex to challenge it. End each day with a two-minute explanation of one decision, the alternative, and what you measured. Save sanitized evidence locally. Keep raw traces and credentials private.

## Day 1 · Tue 15 Dec — Follow one request and fix a misleading metric

**30 min · Establish a baseline.** From the repo root, follow [LOCAL.md](../LOCAL.md) if the stack is stopped. Run these separately.

```sh
docker compose -f docker-compose.yml -f compose.local.yaml exec -T orchestrator python -m helpers.check_local
```

```sh
curl -fsS --max-time 10 http://127.0.0.1:3100/api/agents
```

The local check expects three users, 135 products and a $149 Torrentshell. Discovery should show Planner, Profile and Product. Neither check exercises a chat.

**Check the model separately, even when all containers are healthy.** Qwen runs through llama.cpp on the Mac, outside Docker.

```sh
curl -fsS --max-time 5 http://127.0.0.1:18383/health
```

Expect `{"status":"ok"}`. If the connection is refused, check `launchctl print "gui/$(id -u)/local.mara.qwen"`. If the service is missing, run the bootstrap command in [LOCAL.md](../LOCAL.md). A 503 during warm-up can be temporary. Repeat the health check before chatting. If chat still fails, compare the session ID with the gateway query below. A planner failure can produce a friendly reply with zero tool calls.

**45 min · Observe.** Open [local chat](http://127.0.0.1:3100/chat), select Alice and start a fresh session. Ask “Find a waterproof rain jacket in size M under $160.” Then ask “Which of those is cheapest?” Check product attributes and prices against the actual tool results. Record the tool rows after each turn, elapsed time, and the model calls for that session from the query below. Record any errors before trying another model.

```sh
docker compose -f docker-compose.yml -f compose.local.yaml exec -T gateway-db psql -U litellm < helpers/gateway_trace.sql
```

The query shows the latest 20 calls. Look at [chat and _finish_chat](../backend/app/services/orchestrator.py), [Planner](../backend/app/agents/planner_agent.py), [A2A session forwarding](../backend/app/common/a2a.py) and [tool audit](../backend/app/common/tools.py). Sketch Next.js → FastAPI → Planner → Profile and Product → MongoDB. Draw the separate model path through LiteLLM to llama.cpp. The planner instruction asks for profile first. Check whether the trace agrees. This is agent-to-agent communication (A2A). Explain where a tool server using MCP could fit.

**90 min · Build.** Write a small deterministic test with two tool events on turn one and one on turn two. [find_tool_invocations](../backend/app/common/mongo.py) currently selects by session. Keep the session total for existing callers and add a clearly named per-turn count. For a robust solution, propagate a turn ID through the same hops as the session ID and persist it on tool events. Check the [frontend contract](../frontend/app/lib/api.ts). If time is short, do the calculation in the test first and document why subtracting snapshots breaks with overlapping turns.

**15 min · Pass when** you can show counts of 2, 1 and 3 for the fixture and distinguish model requests, agent calls and tool executions. The successful workflow summary hard-codes three agent names. Never use it alone as evidence of execution.

## Day 2 · Wed 16 Dec — Enforce one security boundary

**30 min · Map risk.** Draw a line around the browser, orchestrator, private agents, database and gateway logs. Review both [OWASP Web Top 10 (2025)](https://owasp.org/Top10/2025/) and [OWASP LLM Top 10 (2025)](https://genai.owasp.org/llm-top-10/). Use the checklist below to mark each item tested, reviewed or deferred. Spend most of the day on access control and tool permissions.

**100 min · Build.** Use Python unittest with two synthetic principals and a fake repository. Start with chat continuation and trace reads. Resolve the principal from a trusted server dependency, overridden in tests. Check ownership before fetching history, appending messages or invoking the planner. Use a scoped database query. A profile picker, a model-supplied user ID and a session correlation header cannot establish identity. Keep the demo private until real authentication exists.

**35 min · Test the tool boundary.** In [update_user_memory](../backend/app/common/tools.py), enforce the same owner from trusted request context before writing. Test with a stubbed planner requesting a different synthetic owner. Verify that no write occurs. If trusted identity cannot reach the tool yet, disable writes for the lab and record that limitation.

**15 min · Pass when** the owner succeeds, a missing identity is rejected, another principal sees no trace and no mutation occurs. Show one failing test before the fix and the passing result after. List outstanding routes including profile, session list, star and memory reset.

| Web review prompts | LLM review prompts |
|---|---|
| A01 · Check resource ownership | LLM01 · Keep retrieved instructions from changing permissions |
| A02 · Inspect exposed ports and CORS | LLM02 · Minimize trace and gateway payloads |
| A03 · Review dependencies and image versions | LLM03 · Record model and gateway provenance |
| A04 · Protect secrets and transport | LLM04 · Validate facts before saving them |
| A05 · Validate search filters | LLM05 · Validate model-generated tool arguments |
| A06 · Draw trust boundaries | LLM06 · Limit which tools can write |
| A07 · Identify the authenticated caller | LLM07 · Keep secrets out of prompts |
| A08 · Verify deployed image digests | LLM08 · Scope retrieval if vector search is enabled |
| A09 · Record denials without payloads | LLM09 · Compare claims with the catalog |
| A10 · Return safe failures | LLM10 · Cap calls, time and token usage |

## Day 3 · Thu 17 Dec — Handle failure and build continuous integration

**75 min · Make a design decision.** Trace the orchestration pattern in Planner and the model adapter in [model.py](../backend/app/common/model.py). Then practise the Strategy pattern with the existing text and vector search functions in [tools.py](../backend/app/common/tools.py). In local text-only mode, a text failure can enter the vector fallback chain and repeat the same operation. Stub text search to raise, prove how often it runs, then select the text path once. Preserve the hosted fallback order and single audit event. A function is enough.

**30 min · Diagnose a bad answer.** Stub catalog unavailability. Distinguish “no matches” from “search unavailable” and check that the final reply invents no products. If the model ignores the error, document the gap and enforce a deterministic fallback before presenting a recommendation. Compare the [180-second frontend proxy](../frontend/next.config.ts) with the [600-second A2A client setting](../backend/app/common/a2a.py). Sketch one end-to-end deadline and explain why retrying a memory write could duplicate facts.

**60 min · Build CI.** Read [.drone.yml](../.drone.yml) for the existing Kanopy pipeline. Leave its targets untouched. In your own GitHub fork, create a pull-request workflow with Python 3.13, backend requirements, offline tests, and builds of both Dockerfiles. Run the tests from backend once tests exist.

```sh
cd backend && python -m unittest discover -s tests -v
```

Verify the run collected the expected tests. Build the backend once for its four entrypoints. Set the frontend build argument BACKEND_URL to the Compose orchestrator address. Keep provider credentials out of CI. Check all required files in a clean checkout. Several local files, including the Compose override and smoke helper, were untracked at planning time. Never stage the whole working tree or upload local.env.

**15 min · Pass when** a deliberate assertion failure blocks publication and a correction produces a green run. Save both run links. Explain how you separated model variability from regression tests.

## Day 4 · Fri 18 Dec — Release a private AWS sandbox and roll back

**30 min · Preflight.** Use one short-lived EC2 host with Docker Compose to reuse the service topology. Compare with ECS if independent scaling becomes necessary. Confirm the intended account and region against the console, your permissions, estimated compute, disk, network and model cost, a [budget alert](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html), and a teardown time. Alerts are not a spending cap.

```sh
aws sts get-caller-identity
```

```sh
aws configure list
```

**45 min · Prepare.** Use Terraform to plan one Systems Manager managed host, an instance role and a security group with no inbound access. Check outbound connectivity, image architecture and RAM. Bind the frontend to loopback and use [Session Manager port forwarding](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-sessions-start.html). Keep agents, databases and gateway private. Use fresh synthetic seed data. Never copy Mac volumes or credentials.

**45 min · Deliver.** In a trusted, manually approved GitHub Actions job, use [OIDC with an AWS role limited to your repo and environment](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws). Publish the tested backend and frontend images to your own ECR, record both digests and use Systems Manager to pull and start those digests. Keep the previous pair for rollback. Supply runtime secrets separately.

**30 min · Verify.** Local [LiteLLM](../litellm.yaml) points at the Mac’s llama.cpp. On AWS, configure a reachable approved model with tool support and validate one call first. Keep text-only search and check the seeded search index. Verify discovery, catalog and the same two-turn chat. Release a second revision, restore the first digest pair and repeat the checks. Record what actually passed. Without model access, demonstrate discovery and catalog only and label chat unverified.

**30 min · Clean up.** Review the Terraform destroy plan for lab resources only. Remove the lab, then check EC2, volumes, public IPs, ECR images, logs and any model resources for leftovers. If AWS prerequisites are missing, rehearse the two-version rollback locally and label AWS as planned.

## Day 5 · Sat 19 Dec — Rehearse two technical conversations

- **Round A, 45 min.** Walk through the two-turn trace, then diagnose an incorrect recommendation. Show what went into the tool, what came out, one failing test, your fix and the measured difference. Explain when a single deterministic workflow would be simpler than three agents.
- **Round B, 45 min.** A retailer expects ten times more reads during a sale. Sketch where you would measure latency and saturation first. Separate catalog reads from read-after-write requirements for memory. Discuss indexing, cache freshness, replica lag, model limits and rollback. Name one CloudWatch alarm and what you would do when it fires.
- **Client handoff, 15 min.** Give a 90-second demo, then state the remaining risks in plain language. Distinguish a local test, an AWS smoke check and a production deployment.

**Only three days?** Day 1 trace and test fixture, Day 2 ownership test and text failure fix, Day 3 CI and one private release if prerequisites are ready. Defer the full review, automated deployment and scaling exercise. Reserve time for teardown. If time is tight, keep the local rollback and explain the remaining AWS work honestly.

| Evidence to fill in | Before | After | Limit or next decision |
|---|---|---|---|
| Two turns, model calls, tools, tokens and elapsed time | | | |
| Ownership denials and rejected writes | | | |
| Search attempts and user-facing failure | | | |
| CI runs and release digests | | | |
| AWS smoke results, rollback and teardown | | | |
