"""Application queries for the MARA Aurora PostgreSQL database."""
from __future__ import annotations

import json
import os
from functools import cache

from .data_api import DataAPI


@cache
def _api():
    return DataAPI(os.environ["AURORA_CLUSTER_ARN"], os.environ["AURORA_SECRET_ARN"])


def query(sql: str, **params) -> list[dict]:
    return _api().execute(sql, **params)


def _one(sql, **params):
    rows = query(sql, **params)
    return rows[0] if rows else None


def _history(sql, **params):
    # Bound each Data API response even when a tool returns large text.
    rows = []
    after = 0
    while True:
        page = query(sql + " AND seq > :after ORDER BY seq LIMIT 12", after=after, **params)
        for row in page:
            after = row.pop("seq")
            rows.append(row)
        if len(page) < 12:
            return rows


def init_session(session_id, user_id, model=None):
    query("""INSERT INTO sessions(session_id, user_id, model) VALUES (:sid, :uid, :model)
             ON CONFLICT (session_id) DO NOTHING""", sid=session_id, uid=user_id, model=model)
    return _one("SELECT user_id, model FROM sessions WHERE session_id = :sid", sid=session_id)


def append_message(session_id, role, content):
    query("""WITH touched AS (
                 UPDATE sessions SET updated_at = now() WHERE session_id = :sid RETURNING session_id
             )
             INSERT INTO messages(session_id, role, content)
             SELECT session_id, :role, :content FROM touched""", sid=session_id, role=role, content=content)


def find_session(session_id):
    row = _one("SELECT * FROM sessions WHERE session_id = :sid", sid=session_id)
    if row:
        row["messages"] = _history(
            "SELECT seq, role, content, timestamp FROM messages WHERE session_id = :sid", sid=session_id)
    return row


def list_sessions(user_id):
    return query("""
        SELECT s.session_id, s.created_at, s.updated_at, s.starred,
               (SELECT count(*) FROM messages m WHERE m.session_id = s.session_id) AS message_count,
               (SELECT left(m.content, 121) FROM messages m WHERE m.session_id = s.session_id
                AND m.role = 'user' ORDER BY seq LIMIT 1) AS preview
        FROM sessions s WHERE user_id = :uid ORDER BY updated_at DESC, session_id LIMIT 20
    """, uid=user_id)


def star_session(session_id, starred):
    query("UPDATE sessions SET starred = :starred WHERE session_id = :sid", sid=session_id, starred=starred)


def create_agent_state(session_id, workflow_type):
    query("""INSERT INTO agent_state(session_id, workflow_type) VALUES (:sid, :workflow)
             ON CONFLICT (session_id) DO UPDATE SET workflow_type = excluded.workflow_type,
             status = 'running', current_step = 'initializing', context = '{}', error = NULL, updated_at = now()
          """, sid=session_id, workflow=workflow_type)


def update_step(session_id, step):
    query("UPDATE agent_state SET current_step = :step, updated_at = now() WHERE session_id = :sid",
          sid=session_id, step=step)


def complete_agent_state(session_id, context):
    query("""UPDATE agent_state SET status = 'completed', current_step = 'done',
             context = CAST(:context AS jsonb), updated_at = now() WHERE session_id = :sid""",
          sid=session_id, context=json.dumps(context))


def fail_agent_state(session_id, error_message):
    query("UPDATE agent_state SET status = 'failed', error = :error, updated_at = now() WHERE session_id = :sid",
          sid=session_id, error=error_message)


def find_agent_state(session_id):
    return _one("SELECT * FROM agent_state WHERE session_id = :sid", sid=session_id)


def log_tool_invocation(session_id, agent_name, tool_name, input_json, output, latency_ms, error=None):
    query("""INSERT INTO tool_invocations(session_id, agent_name, tool_name, input, output, latency_ms, error)
             VALUES (:sid, :agent, :tool, :input, :output, :latency, :error)""",
          sid=session_id, agent=agent_name, tool=tool_name, input=input_json, output=output,
          latency=latency_ms, error=error)


def find_tool_invocations(session_id):
    return _history("SELECT * FROM tool_invocations WHERE session_id = :sid", sid=session_id)


def trace_events(app_name, user_id, session_id):
    return _history("""SELECT seq, event_id, timestamp, event_data FROM adk_events
                       WHERE app_name = :app AND user_id = :uid AND session_id = :sid""",
                    app=app_name, uid=user_id, sid=session_id)


def get_user(user_id):
    row = _one("SELECT profile FROM users WHERE user_id = :uid", uid=user_id)
    return row["profile"] if row else None


def get_memory(user_id):
    return _one("SELECT * FROM user_memory WHERE user_id = :uid", uid=user_id)


def append_facts(user_id, facts):
    query("""INSERT INTO user_memory(user_id, facts) VALUES (:uid, CAST(:facts AS jsonb))
             ON CONFLICT (user_id) DO UPDATE SET facts = user_memory.facts || excluded.facts,
             updated_at = now()""", uid=user_id, facts=json.dumps(facts))


def reset_memory(user_id):
    query("DELETE FROM user_memory WHERE user_id = :uid", uid=user_id)


def catalog(rain_only=False):
    return query("""
        SELECT name, brand, category, price, description, size_options, rating, reviews_count,
               jsonb_build_object('eco_friendly', attributes->'eco_friendly',
                                  'waterproof', attributes->'waterproof') AS attributes
        FROM products WHERE NOT :rain OR (category = 'rain_jackets' AND attributes @> '{"waterproof":true}')
        ORDER BY name
    """, rain=rain_only)


def sample_products():
    return query("SELECT name, brand, category, price, description, size_options, attributes, colors, "
                 "rating, reviews_count, search_text FROM products ORDER BY name LIMIT 3")


def search_products(text, max_price, size, waterproof, eco_friendly, category):
    # Atlas text search matches any term. Build the OR query from normalized lexemes only.
    filters = []
    params = {"terms": text}
    if category is not None:
        filters.append("category = :category")
        params["category"] = category.strip(' ,“”"')
    if max_price is not None:
        filters.append("price <= CAST(:price AS numeric)")
        params["price"] = str(max_price)
    if size is not None:
        filters.append("size_options @> jsonb_build_array(CAST(:size AS text))")
        params["size"] = size
    for key, enabled in (("waterproof", waterproof), ("eco_friendly", eco_friendly)):
        if enabled:
            filters.append(f"attributes->>'{key}' = 'true'")
    where = "".join(" AND " + clause for clause in filters)
    return query(f"""
        SELECT name, brand, category, price, description, size_options, attributes, colors, rating, reviews_count
        FROM products CROSS JOIN (
            SELECT to_tsquery('simple', string_agg(quote_literal(term), ' | ')) AS q
            FROM unnest(tsvector_to_array(to_tsvector('english', :terms))) AS terms(term)
        ) search
        WHERE keywords @@ q {where}
        ORDER BY ts_rank(keywords, q) DESC, name LIMIT 5
    """, **params)
