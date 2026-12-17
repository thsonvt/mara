"""Run the release gate offline, including its production read-only guard."""

import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

import smoke


class SmokeTests(unittest.TestCase):
    def setUp(self):
        self.connection = self.enterContext(patch.object(smoke, "HTTPConnection")).return_value
        self.connection.getresponse.side_effect = self.response
        self.environment = "staging"
        self.storage = "aurora"
        self.catalog: list[dict] = [
            {
                "name": f"Jacket {i}",
                "brand": "Test",
                "description": "Waterproof",
                "price": 150,
                "rating": 4.5,
                "reviews_count": 1,
                "category": "rain_jackets",
                "size_options": ["M"],
                "attributes": {"waterproof": True, "eco_friendly": True},
            }
            for i in range(135)
        ]
        self.messages = []
        self.posts = []
        self.names = ["Jacket 0"]
        self.status = "completed"
        self.collision = 409

    def response(self):
        data: object
        method, path, *args = self.connection.request.call_args.args
        if method == "POST":
            post = json.loads(args[0])
            self.posts.append(post)
            if post["userId"] != "user001":
                return Mock(status=self.collision)
            reply = "Jacket 0 — $150.00"
            self.messages.extend(
                [{"role": "user", "content": post["message"]}, {"role": "assistant", "content": reply}]
            )
            data = {
                "sessionId": post["sessionId"],
                "toolCallCount": len(self.posts),
                "recommendedNames": self.names,
                "reply": reply,
            }
        elif path.startswith("/api/trace/"):
            call = {"tool_name": "search_products", "output": json.dumps(self.catalog[:1])}
            data = {
                "session": {
                    "session_id": path.split("/")[-1],
                    "user_id": "user001",
                    "model": None,
                    "messages": self.messages,
                },
                "agentState": {"status": self.status},
                "adkEvents": [{"event_id": str(i)} for i in range(len(self.messages))],
                "toolInvocations": [call] * len(self.posts),
                "recommendedNames": self.names,
            }
        else:
            data = {
                "/api/chat/models": {},
                "/api/storage": {"backend": self.storage, "environment": self.environment},
                "/api/products": self.catalog,
            }[path]
        return Mock(status=200, read=lambda: json.dumps(data).encode())

    def test_staging_uses_same_qwen_session_and_checks_collision(self):
        smoke.run("staging")
        self.assertEqual([p["userId"] for p in self.posts], ["user001", "user001", "user002"])
        self.assertEqual(len({p["sessionId"] for p in self.posts}), 1)
        self.assertTrue(all(p.get("model") is None for p in self.posts))

    def test_production_read_only_and_accepts_non_fixture_catalog(self):
        self.environment = "production"
        self.catalog = [dict(self.catalog[0], name="New product", category="socks")]
        smoke.run("production")
        self.assertEqual([c.args[0] for c in self.connection.request.call_args_list], ["GET"] * 3)

    def test_empty_or_invalid_catalog_blocks_production(self):
        self.environment = "production"
        for catalog in ([], [{"name": "Incomplete"}], [dict(self.catalog[0], price=True)]):
            self.catalog = list(catalog)
            with self.assertRaises(SystemExit):
                smoke.run("production")
        self.assertFalse(self.posts)

    def test_wrong_target_or_fixture_count_blocks_chat(self):
        for self.environment, self.storage in (("production", "aurora"), ("staging", "mongodb")):
            with self.assertRaises(SystemExit):
                smoke.run("staging")
        self.storage = "aurora"
        self.catalog.pop()
        with self.assertRaises(SystemExit):
            smoke.run("staging")
        self.assertFalse(self.posts)

    def test_failed_trace_blocks_release(self):
        self.status = "failed"
        with self.assertRaisesRegex(SystemExit, "trace"):
            smoke.run("staging")

    def test_ungrounded_reply_blocks_release(self):
        self.names = ["Invented"]
        with self.assertRaisesRegex(SystemExit, "grounded"):
            smoke.run("staging")

    def test_missing_size_blocks_release(self):
        self.catalog[0]["size_options"] = ["L"]
        with self.assertRaisesRegex(SystemExit, "grounded"):
            smoke.run("staging")

    def test_empty_recommendations_block_release(self):
        self.names = []
        with self.assertRaisesRegex(SystemExit, "missing recommendations"):
            smoke.run("staging")

    def test_collision_must_be_rejected(self):
        self.collision = 200
        with self.assertRaisesRegex(SystemExit, "409"):
            smoke.run("staging")

    def test_no_payload_in_failure_message(self):
        self.connection.getresponse.side_effect = ValueError("sensitive")
        output = io.StringIO()
        with (
            patch("sys.argv", ["smoke.py", "staging"]),
            redirect_stdout(output),
            self.assertRaises(SystemExit) as exc,
        ):
            smoke.main()
        self.assertNotIn("sensitive", str(exc.exception) + output.getvalue())
