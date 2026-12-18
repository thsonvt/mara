"""Run against the port-forwarded orchestrator. Only staging may create chats."""

import argparse
import json
import math
import uuid
from contextlib import closing
from http.client import HTTPConnection, HTTPException


def require(condition, reason):
    if not condition:
        raise SystemExit(f"MARA smoke failed: {reason}")


def request(path, payload=None, expected=200):
    # A direct loopback connection never uses proxies or follows redirects.
    with closing(HTTPConnection("127.0.0.1", 18080, timeout=120)) as conn:
        if payload is None:
            conn.request("GET", path)
        else:
            conn.request("POST", path, json.dumps(payload), {"Content-Type": "application/json"})
        response = conn.getresponse()
        require(response.status == expected, f"expected HTTP {expected}, got {response.status}")
        if expected == 200:
            return json.load(response)


def valid_product(row):
    return (
        isinstance(row, dict)
        and all(
            isinstance(row.get(k), str) and row[k].strip()
            for k in ("name", "brand", "category", "description")
        )
        and all(type(row.get(k)) in (int, float) and math.isfinite(row[k]) for k in ("price", "rating"))
        and row["price"] >= 0
        and type(row.get("reviews_count")) is int
        and isinstance(row.get("size_options"), list)
        and all(isinstance(size, str) for size in row["size_options"])
        and isinstance(row.get("attributes"), dict)
        and all(isinstance(row["attributes"].get(k), bool) for k in ("waterproof", "eco_friendly"))
    )


def check_chat(catalog):
    sid = str(uuid.uuid4())
    transcript = []
    count = 0
    # No model override selects Qwen. Both prompts hit the bounded compact path.
    for question in (
        "Find a waterproof rain jacket in size M up to $150.",
        "Now show one eco-friendly waterproof rain jacket in size M up to $150.",
    ):
        answer = request("/api/chat", {"sessionId": sid, "userId": "user001", "message": question})
        require(answer["sessionId"] == sid and answer["reply"].strip(), "chat response")
        transcript.extend([("user", question), ("assistant", answer["reply"])])
        trace = request(f"/api/trace/{sid}")
        session = trace["session"]
        require(
            session["session_id"] == sid and session["user_id"] == "user001" and session["model"] is None,
            "session binding",
        )
        require([(m["role"], m["content"]) for m in session["messages"]] == transcript, "transcript")
        require(
            trace["agentState"]["status"] == "completed"
            and len(trace["adkEvents"]) >= len(transcript)
            and all(event.get("event_id") for event in trace["adkEvents"]),
            "incomplete agent trace",
        )
        calls = trace["toolInvocations"]
        require(
            len(calls) == answer["toolCallCount"] and not any(c.get("error") for c in calls), "tool audit"
        )
        searches = [c for c in calls[count:] if c["tool_name"] == "search_products"]
        require(len(searches) == 1, "expected one catalog search per turn")
        matches = {p["name"]: p["price"] for p in json.loads(searches[0]["output"])}
        names = answer["recommendedNames"]
        require(
            isinstance(names, list) and names and names == trace["recommendedNames"],
            "missing recommendations",
        )
        for name in names:
            item = catalog.get(name)
            require(
                item
                and item["category"] == "rain_jackets"
                and item["attributes"]["waterproof"]
                and "M" in item["size_options"]
                and item["price"] <= 150
                and (not count or item["attributes"]["eco_friendly"])
                and matches.get(name) == item["price"]
                and name in answer["reply"]
                and f"${item['price']:.2f}" in answer["reply"],
                "recommendation not grounded in filtered catalog",
            )
        count = len(calls)
    request("/api/chat", {"sessionId": sid, "userId": "user002", "message": "Check session ownership."}, 409)


def run(environment):
    storage = request("/api/storage")
    require(
        storage["backend"] == "aurora" and storage["environment"] == environment,
        "wrong storage or environment",
    )
    require(isinstance(request("/api/chat/models"), dict), "orchestrator health")
    products = request("/api/products")
    require(
        isinstance(products, list) and products and all(map(valid_product, products)),
        "empty or invalid catalog",
    )
    if environment == "staging":
        catalog = {p["name"]: p for p in products}
        require(len(products) == len(catalog) == 135, "staging fixture count")
        check_chat(catalog)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("environment", choices=("staging", "production"))
    environment = parser.parse_args().environment
    try:
        run(environment)
    except (OSError, HTTPException, LookupError, TypeError, ValueError, AttributeError, OverflowError):
        # A raw exception could include a response body, product or shopper data.
        raise SystemExit("MARA smoke failed: connection error or unexpected response") from None
    print(f"MARA {environment} smoke passed")


if __name__ == "__main__":
    main()
