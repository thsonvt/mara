#!/usr/bin/env bash
# Run only on a dedicated, ephemeral release runner.
set -euo pipefail
cd "$(dirname "$0")/../.."
source deploy/aws/workloads.sh
die() { echo "$*" >&2; exit 1; }
export AWS_REGION=ap-southeast-1 AWS_DEFAULT_REGION=ap-southeast-1 AWS_PAGER=''
account=${MARA_ACCOUNT:?Missing release account}
run=${RELEASE_RUN:?Missing release run}
revision=$(git rev-parse HEAD)
[[ $account =~ ^[0-9]{12}$ && $run =~ ^[1-9][0-9]*$ ]] || die 'Invalid release identity.'
[[ "$revision" == "${RELEASE_SHA:?Missing release SHA}" ]] || die 'Wrong checkout.'
case "${1:-}" in
  publish) role=MaraReleaseBuild ;;
  staging) role=MaraReleaseStaging ;;
  production) role=MaraReleaseProduction ;;
  *) die 'Expected publish, staging or production.' ;;
esac
caller=$(aws sts get-caller-identity --query Arn --output text)
[[ $caller == "arn:aws:sts::$account:assumed-role/$role/"* ]] || die 'Wrong AWS account or role.'
registry="$account.dkr.ecr.$AWS_REGION.amazonaws.com"
tag="$revision-$run"
umask 077
tmp=$(mktemp -d "${RUNNER_TEMP:?}/mara.XXXXXXXX")
manifest="$RUNNER_TEMP/candidate/release.json"
if [[ $1 == publish ]]; then
  mkdir -p "$(dirname "$manifest")"
  aws ecr get-login-password | docker --config "$tmp" login --username AWS --password-stdin "$registry"
  trap 'docker --config "$tmp" logout "$registry" >/dev/null' EXIT
  local_tag=$(git rev-parse --short=12 HEAD)
  for name in backend frontend qwen; do
    ref="$registry/mara-release/$name:$tag"
    docker tag "mara-aws-$name:$local_tag" "$ref"
    docker --config "$tmp" push "$ref"
    aws ecr describe-images --repository-name "mara-release/$name" --image-ids "imageTag=$tag" \
      --query 'imageDetails[0].imageDigest' --output text > "$tmp/$name"
  done
  jq -n --arg commit "$revision" --arg run "$run" --arg account "$account" \
    --arg backend "$(cat "$tmp/backend")" --arg frontend "$(cat "$tmp/frontend")" --arg qwen "$(cat "$tmp/qwen")" \
    '{commit:$commit,run:$run,account:$account,images:{backend:$backend,frontend:$frontend,qwen:$qwen}}' > "$manifest"
fi
jq -e --arg commit "$revision" --arg run "$run" --arg account "$account" '
  .commit == $commit and .run == $run and .account == $account and
  (.images | keys == ["backend","frontend","qwen"]) and
  all(.images[]; test("^sha256:[a-f0-9]{64}$"))
' "$manifest" >/dev/null || die 'Release evidence mismatch.'
if [[ $1 == publish ]]; then exit; fi

data_env=$1
namespace=mara-$data_env
MONGODB_MODE=aurora
helm_mode=mongodbMode=aurora
delivery=actions
active=$(aws cloudformation describe-stacks --stack-name mara-lab --query "Stacks[0].Parameters[?ParameterKey=='DataEnvironment'].ParameterValue | [0]" --output text)
[[ $active == "$data_env" ]] || die 'Prepared lab environment mismatch.'
load_aurora
for name in backend frontend qwen; do
  digest=$(jq -er --arg name "$name" '.images[$name]' "$manifest")
  remote=$(aws ecr describe-images --repository-name "mara-release/$name" --image-ids "imageTag=$tag" \
    --query 'imageDetails[0].imageDigest' --output text)
  [[ $remote == "$digest" ]] || die "Missing or mismatched $name digest."
done
BACKEND=$registry/mara-release/backend
FRONTEND=$registry/mara-release/frontend
QWEN=$registry/mara-release/qwen
BACKEND_DIGEST=$(jq -r .images.backend "$manifest")
FRONTEND_DIGEST=$(jq -r .images.frontend "$manifest")
QWEN_DIGEST=$(jq -r .images.qwen "$manifest")
export KUBECONFIG="$tmp/kubeconfig"
aws eks update-kubeconfig --name mara-lab --kubeconfig "$KUBECONFIG"
kubectl -n "$namespace" get secret mara-agent-keys mara-db mara-gateway -o name
install_workloads

# Check every active replica, not just the image requested by Helm.
kubectl -n "$namespace" get pods -o json > "$tmp/pods.json"
for name in frontend orchestrator planner-agent-service profile-agent-service product-agent-service qwen; do
  case $name in
    frontend) image="$FRONTEND@$FRONTEND_DIGEST" ;;
    qwen) image="$QWEN@$QWEN_DIGEST" ;;
    *) image="$BACKEND@$BACKEND_DIGEST" ;;
  esac
  jq -e --arg app "$name" --arg image "$image" '
    [.items[] | select(.metadata.labels.app == $app and .metadata.deletionTimestamp == null)] |
    length > 0 and all(.[]; .spec.containers[0].image == $image and .status.containerStatuses[0].ready == true)
  ' "$tmp/pods.json" >/dev/null || die "Unexpected or unready pod for $name."
done
kubectl -n "$namespace" port-forward --address 127.0.0.1 service/orchestrator 18080:8080 > "$tmp/tunnel" 2>&1 &
tunnel=$!
trap 'kill "$tunnel" 2>/dev/null || true' EXIT
for attempt in {1..30}; do
  kill -0 "$tunnel" || die 'Cannot open orchestrator tunnel.'
  if grep -q 'Forwarding from 127.0.0.1:18080' "$tmp/tunnel"; then break; fi
  [[ $attempt -lt 30 ]] || die 'Timed out waiting for orchestrator tunnel.'
  sleep 1
done
python3 deploy/aws/smoke.py "$data_env"
echo "Verified $data_env · $revision · release run $run" >> "$GITHUB_STEP_SUMMARY"
