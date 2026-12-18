# MARA migration to Aurora PostgreSQL Serverless v2

**Plan · 17 December 2026 · Singapore · repository baseline `ed16908`**

The [AWS environment guide](../environment/README.md) tracks the implementation. Use a separate data stack per environment. The synthetic exercises below apply to staging. Live AWS verification is pending.

Keep MARA's catalog, conversations and traces between 2–4 hour learning sessions. Run EKS only for exercises that need the agents, inference or Kubernetes. The first milestone is a saved conversation that survives deleting and rebuilding the lab, with evidence that database compute reached zero in between.

## What stays and what shuts down

| Lifetime | Proposed resources | How to verify |
|---|---|---|
| Between sessions | Separate `mara-staging-data` CloudFormation stack with a private VPC, DB subnets across two availability zones, encrypted Aurora Standard storage, one Serverless v2 writer and Secrets Manager credentials | Record cluster ID and schema version. Enable deletion protection, backups and snapshot retention on replacement or deletion. No public DB, NAT gateway or always-on proxy. |
| While learning SQL | A local AWS CLI or Python client calls the [RDS Data API](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/data-api.html) over authenticated HTTPS | Run a parameterized catalog query with EKS absent. Check that the writer wakes and later pauses. |
| While learning Kubernetes | Recreate `mara-lab` and its check stack, agents, Qwen, LiteLLM, gateway database, images and volumes | After teardown, verify both stacks are gone and `mara-staging-data` has the same cluster ID. |
| Local development | Keep Mac Compose and Atlas Local as the default and comparison baseline | Run the existing chat and search smoke tests without AWS credentials. |

**Why the Data API.** The [daily stack owns its VPC](../deploy/aws/lab.yaml#L25-L96), and [down deletes that stack](../deploy/aws/lab.sh#L155-L165). A separate data VPC lets us retain the current teardown and avoid a permanent peering connection. Use a distinct project tag and provisioning role because the [lab policy](../deploy/aws/access.yaml#L259-L364) can delete networking tagged `mara-lab`. Leave [LiteLLM's PostgreSQL volume](../deploy/aws/templates/data.yaml#L11-L15) disposable. Its gateway keys and logs reset each session.

The lab image contains Boto3 with `rds-data` support. Check this on a clean build because [backend requirements](../backend/requirements.txt#L1-L24) do not declare it directly. Start with the existing SDK. Measure API latency and payload sizes before committing the entire backend. If real events exceed the [64 KB row or 1 MiB response limits](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/data-api.troubleshooting.html) after projection and paging, revisit direct PostgreSQL connectivity and driver requirements before proceeding. Never truncate conversation history silently.

## Learning sessions

Each row is a 2–4 hour checkpoint. Carry unfinished work into the next session. EKS stays off through session 5.

| Session | Hands-on exercise | Evidence to keep |
|---|---|---|
| 1 · Local baseline | Capture a two-turn local chat, a filtered search, memory update/reset, starred session and trace. Extend the [catalog tests](../backend/tests/test_catalog.py#L8-L25) before moving database calls. Inventory existing Atlas, PrivateLink and lab resources read-only. | Sanitized expected responses, fixture counts and a list of resources and data to preserve. |
| 2 · Aurora only | Check billing and identity, provision the protected data stack, run a query, disconnect and measure pause and resume. | Engine version, cluster ID, zero-capacity sample, first-query latency and successful second query. |
| 3 · Catalog | Apply versioned SQL migrations, seed from the repository twice and port the Product search and catalog endpoints. | Both runs yield 135 unique products and 3 users. Record matching names, exact prices and query latency. |
| 4 · Conversation state | Port profile, memory, transcripts, agent state, tool calls and ADK event replay. Run contract tests with a separate test schema. | Two users remain isolated. Replaying a saved chat from a new process restores ordered context and trace. |
| 5 · Offline integration | Wire configuration, UI, IAM, Helm, build and teardown checks. Exercise failures with mocks. | All four deployment variants render as expected. A missing Aurora setting fails closed. No AWS calls in image unit tests. |
| 6 · First EKS run | Release Aurora mode directly. Ask for a waterproof jacket, follow up, star the session and record the ID. Tear down the lab. | Matching UI, API and database records, verified EKS removal and subsequent 0 ACUs. |
| 7 · Rebuild and scale | Recreate EKS, reopen the saved session, ask a follow-up, run the scaling exercise below and tear down again. | Same session and prior facts, fresh trace, separate scaling measurements and a second verified shutdown. |

## Implementation checklist

### Data and application

- [ ] **Assume a fresh synthetic lab.** Use [products](../helpers/data/products.json) and [users](../helpers/data/users.json). Check for data that exists only in Atlas before retiring anything. If history must move, freeze writes, export an encrypted backup, map BSON IDs and UTC timestamps, rehearse import into an isolated schema and reconcile counts, IDs, message order and sample traces before cutover. Keep the source intact.
- [ ] **Keep the storage choice explicit.** Select MongoDB or Aurora at startup in [config](../backend/app/common/config.py#L16-L18). Keep the existing MongoDB path. Move direct collection calls behind the existing business operations in [tools](../backend/app/common/tools.py#L68-L162) and [orchestrator](../backend/app/services/orchestrator.py#L294-L314). Use bound SQL parameters, short transactions and the existing thread offload for blocking calls. Fail visibly on database errors. Never redirect failed writes to the other store.
- [ ] **Make repeat runs safe.** Track schema versions and apply each migration once with a separate setup identity. Seed by unique product name and user ID without clearing existing state. Test concurrent writes, event replay, duplicate initialization and interrupted setup.

| Current records | PostgreSQL design and acceptance test |
|---|---|
| [Products and filters](../backend/app/common/tools.py#L68-L84) | Store price as exact numeric, name and category as text, sizes and attributes as structured fields. Rank full-text matches across name, description and brand. Apply filters before limiting to five and tie-break by name. The fixture has six waterproof `rain_jackets` in size M at or below $150 before text ranking. Test both size and eco filters, no results and exact prices. |
| [Users and memory](../backend/app/common/tools.py#L225-L290) | Store profiles as JSONB keyed by user ID. Append facts atomically and reset only the selected user's memory. |
| [Sessions and messages](../backend/app/services/orchestrator.py#L150-L158) | Keep one session per ID with user, model, timestamps and star flag. Store ordered message rows. Preserve HTTP 409 for shopper/model changes and the [latest 20 previews](../backend/app/services/orchestrator.py#L406-L441). |
| [Agent state and tool calls](../backend/app/common/mongo.py#L85-L169) | Upsert one current state per session, clear stale errors on retry and append tool calls including latency and errors. Compare the trace JSON keys and ordering on success and failure. |
| [ADK events](../backend/app/common/session_service.py#L63-L91) | Persist complete events as JSONB by app, user and session with timestamp and stable tie-breaker. Test latest-N, time filtering, listing, deletion and partial-event exclusion. Update [orchestrator](../backend/app/services/orchestrator.py#L52-L58) and [all three agent runners](../backend/app/common/session_service.py#L213-L235). |

Keep [text-only search](../deploy/aws/templates/app.yaml#L14-L20) for the first release. Compare relevance with representative queries rather than requiring identical Atlas scores. Defer pgvector, embeddings and reranking until the baseline passes.

### AWS and release

- [ ] Confirm account, MFA role, Singapore region, credit eligibility and expiry, billing alerts and teardown owner. Verify the selected PostgreSQL version supports both [Data API in Singapore](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Concepts.Aurora_Fea_Regions_DB-eng.Feature.Data_API.html) and [auto-pause](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-serverless-v2-auto-pause.html). Set **0–4 ACUs**, 300 seconds idle and no readers. Allow for a typical 15-second wake-up. Retry a cancelled `DatabaseResumingException` with bounded backoff. Reconcile uncertain writes before retrying.
- [ ] Give the local learner and workloads scoped [Data API and secret permissions](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/data-api.access.html). Use service-specific SQL grants and [EKS Pod Identity](../deploy/aws/lab.yaml#L149-L182). Keep schema administration and master credentials out of pods. Restrict role passing and trust to the intended cluster, namespace and service accounts. Test denial of unrelated secrets, DDL and cross-role writes.
- [ ] Add an Aurora deployment choice alongside local and Atlas. Update [values](../deploy/aws/values.yaml#L18-L19), [app](../deploy/aws/templates/app.yaml#L1-L20), [agents](../deploy/aws/templates/agents.yaml#L37-L49), [data](../deploy/aws/templates/data.yaml#L11-L15), [validation](../deploy/aws/verify.py#L95-L108) and [release state](../deploy/aws/lab.sh#L218-L233). Keep the existing revision and mode lock. Skip the Atlas-only inference shortcut for Aurora. Render no MongoDB pod, URI or Atlas secret in Aurora mode. Keep the gateway DB.
- [ ] Expose the active backend to the frontend at runtime. Correct the [chat badge and database tab](../frontend/app/chat/page.tsx#L461-L506), [trace](../frontend/app/components/TracePanel.tsx#L35), [profile](../frontend/app/components/CustomerTab.tsx#L100) and [document viewer](../frontend/app/components/MongoDocViewer.tsx#L44). Hide Atlas-specific explanations for Aurora. Verify both modes.
- [ ] Extend [offline checks](../deploy/aws/lab.sh#L11-L34) and [mocked guard tests](../deploy/aws/test-lab.sh#L1-L48) for local, Atlas, inference-only and Aurora. Cover wrong account, missing permissions, failed release, repeated teardown and rejection of data-stack deletion. Run backend unit tests, frontend typecheck/build, lint and CloudFormation validation. Keep real Data API tests separate from the [network-disabled build](../deploy/aws/lab.sh#L40-L52).

## Daily operating checklist

1. **Before starting**, choose the exercise and set an end reminder. Build locally before provisioning. For SQL days, leave EKS off. For cluster days, run the updated preflight, create the lab, release and connect. Time setup and reserve the last 30 minutes for shutdown, adjusting after the first measured run.
2. **While learning**, keep the catalog fixed. Try one, then four concurrent catalog clients for five minutes each. Record p95, errors, writer `ServerlessDatabaseCapacity` and cluster `VolumeBytesUsed`. Then run the same chat prompt at those concurrency levels and compare agent replicas and Qwen queue depth. If capacity stays flat, report that result. A small catalog may never force scale-up.
3. **Before leaving**, save sanitized measurements and session IDs, stop traffic, close query clients and use the verified lab teardown. Check stack deletion, EKS, workers, EBS, ECR and any endpoints. Confirm [CloudWatch capacity](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-serverless-v2-administration.html) reaches zero after the idle window. Check open sessions and polling if it stays awake. A reminder or billing alert cannot shut down the lab.

### Cost worksheet

Singapore estimates in USD before credits. Use the [three-worker lab estimate](../deploy/aws/README.md#L78-L82) of about $0.50/hour and the [Aurora Standard rate](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonRDS/current/ap-southeast-1/index.csv) of $0.20 per ACU-hour. Assume one average active ACU and no compute during successful pauses.

| Active time | Aurora compute only | Aurora plus three-worker lab |
|---|---:|---:|
| 2 hours | $0.40 | $1.40 |
| 4 hours | $0.80 | $2.80 |
| 20 sessions of 2–4 hours, EKS every time | $8–16 | $28–56 |

**The seven sessions cost an estimated $4–8 in active infrastructure** for three Aurora-only sessions and two combined sessions. Sessions 1 and 5 assume no new running compute. Count actual time from creation through deletion, including [image uploads](../deploy/aws/lab.sh#L235-L250) and shutdown. An extra 30 minutes at the combined rate adds about $0.35 per run.

Add storage ($0.11/GB-month), I/O, backups, secrets, Data API requests, registry, logging, transfers, Fargate, optional Bedrock and any fourth worker. The ACU ceiling limits capacity. It cannot cap the bill. Reconcile the first run against billing once charges appear.

## Rollback and retirement

If search results, conversation ownership, traces, pause or teardown checks fail, stop the rollout. Preserve Aurora writes and diagnostic evidence, then return to the local MongoDB baseline. For EKS rollback use a fresh release with the previous verified mode and revision. The stores do not synchronize. Reconcile new writes before switching any shared users back.

After both teardown cycles pass, review any remaining Atlas cluster, backups and PrivateLink endpoints against the [separate cleanup procedure](../deploy/README.md#L84-L92). Retire only identified lab resources after backup verification and explicit authorization. Check both bills. Keep final Aurora deletion separate from daily shutdown.
