#!/usr/bin/env bash
# Only explicit up, up-cd, prepare-cd, inference, release and down commands may change AWS.
set -euo pipefail
cd "$(dirname "$0")/../.."
export AWS_PROFILE=mara-lab AWS_REGION=ap-southeast-1 AWS_DEFAULT_REGION=ap-southeast-1 AWS_PAGER=''
STACK=mara-lab
TAG=$(git rev-parse --short=12 HEAD)
usage() { echo "Usage: $0 [check|build|preflight|status|up|up-cd|prepare-cd|inference|release|connect|down]"; }
die() { echo "$*" >&2; exit 1; }

source deploy/aws/workloads.sh

check() {
  local mode extra namespace role stack fixture
  local opts templates
  for mode in local atlas staging production inference; do
    extra=""
    namespace=mara
    if [[ $mode == atlas ]]; then extra="--atlas"; fi
    if [[ $mode == staging || $mode == production ]]; then
      namespace=mara-$mode
      stack=$namespace-data
      fixture="aurora.clusterArn=arn:aws:rds:$AWS_REGION:123456789012:cluster:$stack"
      for role in Orchestrator Planner Product Profile; do
        fixture+=",aurora.secretArns.$(tr '[:upper:]' '[:lower:]' <<< "$role")=arn:aws:secretsmanager:$AWS_REGION:123456789012:secret:$stack-${role}Secret-aB1234"
      done
      helm_values "$mode"
      opts+=(--set-string "$fixture")
      extra="--environment $mode"
      helm template mara deploy/aws -n "$namespace" "${opts[@]}" --set externalStorageClass=true,backendImage=backend,frontendImage=frontend,qwenImage=qwen |
        docker run --rm -i --network none -v "$PWD/deploy/aws/verify.py:/verify.py:ro" \
          "${MARA_CHECK_IMAGE:-mara-backend:local}" python /verify.py --environment "$mode" --delivery
    else
      helm_values none
      opts+=(--set "mongodbMode=$mode")
    fi
    opts+=(--set "backendImage=backend,frontendImage=frontend,qwenImage=qwen")
    if [[ $mode == inference ]]; then
      opts=(--set "qwenImage=qwen,mongodbMode=atlas,inferenceOnly=true")
      extra="--inference"
    fi
    helm lint deploy/aws -n "$namespace" "${opts[@]}"
    helm template mara deploy/aws -n "$namespace" "${opts[@]}" |
      docker run --rm -i --network none -v "$PWD/deploy/aws/verify.py:/verify.py:ro" \
        "${MARA_CHECK_IMAGE:-mara-backend:local}" python /verify.py $extra
  done
  templates=(deploy/aws/{access,lab,check,cloudwatch,data-stack,release-stack}.yaml)
  if command -v cfn-lint >/dev/null; then
    cfn-lint -r "$AWS_REGION" -t "${templates[@]}"
  else
    uvx --offline --from cfn-lint==1.64.0 cfn-lint -r "$AWS_REGION" -t "${templates[@]}"
  fi
  echo "Offline checks passed. No AWS changes."
}

require_clean() {
  [[ -z "$(git status --porcelain -- backend frontend helpers deploy environment litellm.yaml)" ]] || die "Commit build changes before packaging HEAD."
}

build() (
  umask 077
  stage=$(mktemp -d)
  trap 'rm -rf -- "$stage"' EXIT
  git archive HEAD backend frontend helpers deploy/aws/backend.Dockerfile deploy/aws/qwen.Dockerfile | tar -xf - -C "$stage"
  local file=qwen3-4b-instruct-2507-q4_K_M.gguf
  local model="${MARA_MODEL_DIR:-$HOME/Library/Application Support/MARA}/$file"
  test "$(shasum -a 256 "$model" | cut -d' ' -f1)" = 85e4a5b7b8ef0e48af0e8658f5aaab9c2324c76c1641493f4d1e25fce54b18b9 || die "Wrong Qwen model checksum"
  cd "$stage"
  docker build --platform linux/amd64 -t mara-backend:lab backend
  docker build --platform linux/amd64 -f deploy/aws/backend.Dockerfile -t "mara-aws-backend:$TAG" .
  docker run --rm --platform linux/amd64 --network none -e LITELLM_LOCAL_MODEL_COST_MAP=True "mara-aws-backend:$TAG" python -m unittest discover -s tests -v
  docker build --platform linux/amd64 --build-arg NEXT_PUBLIC_MARA_LOCAL=eks --build-arg BACKEND_URL=http://orchestrator:8080 -t "mara-aws-frontend:$TAG" frontend
  mkdir model
  ln "$model" "model/$file" 2>/dev/null || cp "$model" "model/$file"
  docker build --platform linux/amd64 -f deploy/aws/qwen.Dockerfile -t "mara-aws-qwen:$TAG" model
)

case "${1:-check}" in
  check) check; exit ;;
  build) require_clean; build; exit ;;
  preflight|status|up|up-cd|prepare-cd|inference|release|connect|down) ;;
  *) usage; exit 2 ;;
esac

data_env=none
case "${MARA_ENV:-}" in
  staging|production)
    [[ -z ${MONGODB_MODE:-} || $MONGODB_MODE == aurora ]] || die 'MARA_ENV conflicts with the requested MONGODB_MODE.'
    [[ $1 != inference ]] || die "Release Aurora directly with MARA_ENV=$MARA_ENV $0 release."
    data_env=$MARA_ENV
    MONGODB_MODE=aurora ;;
  "")
    case "${MONGODB_MODE:-local}" in
      local|atlas) ;;
      aurora) die 'Aurora requires MARA_ENV=staging or MARA_ENV=production.' ;;
      *) die 'MONGODB_MODE must be local, atlas or aurora.' ;;
    esac ;;
  *) die 'MARA_ENV must be staging or production.' ;;
esac
if [[ $1 == up-cd || $1 == prepare-cd ]]; then
  [[ $data_env != none ]] || die 'Set MARA_ENV=staging or production for delivery.'
  require_clean
fi
if [[ $1 == inference ]]; then MONGODB_MODE=atlas; fi
account=$(aws sts get-caller-identity --profile default --query Account --output text)
caller=$(aws sts get-caller-identity --query Arn --output text)
[[ $caller == "arn:aws:sts::$account:assumed-role/MaraLabDeployer/"* ]] || die "Expected the MFA deployment role in the default account."
state="${HOME}/.aws/mara-lab-$account"
export KUBECONFIG="$state/kubeconfig"
stack_output() {
  aws cloudformation describe-stacks --stack-name "$STACK" --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue | [0]" --output text
}
verify_stack() {
  local active
  active=$(aws cloudformation describe-stacks --stack-name "$STACK" --query 'Stacks[0].StackId' --output text)
  [[ -s "$state/stack-id" && "$active" == "$(cat "$state/stack-id")" ]] || die "Stack ID differs from this lab run."
  if [[ -s "$state/check-id" ]]; then
    [[ $(cat "$state/check-id") == "arn:aws:cloudformation:$AWS_REGION:$account:stack/$STACK-check/"* ]] || die 'Unexpected check stack ID.'
  fi
}
helm_mode="mongodbMode=${MONGODB_MODE:-local}"
creation_failures() {
  aws cloudformation describe-stack-events --stack-name "$1" --output json |
    jq -r '.StackEvents | reverse[] | select(.ResourceStatus=="CREATE_FAILED" and .ResourceStatusReason!="Resource creation cancelled") | "\(.LogicalResourceId): \(.ResourceStatusReason)"'
}
wait_for_creation() {
  if ! aws cloudformation wait stack-create-complete --stack-name "$1"; then
    creation_failures "$1" >&2 || echo "Could not read stack events. Check CloudFormation." >&2
    return 1
  fi
}
check_worker_role() {
  local result
  # EKS checks for this service-linked role before creating it on first use.
  if ! result=$(aws iam get-role --role-name AWSServiceRoleForAmazonEKSNodegroup --query Role.RoleName --output text 2>&1); then
    [[ $result == *"(NoSuchEntity)"* ]] || die "EKS node role lookup failed. Check MFA and update mara-access with deploy/aws/access.yaml. $result"
  fi
}
ensure_images() {
  require_clean
  for image in frontend backend qwen; do
    [[ "$(docker image inspect "mara-aws-$image:$TAG" --format '{{.Architecture}}')" == amd64 ]] || die "Run $0 build first."
  done
}
case "$1" in
  status)
    id=$STACK
    if [[ -s "$state/stack-id" ]]; then id=$(cat "$state/stack-id"); fi
    status=$(aws cloudformation describe-stacks --stack-name "$id" --query 'Stacks[0].StackStatus' --output text)
    echo "$STACK $status"
    if [[ $status == DELETE_* || $status == *FAILED || $status == ROLLBACK_* ]]; then
      creation_failures "$id"
    fi
    exit ;;
  preflight|up|up-cd)
    previous=""
    if [[ -e "$state/stack-id" ]]; then
      previous=$(cat "$state/stack-id")
      [[ $previous == "arn:aws:cloudformation:$AWS_REGION:$account:stack/$STACK/"* && ! -e "$state/release" ]] || die "Review the existing lab record before continuing."
      status=$(aws cloudformation describe-stacks --stack-name "$previous" --query 'Stacks[0].StackStatus' --output text)
      [[ $status == DELETE_COMPLETE ]] || die "Previous stack is $status. Check $0 status."
    fi
    check_worker_role
    if [[ $data_env != none ]]; then
      load_aurora
      for role in Orchestrator Planner Profile Product; do
        name="MaraData-$data_env-${role}Role"
        [[ $(aws iam get-role --role-name "$name" --query Role.RoleName --output text) == "$name" ]] ||
          die "Cannot inspect $name. Check the mara-access environment and iam:GetRole before creating EKS."
      done
    fi
    # Read the same regional export that CloudFormation uses for the node group.
    exports=$(aws cloudformation list-exports --output text --query "Exports[?starts_with(ExportingStackId, 'arn:aws:cloudformation:$AWS_REGION:$account:stack/mara-access/')].[Name,Value]")
    worker=$(awk '$1=="MaraLabWorkerInstanceType" {print $2}' <<< "$exports")
    [[ -n $worker ]] || die "Missing MaraLabWorkerInstanceType. Update mara-access with deploy/aws/access.yaml and wait for UPDATE_COMPLETE. No stack created."
    for role in Cluster Node Gateway Storage Autoscaler Execution; do
      grep -q "^MaraLab${role}RoleArn[[:space:]]" <<< "$exports" || die "Missing MaraLab${role}RoleArn. Check mara-access."
    done
    [[ "$(aws ec2 describe-instance-types --instance-types "$worker" --query 'InstanceTypes[0].FreeTierEligible' --output text)" == True ]] || die "Could not verify Free Tier eligibility for $worker. No stack created."
    [[ "$(aws service-quotas get-service-quota --service-code ec2 --quota-code L-1216C47A --query Quota.Value --output text | cut -d. -f1)" -ge 8 ]] || die "Need 8 Standard On-Demand vCPUs for up to four workers."
    [[ "$(aws ec2 describe-instances --filters Name=instance-state-name,Values=pending,running --query 'length(Reservations[].Instances[])' --output text)" == 0 ]] || die "Existing instances detected. Recheck available vCPUs manually."
    [[ $(aws eks list-clusters --query "length(clusters[?@=='mara-lab'])" --output text) == 0 ]] || die "MARA cluster already exists."
    [[ $(aws ec2 describe-vpcs --filters Name=tag:Project,Values=mara-lab --query 'length(Vpcs)' --output text) == 0 ]] || die "MARA network already exists."
    [[ $(aws ecr describe-repositories --query "length(repositories[?starts_with(repositoryName, 'mara-lab/')])" --output text) == 0 ]] || die "MARA repositories already exist."
    echo "AWS preflight passed in $AWS_REGION (${MONGODB_MODE:-local}, environment $data_env). Three $worker workers, maximum four. Free Tier eligibility verified. Check remaining credits separately."
    if [[ $1 == preflight ]]; then exit 0; fi
    if [[ $1 == up ]]; then ensure_images; fi
    cidr=$(curl -4fsS --max-time 10 https://checkip.amazonaws.com | python3 -c 'import ipaddress,sys; a=ipaddress.IPv4Address(sys.stdin.read().strip()); assert a.is_global; print(str(a)+"/32")')
    umask 077
    mkdir -p "$state"
    echo "Account ending ${account: -4}, Singapore, Kubernetes API restricted to $cidr. Failed creation triggers deletion. Successful labs consume credits or incur charges until teardown."
    read -r -p 'Type mara-lab to start: ' confirm
    [[ $confirm == "$STACK" ]] || die "Cancelled."
    if [[ -n ${previous:-} ]]; then
      mv "$state" "$state-closed-$(date +%s)"
      mkdir "$state"
    fi
    id=$(aws cloudformation create-stack --stack-name "$STACK" --template-body file://deploy/aws/lab.yaml --parameters "ParameterKey=OperatorCidr,ParameterValue=$cidr" "ParameterKey=DataEnvironment,ParameterValue=$data_env" --on-failure DELETE --timeout-in-minutes 45 --query StackId --output text)
    printf '%s\n' "$id" > "$state/stack-id"
    wait_for_creation "$id"
    aws cloudformation deploy --stack-name "$STACK" --template-file deploy/aws/lab.yaml --parameter-overrides BootstrapWorkers=no "OperatorCidr=$cidr" "DataEnvironment=$data_env" --no-fail-on-empty-changeset
    aws eks update-kubeconfig --name "$STACK" --kubeconfig "$KUBECONFIG"
    kubectl get nodes
    echo "Lab kubeconfig: $KUBECONFIG"
    exit ;;
esac
delete_base() {
  aws cloudformation delete-stack --stack-name "$(cat "$state/stack-id")"
  aws cloudformation wait stack-delete-complete --stack-name "$(cat "$state/stack-id")"
  mv "$state" "$state-closed-$(date +%s)"
  echo "Removed lab stacks. Verify residual charges, volumes and any external Atlas or Aurora resources."
}
verify_stack
active_env=$(aws cloudformation describe-stacks --stack-name "$STACK" --query "Stacks[0].Parameters[?ParameterKey=='DataEnvironment'].ParameterValue | [0]" --output text)
case "$active_env" in
  none|None) active_env=none; namespace=mara ;;
  staging|production) namespace=mara-$active_env ;;
  *) die "Unexpected DataEnvironment on $STACK." ;;
esac
if [[ ( $1 == down || $1 == connect ) && -z ${MONGODB_MODE:-} ]]; then
  data_env=$active_env
fi
[[ $data_env == "$active_env" ]] || die "DataEnvironment is $active_env. Check MARA_ENV and the lab stack."
MONGODB_MODE=${MONGODB_MODE:-local}
if [[ $1 == down ]]; then
  echo "Removing the disposable lab for namespace $namespace. Persistent data stacks are separate."
  read -r -p 'Type delete-mara-lab to delete lab data, images, tasks and infrastructure: ' confirm
  [[ $confirm == delete-mara-lab ]] || die "Cancelled."
  if [[ ! -f "$state/release" ]]; then delete_base; exit; fi
fi
[[ "$(kubectl config current-context)" == "arn:aws:eks:$AWS_REGION:$account:cluster/$STACK" ]] || die 'Wrong Kubernetes context.'
if [[ $1 == connect ]]; then
  exec kubectl -n "$namespace" port-forward --address 127.0.0.1 service/frontend 3310:3000
fi

if [[ $1 == down ]]; then
  # Check every repo before teardown. A rolling update may retain earlier digests.
  verified=()
  for name in backend frontend qwen; do
    repo="$STACK/$name"
    digests=$(aws ecr list-images --repository-name "$repo" --query 'imageIds[].imageDigest' --output json | jq -r 'unique[]')
    [[ -n $digests ]] || continue
    records=("$state/$name.digest")
    for previous in "$state"/rollback-*/"$name.digest"; do
      [[ -s $previous ]] && records+=("$previous")
    done
    while read -r digest; do
      [[ $digest =~ ^sha256:[a-f0-9]{64}$ && -s "$state/$name.digest" ]] &&
        grep -Fxq "$digest" "${records[@]}" || die "Unrecognized images in $repo. Review before deleting."
      verified+=("$repo/$digest")
    done <<< "$digests"
  done
  if [[ -s "$state/task" ]]; then
    aws ecs wait tasks-stopped --cluster "$STACK" --tasks "$(cat "$state/task")"
  fi
  if [[ -s "$state/check-id" ]]; then
    aws cloudformation delete-stack --stack-name "$(cat "$state/check-id")"
    aws cloudformation wait stack-delete-complete --stack-name "$(cat "$state/check-id")"
    mv "$state/check-id" "$state/check-deleted"
  fi
  if [[ -f "$state/helm-started" ]]; then
    helm uninstall mara-autoscaler -n kube-system --ignore-not-found --wait
    helm uninstall mara -n "$namespace" --ignore-not-found --wait
    helm uninstall keda -n keda --ignore-not-found --wait
    kubectl -n "$namespace" delete pvc -l mara-storage --ignore-not-found --wait --timeout=180s
    for attempt in {1..40}; do
      claims=$(kubectl get pv -o json | jq --arg ns "$namespace" '[.items[]|select(.spec.claimRef.namespace==$ns)]|length')
      [[ $claims == 0 ]] && break
      sleep 5
    done
    [[ $claims == 0 ]] || die 'Check remaining EBS volumes before deleting the cluster.'
  fi
  for image in "${verified[@]:-}"; do
    [[ -n $image ]] || continue
    aws ecr batch-delete-image --repository-name "${image%/*}" --image-ids "imageDigest=${image##*/}" --output json |
      jq -e '.failures == []' >/dev/null
  done
  delete_base
  exit
fi

install_controllers() {
touch "$state/helm-started"
helm upgrade --install mara-autoscaler cluster-autoscaler --repo https://kubernetes.github.io/autoscaler --version 9.59.0 --namespace kube-system -f deploy/aws/autoscaler.yaml --set-string autoDiscovery.clusterName="$STACK" --wait
helm upgrade --install keda keda --repo https://kedacore.github.io/charts --version 2.21.2 --namespace keda --create-namespace --wait --timeout 10m
kubectl -n keda get pods
kubectl get apiservice v1beta1.external.metrics.k8s.io
kubectl create namespace "$namespace" --dry-run=client -o yaml | kubectl apply -f -
}

create_keys() {
if [[ -z "$(kubectl -n "$namespace" get secret mara-db --ignore-not-found -o name)" ]]; then
python3 - <<'PY' | kubectl -n "$namespace" create -f -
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
fi
}

if [[ $1 == prepare-cd ]]; then
  if [[ -e "$state/release" && $(cat "$state/release") != "cd:$data_env" ]]; then
    die 'An existing manual release owns this lab.'
  fi
  load_aurora
  printf 'cd:%s\n' "$data_env" > "$state/release"
  install_controllers
  create_keys
  kubectl apply -f deploy/aws/gp3.yaml
  kubectl -n "$namespace" apply -f deploy/aws/delivery-rbac.yaml
  kubectl -n "$namespace" create rolebinding mara-delivery --role=mara-delivery --group="mara-$data_env-delivery" --dry-run=client -o yaml | kubectl apply -f -
  echo "Prepared $namespace. Verify the matching EKS access entry before dispatch."
  exit
fi

release="$TAG:$MONGODB_MODE"
if [[ $data_env != none ]]; then release+=":$data_env"; fi
if [[ -e "$state/release" ]]; then
  [[ "$(cat "$state/release")" == "$release" ]] || die "Release, environment or database mode differs. Review this lab before continuing."
fi
if [[ $data_env != none ]]; then load_aurora; fi
if [[ $MONGODB_MODE == atlas && $1 == release ]]; then
  kubectl -n "$namespace" get secret mara-atlas -o json | jq -e '.data | [.orchestrator,.planner,.profile,.product] | all(type=="string" and length>0)' >/dev/null || die "Supply all four mara-atlas keys before release."
fi
ensure_images
if [[ ! -e "$state/release" ]]; then
  printf '%s\n' "$release" > "$state/release"
fi

registry="$account.dkr.ecr.$AWS_REGION.amazonaws.com"
(
  auth=$(mktemp -d)
  trap 'docker --config "$auth" logout "$registry" >/dev/null 2>&1 || true; rm -rf -- "$auth"' EXIT
  aws ecr get-login-password | docker --config "$auth" login --username AWS --password-stdin "$registry"
  for name in backend frontend qwen; do
    repo="$STACK/$name"
    ref="$registry/$repo:$TAG"
    if [[ ! -s "$state/$name.digest" ]]; then
      [[ "$(aws ecr list-images --repository-name "$repo" --query 'length(imageIds)' --output text)" == 0 ]] || die "Check existing images in $repo."
      docker tag "mara-aws-$name:$TAG" "$ref"
      docker --config "$auth" push "$ref"
      digest=$(aws ecr describe-images --repository-name "$repo" --image-ids "imageTag=$TAG" --query 'imageDetails[0].imageDigest' --output text)
      [[ $digest =~ ^sha256:[a-f0-9]{64}$ ]] || die "Invalid image digest for $repo"
      printf '%s\n' "$digest" > "$state/$name.digest"
    fi
  done
)
BACKEND=$(stack_output BackendRepositoryUri)
FRONTEND=$(stack_output FrontendRepositoryUri)
QWEN=$(stack_output QwenRepositoryUri)
BACKEND_DIGEST=$(cat "$state/backend.digest")
FRONTEND_DIGEST=$(cat "$state/frontend.digest")
QWEN_DIGEST=$(cat "$state/qwen.digest")
if [[ ! -s "$state/check-id" ]]; then
  aws cloudformation create-stack --stack-name "$STACK-check" --template-body file://deploy/aws/check.yaml --parameters "ParameterKey=RepositoryName,ParameterValue=${BACKEND#*/}" "ParameterKey=ImageDigest,ParameterValue=$BACKEND_DIGEST" --on-failure DELETE --query StackId --output text > "$state/check-id"
fi
wait_for_creation "$(cat "$state/check-id")"
TASK_DEF=$(aws cloudformation describe-stacks --stack-name "$STACK-check" --query "Stacks[0].Outputs[?OutputKey=='TaskDefinitionArn'].OutputValue | [0]" --output text)
CLUSTER=$(stack_output EcsClusterName)
if [[ ! -s "$state/task" ]]; then
  TASK=$(aws ecs run-task --cluster "$CLUSTER" --task-definition "$TASK_DEF" --launch-type FARGATE --network-configuration "awsvpcConfiguration={subnets=[$(stack_output SubnetIds)],securityGroups=[$(stack_output TaskSecurityGroupId)],assignPublicIp=ENABLED}" --query 'tasks[0].taskArn' --output text)
  [[ $TASK == arn:aws:ecs:*:task/* ]] || die "ECS failed to start the check task."
  echo "$TASK" > "$state/task"
fi
TASK=$(cat "$state/task")
aws ecs wait tasks-stopped --cluster "$CLUSTER" --tasks "$TASK"
test "$(aws ecs describe-tasks --cluster "$CLUSTER" --tasks "$TASK" --query 'tasks[0].containers[0].exitCode' --output text)" = 0
install_controllers
if [[ $1 == inference ]]; then
  # Install only. A later inference command must never downgrade a full release.
  helm install mara deploy/aws -n "$namespace" --set inferenceOnly=true --set-string mongodbMode=atlas,qwenImage="$QWEN@$QWEN_DIGEST" --wait --timeout 12m
  kubectl -n "$namespace" wait --for=condition=Ready scaledobject/qwen --timeout=180s
  kubectl -n "$namespace" get deployments,hpa,scaledobject
  exit
fi
create_keys
install_workloads
echo "Ready for a smoke test. Run $0 connect, then open http://127.0.0.1:3310/chat"
