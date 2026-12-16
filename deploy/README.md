# MARA on AWS · private lab

**Prepared for local validation.** This directory does not change the Mac stack. Deployment incurs AWS charges. Read the [infrastructure requirements and teardown steps](aws/README.md) first. Use a dedicated lab account or a temporary deployment role and a fresh kubeconfig. Never reuse the Mac database, gateway passwords or Bedrock token.

## Architecture

The scaling lab uses [Atlas Infinite](#atlas-infinite) with `MONGODB_MODE=atlas`. The default `local` chart setting keeps the disposable in-cluster database for smoke tests and omits Atlas elasticity. Neither mode changes Mac Compose.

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
    S --> Q[llama.cpp · 1–3 CPU pods]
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
| Agents | One Kubernetes [HPA](eks/templates/autoscaling.yaml) per role. Planner 1–2, Profile 1–2, Product 1–4. Each defaults to 65% of its own 250m CPU request. | Per-role CPU, concurrent requests, tool latency and errors. A role waiting for inference may use little CPU. |
| Inference | KEDA owns the Qwen HPA, 1–3 pods. Prometheus measures active plus waiting requests. Each pod starts with one slot. AWS manages Bedrock capacity separately. | Per-pod busy slots, deferred requests, time to first token, tokens per second, end-to-end p95 and Bedrock throttles |

**Worker capacity.** Install the [Cluster Autoscaler](aws/README.md) after the base stack. Pending pods can trigger a fourth EC2 worker. Worker capacity and pod count have different limits. The three agent roles cannot share a worker. Additional replicas of one role can share a worker. Qwen prefers a spread across hosts but shares the CPU pool. The configured ceilings do not guarantee schedulability, especially during rollouts. ECS only runs the image check.

**Inference routing.** LiteLLM calls one internal Qwen Service. Kubernetes distributes connections to ready endpoints. A reused HTTP connection can keep going to one pod. Measure per-pod load under concurrent chats. The [llama.cpp metrics](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) endpoint exposes active and deferred requests. The [Prometheus deployment](eks/templates/prometheus.yaml) discovers ready pods through headless DNS and scrapes them every five seconds. The [KEDA Prometheus scaler](https://keda.sh/docs/2.21/scalers/prometheus/) reads their total demand. It cannot redistribute requests already queued at a pod. Check per-pod traffic before assuming a new replica takes load. [Bedrock quotas](https://docs.aws.amazon.com/bedrock/latest/userguide/quotas.html) remain independent. A Qwen replica cannot absorb a Bedrock throttle automatically.

**How the queue drives scaling.** The target per pod equals `qwen.slots + qwen.queuedPerReplica`. With one slot and zero queue allowance, one running request and two waiting give a target of three replicas. Counting active work prevents the signal from vanishing as waiting requests start running. The HPA respects its bounds, tolerance, sample interval and five-minute downscale stabilization. A missing Prometheus series is an error, so investigate a missing metric instead of treating it as an idle queue. The Prometheus store is ephemeral. It scrapes only Qwen and retains two hours of metrics. No chat payloads are required.

**Whiteboard exercise.** During a sale, chat volume grows tenfold. First define the latency and correctness targets with the customer. Compare isolated catalog reads with full chats, then vary only concurrency at a fixed model and prompt. Watch each HPA and actual ready pods, worker placement, gateway traffic per endpoint and Atlas tier events. Verify names, prices and cross-session isolation at every step. Check that capacity falls again after traffic drops. A short run cannot prove Atlas scale-down. Do not infer a throughput gain from a single response time.

Tune [values.yaml](eks/values.yaml) independently. For example `--set agents.product.max=6,agents.profile.targetCPU=50,qwen.max=2,qwen.slots=2` changes four settings. Extra slots share a context pool and CPU. Recheck context size before increasing slots. Kubernetes computes CPU utilization relative to requests and stabilizes scale-down for five minutes in these policies. See [HPA behavior](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/).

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
helm lint deploy/eks --set backendImage=backend,frontendImage=frontend,qwenImage=qwen --set-file routes=litellm.yaml
helm template mara deploy/eks -n mara --set backendImage=backend,frontendImage=frontend,qwenImage=qwen --set-file routes=litellm.yaml | docker run --rm -i --network none -v "$PWD/deploy/eks/verify.py:/verify.py:ro" mara-backend:local python /verify.py
helm template mara deploy/eks -n mara --set backendImage=backend,frontendImage=frontend,qwenImage=qwen,mongodbMode=atlas --set-file routes=litellm.yaml | docker run --rm -i --network none -v "$PWD/deploy/eks/verify.py:/verify.py:ro" mara-backend:local python /verify.py --atlas
```

Test the PromQL demand signal against idle, queued, cross-pod, drained and missing samples. This checks the expression independently of scheduling and replica startup.

```sh
docker run --rm --network none -v "$PWD/deploy/eks:/check:ro" --entrypoint /bin/promtool prom/prometheus@sha256:a6f2ddb4d32d78318cb4b13444db5bc15121785be19b74599ae1067a9a20761c test rules /check/queue.test.yaml
```

## After the base stack is approved and ready

Complete [IAM bootstrap](aws/README.md#one-time-access-setup) first. Use the [base stack instructions](aws/README.md) to configure the intended region, stack and dedicated kubeconfig. Confirm the context is the new EKS cluster, not another cloud or the default desktop cluster. Run from the repo root. For a new release use a unique tag. Copy only committed application files and the selected model into build contexts.

```sh
set -eu
export AWS_REGION=ap-southeast-1
export STACK=mara-lab
stack_output() {
  aws cloudformation describe-stacks --stack-name "$STACK" --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue | [0]" --output text
}
test "$(kubectl config current-context)" = "arn:aws:eks:$AWS_REGION:$(aws sts get-caller-identity --query Account --output text):cluster/$STACK"
BACKEND=$(stack_output BackendRepositoryUri)
FRONTEND=$(stack_output FrontendRepositoryUri)
QWEN=$(stack_output QwenRepositoryUri)
TAG=$(git rev-parse --short=12 HEAD)
aws ecr get-login-password | docker login --username AWS --password-stdin "${BACKEND%%/*}"
docker build --platform linux/amd64 -t mara-backend:lab backend
tar -cf - backend/tests/*.py helpers/data/products.json helpers/data/users.json helpers/seed.py helpers/check_local.py deploy/eks/backend.Dockerfile | docker build --platform linux/amd64 -f deploy/eks/backend.Dockerfile -t "$BACKEND:$TAG" -
docker build --platform linux/amd64 --build-arg NEXT_PUBLIC_MARA_LOCAL=eks --build-arg BACKEND_URL=http://orchestrator:8080 -t "$FRONTEND:$TAG" frontend
MODEL_DIR="$HOME/Library/Application Support/MARA"
MODEL=qwen3-4b-instruct-2507-q4_K_M.gguf
test "$(shasum -a 256 "$MODEL_DIR/$MODEL" | cut -d' ' -f1)" = 85e4a5b7b8ef0e48af0e8658f5aaab9c2324c76c1641493f4d1e25fce54b18b9
tar -cf - deploy/eks/qwen.Dockerfile -C "$MODEL_DIR" "$MODEL" | docker build --platform linux/amd64 -f deploy/eks/qwen.Dockerfile -t "$QWEN:$TAG" -
for repo in "$BACKEND" "$FRONTEND" "$QWEN"; do docker push "$repo:$TAG"; done
digest() {
  aws ecr describe-images --repository-name "${1#*/}" --image-ids imageTag="$TAG" --query 'imageDetails[0].imageDigest' --output text
}
BACKEND_DIGEST=$(digest "$BACKEND")
FRONTEND_DIGEST=$(digest "$FRONTEND")
QWEN_DIGEST=$(digest "$QWEN")
```

### ECS release check

This stack registers a Fargate task. Starting it runs the backend regression suite with no application AWS role, public listener or inference calls. Verify the task exit code and logs before continuing. Delete the task stack before deleting its infrastructure.

```sh
aws cloudformation deploy --stack-name "$STACK-check" --template-file deploy/ecs/check.yaml --parameter-overrides RepositoryName="${BACKEND#*/}" ImageDigest="$BACKEND_DIGEST"
TASK_DEF=$(aws cloudformation describe-stacks --stack-name "$STACK-check" --query "Stacks[0].Outputs[?OutputKey=='TaskDefinitionArn'].OutputValue | [0]" --output text)
CLUSTER=$(stack_output EcsClusterName)
TASK=$(aws ecs run-task --cluster "$CLUSTER" --task-definition "$TASK_DEF" --launch-type FARGATE --network-configuration "awsvpcConfiguration={subnets=[$(stack_output SubnetIds)],securityGroups=[$(stack_output TaskSecurityGroupId)],assignPublicIp=ENABLED}" --query 'tasks[0].taskArn' --output text)
test "$TASK" != None
aws ecs wait tasks-stopped --cluster "$CLUSTER" --tasks "$TASK"
test "$(aws ecs describe-tasks --cluster "$CLUSTER" --tasks "$TASK" --query 'tasks[0].containers[0].exitCode' --output text)" = 0
```

### EKS release

Install [KEDA](https://keda.sh/docs/2.21/deploy/) once on the dedicated lab cluster before installing MARA. The application chart includes Prometheus. Its ingress rule allows the KEDA namespace to read the metrics endpoint. If migrating a previous CPU-only Qwen deployment, remove its old HPA before enabling the ScaledObject so there is exactly one controller for Qwen.

```sh
helm upgrade --install keda keda --repo https://kedacore.github.io/charts --version 2.21.2 --namespace keda --create-namespace --wait --timeout 10m
kubectl -n keda get pods
kubectl get apiservice v1beta1.external.metrics.k8s.io
```

For the initial installation only, generate new credentials in the dedicated namespace. Secret values go through stdin. Use a shell without command tracing. Keep these secrets for the lifetime of the database volumes.

```sh
kubectl create namespace mara
python3 - <<'PY' | kubectl -n mara create -f -
import json, secrets
def key():
    return "sk-" + secrets.token_hex(32)
for name, fields in {
    "mara-db": {"POSTGRES_PASSWORD": secrets.token_hex(32)},
    "mara-gateway": {"LITELLM_MASTER_KEY": key(), "LITELLM_SALT_KEY": key(), "UI_PASSWORD": secrets.token_hex(24)},
    "mara-agent-keys": {role: key() for role in ("planner", "profile", "product")},
}.items():
    print("---")
    print(json.dumps({"apiVersion":"v1","kind":"Secret","metadata":{"name":name},"stringData":fields}))
PY
```

The commands below assume the default in-cluster database. For Atlas follow the [mode-specific instructions](#atlas-infinite) first. Register the role keys once on the fresh gateway. Check that the text search index has finished building before sending a chat. Never use the force option to seed a running store.

```sh
MONGODB_MODE=${MONGODB_MODE:-local}
helm upgrade --install mara deploy/eks -n mara --set-file routes=litellm.yaml --set-string mongodbMode="$MONGODB_MODE",backendImage="$BACKEND@$BACKEND_DIGEST",frontendImage="$FRONTEND@$FRONTEND_DIGEST",qwenImage="$QWEN@$QWEN_DIGEST" --wait --timeout 15m
kubectl -n mara get secret mara-agent-keys -o json | kubectl -n mara exec -i deployment/litellm -- python -c '
import base64, json, os, sys, urllib.request
keys = json.load(sys.stdin)["data"]
for role in ("planner", "profile", "product"):
    payload = {"key_alias":"mara-"+role, "models":["mara-qwen","mara-nova","mara-haiku"], "key":base64.b64decode(keys[role]).decode()}
    req = urllib.request.Request("http://127.0.0.1:4000/key/generate", data=json.dumps(payload).encode(), headers={"Content-Type":"application/json","Authorization":"Bearer "+os.environ["LITELLM_MASTER_KEY"]})
    with urllib.request.urlopen(req,timeout=15) as res:
        assert json.load(res)["key"] == payload["key"]
    print("Verified",role)
'
if [ "$MONGODB_MODE" = local ]; then
  kubectl -n mara exec deployment/orchestrator -- python helpers/seed.py
  kubectl -n mara exec deployment/orchestrator -- python -m helpers.check_local
fi
kubectl -n mara get pods -o wide
kubectl -n mara wait --for=condition=Ready scaledobject/qwen --timeout=180s
kubectl -n mara get hpa,pvc,scaledobject
kubectl -n mara port-forward --address 127.0.0.1 service/frontend 3310:3000
```

Open [the tunnel](http://127.0.0.1:3310/chat) and compare it with [the Mac app](http://127.0.0.1:3100/chat). Verify the Qwen EC2 label, agent discovery, a real search and the trace. Bedrock requests incur separate costs. Record previous image digests before updating. Use Helm history to select a known-good revision for rollback.

During a sustained test, observe the generated `keda-hpa-qwen`, the three agent HPAs, ready pods and worker capacity. Confirm the Prometheus targets match the ready Qwen pods. Record how long a new endpoint takes to receive traffic and whether the queue and p95 fall. A brief burst may end before another model has loaded.

```sh
kubectl -n mara get hpa,pods,scaledobject
kubectl -n mara describe scaledobject qwen
kubectl get nodes
```

After the check, stop the tunnel and follow the [cleanup checklist](aws/README.md#remove-the-lab), including deletion of the separate task stack, namespace, lab PVCs and ECR images before the base stack. Worker shutdown alone leaves the EKS control plane billable.
