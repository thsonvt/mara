"""ADK sessions are derived from complete events, shared across replicas.

The orchestrator uses the chat session ID, while agents use the A2A context ID.
Each database operation runs in a worker thread because both clients block.
"""

from __future__ import annotations

from typing import Any

import anyio
from google.adk.errors.already_exists_error import AlreadyExistsError
from google.adk.events.event import Event
from google.adk.platform import uuid as platform_uuid
from google.adk.runners import Runner
from google.adk.sessions.base_session_service import (
    BaseSessionService,
    GetSessionConfig,
    ListSessionsResponse,
)
from google.adk.sessions.session import Session

from . import config, mongo

ADK_EVENTS = "adk_events"


class _MongoEvents:
    def __init__(self):
        self._index_ensured = False

    def _collection(self):
        col = mongo.col(ADK_EVENTS)
        if not self._index_ensured:
            col.create_index(
                [("app_name", 1), ("user_id", 1), ("session_id", 1), ("timestamp", 1)],
                name="events_by_session",
            )
            self._index_ensured = True
        return col

    def latest(self, key):
        row = self._collection().find_one(key, sort=[("timestamp", -1)], projection={"timestamp": 1})
        return row["timestamp"] if row else None

    def load(self, key, after, limit):
        if after is not None:
            key = {**key, "timestamp": {"$gte": after}}
        events = [Event.model_validate(row["event_data"]) for row in self._collection().find(key)]
        events.sort(key=lambda event: event.timestamp)
        if limit is None:
            return events
        return events[-limit:] if limit > 0 else []

    def summaries(self, app_name, user_id):
        match = {"app_name": app_name}
        if user_id is not None:
            match["user_id"] = user_id
        for row in self._collection().aggregate(
            [
                {"$match": match},
                {
                    "$group": {
                        "_id": {"session_id": "$session_id", "user_id": "$user_id"},
                        "last_update_time": {"$max": "$timestamp"},
                    }
                },
            ]
        ):
            yield {**row["_id"], "last_update_time": row["last_update_time"]}

    def delete(self, key):
        self._collection().delete_many(key)

    def insert(self, key, event):
        self._collection().insert_one(
            {
                **key,
                "event_id": event.id,
                "timestamp": event.timestamp,
                "event_data": event.model_dump(mode="json"),
            }
        )


class _AuroraEvents:
    _where = "app_name = :app_name AND user_id = :user_id AND session_id = :session_id"

    def __init__(self, query):
        self.query = query

    def latest(self, key):
        rows = self.query(
            f"SELECT timestamp FROM adk_events WHERE {self._where} ORDER BY timestamp DESC LIMIT 1", **key
        )
        return rows[0]["timestamp"] if rows else None

    def load(self, key, after, limit):
        params = dict(key)
        where = self._where
        if after is not None:
            where += " AND timestamp >= :after_time"
            params["after_time"] = after
        events: list[Event] = []
        # Page newest first to bound Data API responses and avoid reading older events for latest-N.
        while limit is None or len(events) < limit:
            size = 15 if limit is None else min(15, limit - len(events))
            rows = self.query(
                f"""SELECT seq, timestamp, event_data
                    FROM adk_events WHERE {where}
                    ORDER BY timestamp DESC, seq DESC LIMIT :page_size""",
                **params,
                page_size=size,
            )
            events.extend(Event.model_validate(row["event_data"]) for row in rows)
            if len(rows) < size:
                break
            if "before_seq" not in params:
                where += " AND (timestamp, seq) < (:before_time, :before_seq)"
            params.update(before_time=rows[-1]["timestamp"], before_seq=rows[-1]["seq"])
        events.reverse()
        return events

    def summaries(self, app_name, user_id):
        params = {"app_name": app_name}
        where = "app_name = :app_name"
        if user_id is not None:
            where += " AND user_id = :user_id"
            params["user_id"] = user_id
        while True:
            rows = self.query(
                f"""SELECT user_id, session_id, max(timestamp) AS last_update_time
                    FROM adk_events WHERE {where}
                    GROUP BY user_id, session_id ORDER BY user_id, session_id LIMIT 100""",
                **params,
            )
            yield from rows
            if len(rows) < 100:
                break
            if "last_user" not in params:
                where += " AND (user_id, session_id) > (:last_user, :last_session)"
            params.update(last_user=rows[-1]["user_id"], last_session=rows[-1]["session_id"])

    def delete(self, key):
        self.query(f"DELETE FROM adk_events WHERE {self._where}", **key)

    def insert(self, key, event):
        self.query(
            """INSERT INTO adk_events (app_name, user_id, session_id, event_id, timestamp, event_data)
               VALUES (:app_name, :user_id, :session_id, :event_id, :ts, CAST(:data AS jsonb))
               ON CONFLICT (app_name, user_id, session_id, event_id) DO NOTHING""",
            **key,
            event_id=event.id,
            ts=event.timestamp,
            data=event.model_dump_json(),
        )


class EventSessionService(BaseSessionService):
    def __init__(self, events: _MongoEvents | _AuroraEvents):
        self._events = events

    @staticmethod
    def _key(app_name: str, user_id: str, session_id: str) -> dict[str, str]:
        return {"app_name": app_name, "user_id": user_id, "session_id": session_id}

    async def create_session(
        self,
        *,
        app_name: str,
        user_id: str,
        state: dict[str, Any] | None = None,
        session_id: str | None = None,
    ) -> Session:
        sid = (session_id or "").strip() or platform_uuid.new_uuid()
        key = self._key(app_name, user_id, sid)
        if await anyio.to_thread.run_sync(self._events.latest, key) is not None:
            raise AlreadyExistsError(f"Session with id {sid} already exists.")
        return Session(id=sid, app_name=app_name, user_id=user_id, state=state or {}, last_update_time=0.0)

    async def get_session(
        self,
        *,
        app_name: str,
        user_id: str,
        session_id: str,
        config: GetSessionConfig | None = None,
    ) -> Session | None:
        def _get() -> Session | None:
            key = self._key(app_name, user_id, session_id)
            latest = self._events.latest(key)
            if latest is None:
                return None
            return Session(
                id=session_id,
                app_name=app_name,
                user_id=user_id,
                events=self._events.load(
                    key,
                    config.after_timestamp if config else None,
                    config.num_recent_events if config else None,
                ),
                last_update_time=latest,
            )

        return await anyio.to_thread.run_sync(_get)

    async def list_sessions(self, *, app_name: str, user_id: str | None = None) -> ListSessionsResponse:
        def _list() -> ListSessionsResponse:
            return ListSessionsResponse(
                sessions=[
                    Session(
                        id=row["session_id"],
                        app_name=app_name,
                        user_id=row["user_id"],
                        last_update_time=row["last_update_time"],
                    )
                    for row in self._events.summaries(app_name, user_id)
                ]
            )

        return await anyio.to_thread.run_sync(_list)

    async def delete_session(self, *, app_name: str, user_id: str, session_id: str) -> None:
        await anyio.to_thread.run_sync(self._events.delete, self._key(app_name, user_id, session_id))

    async def append_event(self, session: Session, event: Event) -> Event:
        if event.partial:
            return event
        event = await super().append_event(session=session, event=event)
        session.last_update_time = event.timestamp
        key = self._key(session.app_name, session.user_id, session.id)
        await anyio.to_thread.run_sync(self._events.insert, key, event)
        return event


def build_session_service() -> EventSessionService:
    if config.STORAGE == "aurora":
        from .aurora import query

        return EventSessionService(_AuroraEvents(query))
    return EventSessionService(_MongoEvents())


def build_a2a_runner(agent) -> Runner:
    """Build a Runner whose sessions persist in the configured database.

    Mirrors ``to_a2a``'s default runner (in-memory artifact/memory/credential
    services) but swaps the session service, so each A2A agent's conversation —
    addressed by the A2A ``context_id`` — is stored in the data plane.
    """
    from google.adk.artifacts.in_memory_artifact_service import InMemoryArtifactService
    from google.adk.auth.credential_service.in_memory_credential_service import (
        InMemoryCredentialService,
    )
    from google.adk.memory.in_memory_memory_service import InMemoryMemoryService

    return Runner(
        app_name=agent.name,
        agent=agent,
        session_service=build_session_service(),
        artifact_service=InMemoryArtifactService(),
        memory_service=InMemoryMemoryService(),
        credential_service=InMemoryCredentialService(),
        # No session document exists until there are events, so the Runner must
        # create the session on first use.
        auto_create_session=True,
    )
