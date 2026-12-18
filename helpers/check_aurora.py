"""Run migration and API checks against an isolated local PostgreSQL cluster. No AWS calls."""
import asyncio
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app.common import aurora
from app.common.data_api import DataAPI
from fastapi.testclient import TestClient
from google.adk.events.event import Event
from setup_aurora import SERVICES, create_staging_database, initialize, verify_staging


class LocalSQL:
    """Replace only the Data API transport, using a private Unix socket and synthetic data."""

    def __init__(self, socket):
        self.role = "mara_admin"
        self.psql = subprocess.Popen(
            ["psql", "-XqAt", "-v", "ON_ERROR_STOP=1", "-h", socket, "-U", self.role, "-d", "postgres"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        )

    def execute_statement(self, sql, parameters, **kwargs):
        for param in parameters:
            name, field = param["name"], param["value"]
            if "isNull" in field:
                value = "NULL"
            else:
                # Dollar quoting keeps the fixture text and nested JSON intact.
                raw = str(next(iter(field.values())))
                assert "$fixture$" not in raw
                value = f"$fixture${raw}$fixture$"
            sql = re.sub(rf":{name}\b", lambda _, value=value: value, sql)
        cmd = f"SET ROLE {self.role};\n{sql};\n\\echo __end__\n"
        self.psql.stdin.write(cmd)
        self.psql.stdin.flush()
        records = []
        for line in self.psql.stdout:
            if line.strip() == "__end__":
                return {"records": records}
            records.append([{"stringValue": line.strip()}])
        raise RuntimeError("psql failed")

    def close(self):
        self.psql.stdin.close()
        self.psql.wait()
        self.psql.stdout.close()


async def replay(service, key):
    session = await service.create_session(**key)
    for i in range(17):
        await service.append_event(session, Event(id=str(i), author="user", timestamp=100 + i))
    fresh = await service.get_session(**key)
    assert [event.id for event in fresh.events] == [str(i) for i in range(17)]


def exercise(sql):
    from app.common import tools
    from app.services import orchestrator as api

    assert api.db is aurora
    private = {"Status": "available", "VPCNetworkingEnabled": True,
               "InternetAccessGatewayEnabled": False, "StorageEncrypted": True}
    verify_staging(private)
    verify_staging({**private, "StorageEncrypted": False, "StorageEncryptionType": "sse-rds"})
    verify_staging({**private, "StorageEncryptionType": "sse-kms"})
    for changed in ({"InternetAccessGatewayEnabled": True}, {"VPCNetworkingEnabled": False},
                    {"StorageEncryptionType": "none"}, {"StorageEncrypted": False},
                    {"StorageEncryptionType": "unknown"},
                    {"Status": "modifying"}, {"InternetAccessGatewayEnabled": None}):
        try:
            verify_staging({**private, **changed})
        except SystemExit:
            continue
        raise AssertionError("An unverified network must block staging setup")
    for _ in range(2):
        create_staging_database(aurora._api())
        assert aurora._api().target["database"] == "mara"
    run = aurora.query
    for environment in ("production", "staging", "staging"):
        run("BEGIN")
        initialize(run, {service: "test_only" for service in SERVICES}, environment=environment)
        run("COMMIT")
        if environment == "production":
            assert run("SELECT count(*) AS n FROM users") == [{"n": 0}]
            assert run("SELECT count(*) AS n FROM products") == [{"n": 0}]
    sql.role = "mara_profile"
    assert not run("SELECT has_table_privilege(current_user, 'products', 'INSERT') AS allowed")[0]["allowed"]
    assert "Alice" in tools.get_user_profile("user001")["result"]
    for fact in ("size M", "it's waterproof"):
        tools.update_user_memory("user001", [fact])
    assert aurora.get_memory("user001")["facts"] == ["size M", "it's waterproof"]
    assert aurora.get_memory("user002") is None
    sql.role = "mara_product"
    assert not run("SELECT has_table_privilege(current_user, 'users', 'SELECT') AS allowed")[0]["allowed"]
    items = json.loads(tools.search_products("rain jacket", 150, "M", True, None, "rain_jackets")["result"])
    assert len(items) == 5 and all(p["price"] <= 150 and "M" in p["size_options"]
                                   and p["attributes"]["waterproof"] for p in items)
    assert not aurora.search_products("rain jacket", 1, None, None, None, None)
    assert not aurora.search_products("jacket", None, None, None, None, "x' OR true --")
    eco = aurora.search_products("jacket", None, None, None, True, None)
    assert eco and all(p["attributes"]["eco_friendly"] for p in eco)

    sql.role = "mara_orchestrator"
    with TestClient(api.app) as client:
        assert client.get("/api/storage").json() == {"backend": "aurora"}
        assert len(client.get("/api/products").json()) == 135
        assert client.get("/api/rain-jackets").json()
        assert client.delete("/api/profile/user001/memory").status_code == 204
        assert client.get("/api/profile/user001").json()["memory"] == {}
        req = {"message": "rain jacket", "userId": "user001"}
        with patch.object(api, "_run_planner", new=AsyncMock(return_value=items[0]["name"])):
            sid = client.post("/api/chat", json=req).json()["sessionId"]
            req["sessionId"] = sid
            assert client.post("/api/chat", json={**req, "userId": "user002"}).status_code == 409
            sql.role = "mara_product"
            aurora.log_tool_invocation(sid, "ProductAgent", "search_products", "{}", json.dumps(items), 12)
            sql.role = "mara_orchestrator"
            assert client.post("/api/chat", json=req).json()["recommendedNames"] == [items[0]["name"]]
        key = {"app_name": api.APP_NAME, "user_id": "user001", "session_id": sid}
        asyncio.run(replay(api._session_service, key))
        trace = client.get(f"/api/trace/{sid}").json()
        assert len(trace["adkEvents"]) == 17 and len(trace["session"]["messages"]) == 4
        assert trace["agentState"]["status"] == "completed" and len(trace["toolInvocations"]) == 1
        assert client.put(f"/api/sessions/{sid}/star?starred=true").status_code == 204
        summary = client.get("/api/sessions/user/user001").json()[0]
        assert summary["starred"] and summary["messageCount"] == 4 and summary["preview"] == "rain jacket"
        aurora.fail_agent_state(sid, "test")
        aurora.create_agent_state(sid, "retry")
        assert not aurora.find_agent_state(sid).get("error")
        sql.role = "mara_planner"
        assert run("SELECT count(*) AS n FROM adk_events") == [{"n": 0}]
        asyncio.run(replay(api._session_service, {**key, "app_name": "PlannerAgent"}))


def main():
    os.environ.update(MARA_STORAGE="aurora", AURORA_CLUSTER_ARN="local", AURORA_SECRET_ARN="local",
                      LITELLM_LOCAL_MODEL_COST_MAP="True")
    with tempfile.TemporaryDirectory(prefix="mara-pg-", dir="/tmp") as root:
        data = str(Path(root) / "db")
        subprocess.run(["initdb", "-D", data, "-U", "mara_admin", "--no-locale", "-E", "UTF8",
                        "--auth=trust"], check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["pg_ctl", "-D", data, "-l", root + "/postgres.log",
                        "-o", f"-k {root} -h ''", "start"], check=True)
        try:
            sql = LocalSQL(root)
            try:
                with patch("boto3.client", return_value=sql), patch.object(aurora, "_api", return_value=DataAPI("local", "local")):
                    exercise(sql)
            finally:
                sql.close()
        finally:
            subprocess.run(["pg_ctl", "-D", data, "stop"], check=True)
    print("PostgreSQL schema, grants, fixtures, chat, events, profile, search and trace checks passed.")


if __name__ == "__main__":
    main()
