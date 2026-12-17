# Shared by the MFA lab release and the namespace-scoped delivery job.
helm_values() {
  local component
  opts=(--set-file routes=litellm.yaml)
  if [[ $1 != none ]]; then
    for component in app planner product profile; do
      opts+=(-f "environment/$1-$component.yaml")
    done
  fi
}

load_aurora() {
  local exports cluster role role_arn secret key stack="mara-$data_env-data"
  exports=$(aws cloudformation list-exports --output text --query "Exports[?starts_with(ExportingStackId, 'arn:aws:cloudformation:$AWS_REGION:$account:stack/$stack/')].[Name,Value]")
  cluster=$(awk -v name="$stack-ClusterArn" '$1==name {print $2}' <<< "$exports")
  [[ $cluster == "arn:aws:rds:$AWS_REGION:$account:cluster:$stack" ]] || die "Missing or invalid $stack-ClusterArn."
  helm_mode+=",aurora.clusterArn=$cluster"
  for role in Orchestrator Planner Profile Product; do
    role_arn=$(awk -v name="$stack-${role}RoleArn" '$1==name {print $2}' <<< "$exports")
    [[ $role_arn == "arn:aws:iam::$account:role/MaraData-$data_env-${role}Role" ]] || die "Missing or invalid $stack-${role}RoleArn."
    secret=$(awk -v name="$stack-${role}SecretArn" '$1==name {print $2}' <<< "$exports")
    [[ $secret =~ ^arn:aws:secretsmanager:$AWS_REGION:$account:secret:$stack-${role}Secret-[a-zA-Z0-9]{6}$ ]] || die "Missing or invalid $stack-${role}SecretArn."
    key=$(tr '[:upper:]' '[:lower:]' <<< "$role")
    helm_mode+=",aurora.secretArns.$key=$secret"
  done
}
install_workloads() {
  local opts
helm_values "$data_env"
if [[ ${delivery:-} == actions ]]; then
  opts+=(--set externalStorageClass=true --atomic)
fi
helm upgrade --install mara deploy/aws -n "$namespace" --reset-values "${opts[@]}" --set-string "$helm_mode,backendImage=$BACKEND@$BACKEND_DIGEST,frontendImage=$FRONTEND@$FRONTEND_DIGEST,qwenImage=$QWEN@$QWEN_DIGEST" --wait --timeout 15m
kubectl -n "$namespace" get secret mara-agent-keys -o json | kubectl -n "$namespace" exec -i deployment/litellm -- python -c '
import base64, hashlib, json, os, sys, urllib.request
keys = json.load(sys.stdin)["data"]
headers={"Content-Type":"application/json","Authorization":"Bearer "+os.environ["LITELLM_MASTER_KEY"]}
url="http://127.0.0.1:4000/key/"
with urllib.request.urlopen(urllib.request.Request(url+"list?return_full_object=true",headers=headers),timeout=15) as response:
    existing={k["key_alias"]:k for k in json.load(response)["keys"]}
for role in ("planner", "profile", "product"):
    payload = {"key_alias":"mara-"+role, "models":["mara-qwen","mara-nova","mara-haiku"], "key":base64.b64decode(keys[role]).decode()}
    current=existing.get(payload["key_alias"])
    if current:
        assert current["token"]==hashlib.sha256(payload["key"].encode()).hexdigest()
        assert set(current["models"])==set(payload["models"])
        continue
    req = urllib.request.Request(url+"generate",data=json.dumps(payload).encode(),headers=headers)
    with urllib.request.urlopen(req,timeout=15) as res:
        assert json.load(res)["key"] == payload["key"]
    print("Verified",role)
'
if [ "$MONGODB_MODE" = local ]; then
  kubectl -n "$namespace" exec deployment/orchestrator -- python helpers/seed.py
  for attempt in {1..30}; do
    if kubectl -n "$namespace" exec deployment/orchestrator -- python -m helpers.check_local; then break; fi
    [[ $attempt -lt 30 ]] || die "Search index failed to become ready."
    sleep 5
  done
elif [[ $data_env != none ]]; then
  # Check each Pod Identity once. Periodic SQL probes would prevent auto-pause.
  for role in orchestrator planner profile product; do
    deployment=$role
    if [[ $role != orchestrator ]]; then deployment=$role-agent-service; fi
    kubectl -n "$namespace" exec -i "deployment/$deployment" -- python - "$role" "$data_env" <<'PY'
import sys
from app.common.aurora import query

role, environment = sys.argv[1:]
assert query("SELECT current_user AS actor") == [{"actor": "mara_" + role}], role
if role in {"product", "profile"}:
    table, count = ("products", 135) if role == "product" else ("users", 3)
    if environment == "staging":
        assert query(f"SELECT count(*) AS n FROM {table}") == [{"n": count}], f"Check the {table} seed"
    else:
        query(f"SELECT 1 FROM {table} LIMIT 0")
print("Verified Aurora access for", role)
PY
  done
fi
kubectl -n "$namespace" get pods -o wide
kubectl -n "$namespace" wait --for=condition=Ready scaledobject/qwen --timeout=180s
kubectl -n "$namespace" get hpa,pvc,scaledobject
}
