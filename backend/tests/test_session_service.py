"""Exercise session behavior offline with the SQL understood by both databases."""

import json
import sqlite3
import threading
import unittest
from unittest.mock import patch

from app.common import session_service as sessions
from google.adk.errors.already_exists_error import AlreadyExistsError
from google.adk.events.event import Event
from google.adk.sessions.base_session_service import GetSessionConfig


class AuroraSessionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.key: dict = {"app_name": "planner", "user_id": "alice", "session_id": "chat"}
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.execute("""
            CREATE TABLE adk_events (
                seq INTEGER PRIMARY KEY, app_name TEXT, user_id TEXT, session_id TEXT,
                event_id TEXT, timestamp REAL, event_data TEXT,
                UNIQUE (app_name, user_id, session_id, event_id)
            )
        """)

    def query(self, sql, **params):
        self.assertIsNot(threading.current_thread(), threading.main_thread())
        sql = sql.replace("AS jsonb", "AS text")
        rows = [dict(row) for row in self.db.execute(sql, params)]
        for row in rows:
            if "event_data" in row:
                row["event_data"] = json.loads(row["event_data"])
        return rows

    def service(self):
        with patch.object(sessions.config, "STORAGE", "aurora"), patch("app.common.aurora.query", self.query):
            return sessions.build_session_service()

    async def test_replay_after_restart(self):
        service = self.service()
        session = await service.create_session(**self.key)
        await service.append_event(session, Event(author="user", partial=True))
        self.assertIsNone(await service.get_session(**self.key))
        for i in range(36):
            event = Event(author="user", id=f"e{i}", timestamp=100 + i // 2)
            await service.append_event(session, event)
        await service.append_event(session, event)

        service = self.service()
        with self.assertRaises(AlreadyExistsError):
            await service.create_session(**self.key)
        restored = await service.get_session(**self.key)
        self.assertEqual([e.id for e in restored.events], [f"e{i}" for i in range(36)])
        self.assertEqual(restored.last_update_time, 117)
        for after, n, expected in (
            (116, 10, ["e32", "e33", "e34", "e35"]),
            (100, 3, ["e33", "e34", "e35"]),
            (118, None, []),
            (100, 0, []),
        ):
            config = GetSessionConfig(after_timestamp=after, num_recent_events=n)
            result = await service.get_session(**self.key, config=config)
            self.assertEqual([e.id for e in result.events], expected)
            self.assertEqual(result.last_update_time, 117)

    async def test_list_and_delete_isolate_user_and_app(self):
        service = self.service()
        keys = [self.key, dict(self.key, user_id="bob"), dict(self.key, app_name="profile")]
        for key in keys:
            session = await service.create_session(**key)
            await service.append_event(session, Event(author="user", id="same", timestamp=20))
        result = await service.list_sessions(app_name="planner")
        self.assertCountEqual([s.user_id for s in result.sessions], ["alice", "bob"])
        result = await service.list_sessions(app_name="planner", user_id="alice")
        self.assertEqual([(s.id, s.last_update_time) for s in result.sessions], [("chat", 20)])
        await service.delete_session(**self.key)
        self.assertIsNone(await service.get_session(**self.key))
        for key in keys[1:]:
            self.assertIsNotNone(await service.get_session(**key))

    async def test_list_spans_pages(self):
        self.db.executemany(
            "INSERT INTO adk_events (app_name, user_id, session_id, timestamp) VALUES ('planner', 'alice', ?, 10)",
            [(str(i),) for i in range(103)],
        )
        result = await self.service().list_sessions(app_name="planner", user_id="alice")
        self.assertCountEqual([s.id for s in result.sessions], [str(i) for i in range(103)])

    async def test_mongo_path(self):
        with patch.object(sessions.config, "STORAGE", "mongodb"), patch.object(sessions.mongo, "col") as col:
            service = sessions.build_session_service()
            col.return_value.find_one.return_value = None
            session = await service.create_session(**self.key)
            await service.append_event(session, Event(author="user", id="event"))
            saved = col.return_value.insert_one.call_args.args[0]
            col.return_value.find_one.return_value = saved
            col.return_value.find.return_value = [saved]
            restored = await service.get_session(**self.key)
            assert restored is not None
            self.assertEqual(restored.events[0].id, "event")
