"""Check a rendered MARA Helm release offline, using the backend image's PyYAML."""
import argparse
import sys

import yaml

parser = argparse.ArgumentParser()
parser.add_argument("--inference", action="store_true")
parser.add_argument("--atlas", action="store_true")
parser.add_argument("--delivery", action="store_true")
parser.add_argument("--environment", choices=("staging", "production"))
parser.add_argument("--queue-per-replica", type=int, default=0)
options = parser.parse_args()
atlas = options.atlas
objects = {(obj["kind"], obj["metadata"]["name"]): obj for obj in yaml.safe_load_all(sys.stdin) if obj}
assert all(v["spec"].get("type", "ClusterIP") == "ClusterIP"
           for (kind, _), v in objects.items() if kind == "Service")
assert not any(kind in {"Ingress", "Secret"} for kind, _ in objects)
assert "replicas" not in objects["Deployment", "qwen"]["spec"]
qwen = objects["Deployment", "qwen"]["spec"]["template"]["spec"]
inference = qwen["containers"][0]
# A 2-vCPU worker also hosts Kubernetes services and an agent.
assert inference["resources"]["requests"] == {"cpu": "1", "memory": "5Gi"}
assert inference["resources"]["limits"] == {"cpu": "1500m", "memory": "6Gi"}
args = inference["args"]
assert args[args.index("--threads") + 1] == "2"
assert int(args[args.index("--parallel") + 1]) > 0 and "--metrics" in args
assert qwen["topologySpreadConstraints"][0]["topologyKey"] == "kubernetes.io/hostname"
scaled = objects["ScaledObject", "qwen"]["spec"]
assert scaled["scaleTargetRef"]["name"] == "qwen"
assert 1 <= scaled["minReplicaCount"] <= scaled["maxReplicaCount"]
trigger, = scaled["triggers"]
assert trigger["type"] == "prometheus" and trigger["metricType"] == "AverageValue"
meta = trigger["metadata"]
assert meta["ignoreNullValues"] == "false"
assert int(meta["threshold"]) == int(args[args.index("--parallel") + 1]) + options.queue_per_replica
assert meta["serverAddress"].startswith("http://mara-prometheus.")
scrape, = yaml.safe_load(objects["ConfigMap", "mara-prometheus"]["data"]["prometheus.yml"])["scrape_configs"]
for metric in ("requests_deferred", "requests_processing"):
    assert f'llamacpp:{metric}{{job="{scrape["job_name"]}"}}' in meta["query"]
metrics = objects["Service", "qwen-metrics"]["spec"]
assert metrics["clusterIP"] == "None" and metrics["selector"] == {"app": "qwen"}
dns, = scrape["dns_sd_configs"]
assert dns["names"][0].startswith("qwen-metrics.") and dns["port"] == metrics["ports"][0]["port"]
access, = objects["NetworkPolicy", "keda-read-metrics"]["spec"]["ingress"]
assert access["from"][0]["namespaceSelector"]["matchLabels"]["kubernetes.io/metadata.name"] == "keda"
assert access["ports"][0]["port"] == objects["Service", "mara-prometheus"]["spec"]["ports"][0]["port"]
print("Qwen KEDA bounds", scaled["minReplicaCount"], scaled["maxReplicaCount"], "target", meta["threshold"])
if options.inference:
    assert {name for kind, name in objects if kind == "Deployment"} == {"qwen", "mara-prometheus"}
    assert not any(kind in {"StatefulSet", "StorageClass", "HorizontalPodAutoscaler"} for kind, _ in objects)
    assert {name for kind, name in objects if kind == "Service"} == {"qwen", "qwen-metrics", "mara-prometheus"}
    print("Verified isolated inference without database or agent workloads.")
    sys.exit(0)

assert (("StorageClass", "mara-lab-gp3") in objects) == (not options.delivery)
config = objects["ConfigMap", "mara-backend"]["data"]
for role in ("planner", "profile", "product"):
    name = f"{role}-agent-service"
    svc = objects["Service", name]["spec"]
    deployment = objects["Deployment", name]["spec"]
    assert "replicas" not in deployment
    assert deployment["template"]["spec"]["terminationGracePeriodSeconds"] >= 600
    assert deployment["template"]["metadata"]["labels"]["mara-agent"] == role
    pod = deployment["template"]["spec"]
    rule, = pod["affinity"]["podAntiAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"]
    assert rule["topologyKey"] == "kubernetes.io/hostname"
    assert rule["labelSelector"]["matchExpressions"] == [
        {"key": "mara-agent", "operator": "Exists"},
        {"key": "mara-agent", "operator": "NotIn", "values": [role]},
    ]
    container = pod["containers"][0]
    env = {e["name"]: e.get("value") for e in container["env"]}
    port = svc["ports"][0]["port"]
    assert env["A2A_HOST"] == name and env[role.upper() + "_AGENT_PORT"] == str(port)
    assert config[role.upper() + "_AGENT_URL"] == f"http://{name}:{port}"
    assert svc["selector"] == {"app": name}
    assert container["resources"]["requests"]["cpu"]
targets = {f"{role}-agent-service" for role in ("planner", "profile", "product")}
assert {name for kind, name in objects if kind == "HorizontalPodAutoscaler"} == targets
for name in sorted(targets):
    deploy = objects["Deployment", name]["spec"]
    assert "replicas" not in deploy
    assert deploy["template"]["spec"]["containers"][0]["resources"]["requests"]["cpu"]
    hpa = objects["HorizontalPodAutoscaler", name]["spec"]
    assert hpa["scaleTargetRef"]["name"] == name and 1 <= hpa["minReplicas"] <= hpa["maxReplicas"]
    resource = hpa["metrics"][0]["resource"]
    assert resource["name"] == "cpu" and 1 <= resource["target"]["averageUtilization"] <= 100
    print(name, hpa["minReplicas"], "to", hpa["maxReplicas"], "replicas", resource["target"])
assert objects["Deployment", "litellm"]["spec"]["template"]["spec"]["serviceAccountName"] == "mara-gateway"
routes = yaml.safe_load(objects["ConfigMap", "mara-routes"]["data"]["routes.yaml"])
assert routes["model_list"][0]["litellm_params"]["api_base"] == "http://qwen:18383/v1"
qwen_route = next(r["litellm_params"] for r in routes["model_list"] if r["model_name"] == "mara-qwen")
assert qwen_route["max_tokens"] == 192 and qwen_route["num_retries"] == 0
assert all(r["litellm_params"]["max_tokens"] == 1024 for r in routes["model_list"] if r["model_name"] in ("mara-nova", "mara-haiku"))
assert routes["general_settings"]["store_prompts_in_spend_logs"] is False
external = atlas or options.environment
assert {name for kind, name in objects if kind == "StatefulSet"} == (
    {"gateway-db"} if external else {"mongo", "gateway-db"}
)
assert (("Service", "mongo") in objects) == (not external)
assert len([1 for kind, _ in objects if kind == "Service"]) == (10 if external else 11)
if external:
    assert "MONGODB_URI" not in config
else:
    assert config["MONGODB_URI"] == "mongodb://mongo:27017/?directConnection=true"
if options.environment:
    env_name = options.environment
    assert config["MARA_ENV"] == env_name
    assert config["AURORA_CLUSTER_ARN"].endswith(f":cluster:mara-{env_name}-data")
    assert meta["serverAddress"] == f"http://mara-prometheus.mara-{env_name}.svc.cluster.local:9090"
    assert objects["HorizontalPodAutoscaler", "product-agent-service"]["spec"]["maxReplicas"] == (
        4 if env_name == "production" else 2
    )
    assert config["MARA_STORAGE"] == "aurora" and config["AWS_REGION"] == "ap-southeast-1"
    assert config["AURORA_CLUSTER_ARN"] and "AURORA_SECRET_ARN" not in config
    assert "MONGODB_DATABASE" not in config and "mara-atlas" not in str(objects)
else:
    assert "AURORA_CLUSTER_ARN" not in config and "MARA_STORAGE" not in config
secrets = set()
for role in ("orchestrator", "planner", "profile", "product"):
    name = role if role == "orchestrator" else f"{role}-agent-service"
    pod = objects["Deployment", name]["spec"]["template"]["spec"]
    refs = [e for e in pod["containers"][0]["env"] if e["name"] == "MONGODB_URI"]
    expected = {"name": "MONGODB_URI", "valueFrom": {"secretKeyRef": {"name": "mara-atlas", "key": role}}}
    assert refs == ([expected] if atlas else [])
    arns = [e["value"] for e in pod["containers"][0]["env"] if e["name"] == "AURORA_SECRET_ARN"]
    if options.environment:
        assert pod["serviceAccountName"] == f"mara-{role}"
        assert ("ServiceAccount", f"mara-{role}") in objects
        arn, = arns
        assert arn and arn not in secrets
        secrets.add(arn)
    else:
        assert not arns and ("ServiceAccount", f"mara-{role}") not in objects
print("Verified private routing, agent placement, HPA bounds, model routing and data stores.")
