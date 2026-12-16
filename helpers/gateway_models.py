"""Run in the LiteLLM container to switch the three existing MARA key allowlists."""
import argparse
import json
import os
from urllib.request import Request, urlopen

parser = argparse.ArgumentParser()
parser.add_argument("mode", choices=("local", "hybrid"))
mode = parser.parse_args().mode
local = ["mara-qwen"]
hybrid = [*local, "mara-nova", "mara-haiku"]
target = hybrid if mode == "hybrid" else local
roles = ["mara-planner", "mara-profile", "mara-product"]


def gateway(path, payload=None):
    request = Request(
        "http://127.0.0.1:4000/" + path,
        data=json.dumps(payload).encode() if payload else None,
        headers={"Authorization": "Bearer " + os.environ["LITELLM_MASTER_KEY"],
                 "Content-Type": "application/json"},
    )
    with urlopen(request, timeout=10) as response:
        return json.load(response)


def current_models():
    keys = gateway("key/list?return_full_object=true")["keys"]
    models = {}
    for role in roles:
        matches = [k["models"] for k in keys if k.get("key_alias") == role]
        if len(matches) != 1 or sorted(matches[0]) not in (local, sorted(hybrid)):
            raise SystemExit(f"Check {role} in LiteLLM before replacing its permissions.")
        models[role] = sorted(matches[0])
    return models


for alias, models in current_models().items():
    if models != sorted(target):
        gateway("key/update", {"key_alias": alias, "models": target})
if any(models != sorted(target) for models in current_models().values()):
    raise SystemExit("Some agent keys have unexpected model permissions.")
print(f"Verified {mode} access for {', '.join(roles)}.")
