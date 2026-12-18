# MARA on AWS · private lab

**Prepared for local validation.** This directory does not change the Mac stack. Deployment incurs AWS charges. Read the [infrastructure requirements and teardown steps](aws/README.md) first. Use a dedicated lab account or a temporary deployment role and a fresh kubeconfig. Never reuse the Mac database, gateway passwords or Bedrock token.

## Architecture

The scaling lab uses [Atlas Infinite](#atlas-infinite) with `MONGODB_MODE=atlas`. The default `local` chart setting keeps the disposable in-cluster database for smoke tests and omits Atlas elasticity. Neither mode changes Mac Compose.

The [Aurora PostgreSQL migration plan](../docs/AURORA_MIGRATION.md) covers the Aurora Serverless v2 option with persistent data and disposable 2–4 hour EKS sessions.

```mermaid
flowchart TB
  Browser[Mac browser] -->|private tunnel| UI[Next.js]
  subgraph EKS[EKS on 3–4 EC2 workers]
    UI --> API[FastAPI]
    API --> P[Planner · 1–2 pods]
    P --> F[Profile · 1–2 pods]
    P --> R[Product · 1–4 pods]
    P & F & R --> G[LiteLLM]
    G --> DB[(PostgreSQL on EBS)]
    G --> S[Qwen Service]
    S --> Q[llama.cpp · 1–2 CPU pods]
    Metrics[Metrics Server] --> HPAs[Three agent CPU autoscalers]
    HPAs -.-> P & F & R
    Q -->|active and waiting requests| Prom[Prometheus]
    Prom --> KEDA[KEDA · inference autoscaler]
    KEDA -.-> Q
  end
  API & P & F & R --> EP[PrivateLink]
  EP --> A[Atlas Infinite · M10–M20]
  A --> Store[(Managed storage · 10 GB lab ceiling)]
  G -->|Pod Identity| B[Bedrock · Nova or Haiku]
  ECR[Private ECR] --> Check[ECS Fargate · one-off release check]
  ECR --> EKS
```

## Defending the three scaling decisions

| Workload | Controller and starting bounds | Evidence that matters |
|---|---|---|
| Data | [Atlas policy](atlas/README.md) scales database compute M10–M20. Managed storage grows independently to the lab cap. | Read and write p95, connections, search latency, data size, sustained CPU and the Atlas activity feed |
| Agents | One Kubernetes [HPA](aws/templates/autoscaling.yaml) per role. Planner 1–2, Profile 1–2, Product 1–4. Each defaults to 65% of its own 250m CPU request. | Per-role CPU, concurrent requests, tool latency and errors. A role waiting for inference may use little CPU. |
| Inference | KEDA owns the Qwen HPA, 1–2 pods. Prometheus measures active plus waiting requests. Each pod starts with one slot. AWS manages Bedrock capacity separately. | Per-pod busy slots, deferred requests, time to first token, tokens per second, end-to-end p95 and Bedrock throttles |

**Worker capacity.** Install the [Cluster Autoscaler](aws/README.md) after the base stack. Pending pods can trigger a fourth EC2 worker. Worker capacity and pod count have different limits. The three agent roles cannot share a worker. Additional replicas of one role can share a worker. Qwen prefers a spread across hosts but shares the CPU pool. The configured ceilings do not guarantee schedulability, especially during rollouts. ECS only runs the image check.

**Inference routing.** LiteLLM calls one internal Qwen Service. Kubernetes distributes connections to ready endpoints. A reused HTTP connection can keep going to one pod. Measure per-pod load under concurrent chats. The [llama.cpp metrics](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) endpoint exposes active and deferred requests. The [Prometheus deployment](aws/templates/prometheus.yaml) discovers ready pods through headless DNS and scrapes them every five seconds. The [KEDA Prometheus scaler](https://keda.sh/docs/2.21/scalers/prometheus/) reads their total demand. It cannot redistribute requests already queued at a pod. Check per-pod traffic before assuming a new replica takes load. [Bedrock quotas](https://docs.aws.amazon.com/bedrock/latest/userguide/quotas.html) remain independent. A Qwen replica cannot absorb a Bedrock throttle automatically.

**How the queue drives scaling.** The target per pod equals `qwen.slots + qwen.queuedPerReplica`. With one slot and zero queue allowance, one running request and one waiting request give a target of two replicas. Additional demand queues at the two-pod lab limit. Counting active work prevents the signal from vanishing as waiting requests start running. The HPA respects its bounds, tolerance, sample interval and five-minute downscale stabilization. A missing Prometheus series is an error, so investigate a missing metric instead of treating it as an idle queue. The Prometheus store is ephemeral. It scrapes only Qwen and retains two hours of metrics. No chat payloads are required.

**Whiteboard exercise.** During a sale, chat volume grows tenfold. First define the latency and correctness targets with the customer. Compare isolated catalog reads with full chats, then vary only concurrency at a fixed model and prompt. Watch each HPA and actual ready pods, worker placement, gateway traffic per endpoint and Atlas tier events. Verify names, prices and cross-session isolation at every step. Check that capacity falls again after traffic drops. A short run cannot prove Atlas scale-down. Do not infer a throughput gain from a single response time.

Tune [values.yaml](aws/values.yaml) independently. For example `--set agents.product.max=6,agents.profile.targetCPU=50,qwen.max=2,qwen.slots=2` changes four settings. Extra slots share a context pool and CPU. Recheck context size before increasing slots. Kubernetes computes CPU utilization relative to requests and stabilizes scale-down for five minutes in these policies. See [HPA behavior](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/).

## Qwen on the lab workers

On EKS, a direct single-category lookup takes a shorter route through the same A2A services. The planner asks Profile for preferences and memory and Product for filtered Atlas results. Qwen ranks that small list once. MARA takes names, descriptions and prices from the verified products. A model response without a valid ranking uses the search order. Multi-category requests, comparisons, memory updates and Bedrock calls retain the original agent workflow. Their latency can be substantially higher.

The CPU lab limits gateway generations to 192 tokens with no gateway retries for Qwen. The direct rank call asks for 12 tokens. EKS allows 630 seconds for the storefront proxy and agent pod termination so that a 600-second agent call can finish. A new replica serves new requests and cannot move an existing generation.

## Atlas Infinite

Choose `mongodbMode=atlas` for a **fresh release** backed by an existing Atlas Infinite cluster. The chart omits the MongoDB StatefulSet, its Service and its volume claim. LiteLLM still needs PostgreSQL and its EBS volume. This changes only the EKS configuration. Changing the switch does not migrate data, create Atlas resources, or establish private networking.

```mermaid
flowchart LR
  subgraph compute["EKS on EC2 · application compute"]
    API[FastAPI] --> P[Planner]
    P --> F[Profile]
    P --> R[Product]
  end
  API & P & F & R --> EP[AWS PrivateLink]
  subgraph atlas["MongoDB Atlas Infinite · AWS Singapore"]
    EP --> DB[Database compute · primary and standby]
    DB --> Store[(Shared managed storage)]
  end
  P & F & R --> L[LiteLLM]
  L --> Q[Qwen on EC2 or Bedrock]
  L --> PG[(PostgreSQL · gateway logs)]
```

**Before install**

1. Follow the [Atlas Infinite provisioning and readback steps](atlas/README.md). Confirm preview access and a separate Atlas cost limit. Choose AWS Singapore in the [region table](https://www.mongodb.com/docs/atlas/reference/amazon-aws/). Start with one primary/standby pair, no extra readers and a small bounded [compute scaling range](https://www.mongodb.com/docs/atlas/cluster-autoscaling-compute-infinite/), for example M10–M20. Validate the actual price before provisioning.
2. Set up [AWS PrivateLink](https://www.mongodb.com/docs/atlas/security-cluster-private-endpoint/) between the lab VPC and the Atlas project. Use the Atlas private endpoint connection strings. Verify SRV DNS, TLS and database access from the workload network. Do not reuse the Mac URI or its direct connection flag.
3. In a dedicated empty lab database named `mara`, use a separate setup identity for [seeding](../helpers/seed.py) with `MARA_TEXT_ONLY=1`. Verify the 135 sample products, three synthetic users and a queryable `product_text_index`. [MongoDB Search is supported](https://www.mongodb.com/docs/search/deployment/feature-compatibility/?deployment-type=atlas). Avoid copying live sessions. Skip the in-cluster seed and local-only smoke test below.
4. Supply a Kubernetes Secret named `mara-atlas` in namespace `mara`. Each key (`orchestrator`, `planner`, `profile`, `product`) contains the corresponding role's complete MongoDB URI. Keep values out of Helm arguments, logs and Git. Each process uses [ADK events](../backend/app/common/session_service.py) and currently calls `create_index`. Profile also needs access to users, memory and the audit log. Product needs catalog search and audit writes. FastAPI uses session, state, profile, memory, catalog and trace routes. Test each identity separately. Separate credentials do not implement shopper authorization.
5. Set `export MONGODB_MODE=atlas` before the Helm command and keep this setting on future upgrades. Verify an Alice turn, chat resume, trace retrieval and an isolated memory update. Avoid rolling directly between backing stores while traffic is active. Keep the old store intact for rollback.

**What should scale?** For catalog traffic, measure search latency, index load, database CPU and connections as Product replicas increase. Each Python process has its own connection pool. Keep session and memory reads on the primary for read-after-write behavior. Trial additional read-only nodes only for eligible reads using an explicit read preference. For storage growth, monitor events and traces, define retention and alert before reaching a storage cap. For slow inference, measure LiteLLM and Qwen queue time independently. See the [Atlas architecture](https://www.mongodb.com/docs/atlas/infinite/atlas-infinite-architecture/).

**Cleanup**. Atlas [compute, storage and backups](https://www.mongodb.com/docs/atlas/billing/atlas-infinite-costs/) have their own charges. PrivateLink also incurs AWS charges. Remove only lab-owned endpoints and secrets, preserve required data and check both bills. EKS teardown does not stop Atlas billing. Remove the lab endpoint before deleting the VPC.

## Validate without creating AWS resources

From the repository root with Helm, Docker and the existing local backend image available, run these checks.

```sh
helm lint deploy/aws --set backendImage=backend,frontendImage=frontend,qwenImage=qwen --set-file routes=litellm.yaml
helm template mara deploy/aws -n mara --set backendImage=backend,frontendImage=frontend,qwenImage=qwen --set-file routes=litellm.yaml | docker run --rm -i --network none -v "$PWD/deploy/aws/verify.py:/verify.py:ro" mara-backend:local python /verify.py
helm template mara deploy/aws -n mara --set backendImage=backend,frontendImage=frontend,qwenImage=qwen,mongodbMode=atlas --set-file routes=litellm.yaml | docker run --rm -i --network none -v "$PWD/deploy/aws/verify.py:/verify.py:ro" mara-backend:local python /verify.py --atlas
```

Test the PromQL demand signal against idle, queued, cross-pod, drained and missing samples. This checks the expression independently of scheduling and replica startup.

```sh
docker run --rm --network none -v "$PWD/deploy/aws:/check:ro" --entrypoint /bin/promtool prom/prometheus@sha256:a6f2ddb4d32d78318cb4b13444db5bc15121785be19b74599ae1067a9a20761c test rules /check/queue.test.yaml
```

## Run the Singapore lab when ready

Use [lab.sh](aws/lab.sh) from the repository root. The default action checks both Kubernetes database modes and lints the CloudFormation templates. Nothing runs on a schedule. The script builds from a clean Git revision, uses a dedicated kubeconfig under `~/.aws/mara-lab-<account>/` and checks the MFA deployment role against the default account. It never changes the default Kubernetes context. Keep that state directory until deletion succeeds.

**Offline checks and local image preparation** require Bash, Git, Python 3, Docker with Linux amd64 build and emulation support, Helm and cfn-lint (or a cached uvx copy). The checks use the existing local MARA backend image for PyYAML. Set `MARA_MODEL_DIR` if the verified Qwen GGUF is outside its usual Mac folder. The build reads only committed source and that single model file. It neither logs in to ECR nor uploads images.

```sh
./deploy/aws/lab.sh check
./deploy/aws/lab.sh build
```

**Before the paid run** review [costs and IAM setup](aws/README.md). Confirm the cluster name and Project tag are unused, all operator tools are installed (AWS CLI, kubectl, jq and curl), the account budget is acceptable and the operator can stay available for cleanup. The CLI session lasts at most one hour. Enter the next MFA code directly in Terminal when needed. The AWS budget alert and the 45-minute creation timeout do not stop a successfully created lab. Set a separate teardown reminder and allow time for deletion.

Run `./deploy/aws/lab.sh preflight` for a read-only readiness check. If the worker export is missing, [update the existing access stack](aws/README.md#updating-an-existing-access-stack) before retrying.

**Only when ready to incur charges**, run the next commands individually. Review the displayed account and IPv4 /32 before confirming `up`. Each command uses the Singapore region and the `mara-lab` profile.

```sh
aws sts get-caller-identity --profile mara-lab
./deploy/aws/lab.sh up
./deploy/aws/lab.sh status
```

The first stage creates the CloudFormation stack and hands worker capacity to Cluster Autoscaler. It does not run the application. The commands in [the infrastructure guide](aws/README.md) are the manual equivalent. Do not run them a second time. If provisioning fails, inspect stack events and wait for rollback before retrying. Preserve the run directory for recovery. Use `./deploy/aws/lab.sh status` to see the original failure even after deletion. For a failed initial launch, the next confirmed `up` archives the prior record only after verifying its stack ID and DELETE_COMPLETE status. An active or released stack still blocks a retry.

**Release** pushes the three private images, verifies immutable digests, runs backend tests in a Fargate task and installs Cluster Autoscaler, KEDA and the MARA chart. It initializes synthetic data and waits for the catalog index. The default is an in-cluster MongoDB development instance. For [Atlas Infinite](#atlas-infinite), configure the endpoint and secret in the dedicated namespace first and export `MONGODB_MODE=atlas`. Keep the same Git revision and database choice for the run.

```sh
./deploy/aws/lab.sh release
./deploy/aws/lab.sh connect
```

Open [the AWS tunnel](http://127.0.0.1:3310/chat) and compare it with [the Mac app](http://127.0.0.1:3100/chat). Check model selection, agent discovery and the returned product names and prices. Bedrock calls incur separate charges. Stop the tunnel with Ctrl+C. During a load test use the lab kubeconfig printed by the script to verify actual placement, queue depth, ready replicas and latency.

**Teardown** removes only the recorded disposable deployment. Stop active requests and preserve any needed lab data first. Run this even if the release failed. The command requests an explicit deletion confirmation and checks the recorded stack ID.

```sh
./deploy/aws/lab.sh down
```

Verify [remaining resources](aws/README.md#remove-the-lab) and delayed billing. If the command encounters an unfamiliar image or an incomplete teardown, inspect the stack and ECR digests before retrying. The IAM access stack, external Atlas resources and PrivateLink endpoints are separate. Remove any lab-owned private endpoint before deleting the VPC. Do not delete shared infrastructure.
