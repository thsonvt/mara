-- One statement per block for RDS Data API.
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

CREATE TABLE products (
    name text PRIMARY KEY, brand text NOT NULL, category text NOT NULL,
    price numeric(12,2) NOT NULL CHECK (price >= 0),
    description text NOT NULL, size_options jsonb NOT NULL,
    attributes jsonb NOT NULL, colors jsonb, rating numeric, reviews_count integer,
    search_text text,
    keywords tsvector GENERATED ALWAYS AS
        (to_tsvector('english', name || ' ' || brand || ' ' || description)) STORED
);

CREATE INDEX product_terms ON products USING gin (keywords);

CREATE TABLE users (user_id text PRIMARY KEY, profile jsonb NOT NULL);

CREATE TABLE user_memory (
    user_id text PRIMARY KEY REFERENCES users, facts jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sessions (
    session_id text PRIMARY KEY, user_id text NOT NULL, model text, starred boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX recent_sessions ON sessions (user_id, updated_at DESC);

CREATE TABLE messages (
    seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    session_id text NOT NULL REFERENCES sessions, role text NOT NULL, content text NOT NULL,
    timestamp timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX messages_by_session ON messages (session_id, seq);

CREATE TABLE agent_state (
    session_id text PRIMARY KEY REFERENCES sessions, workflow_type text NOT NULL,
    status text NOT NULL DEFAULT 'running', current_step text NOT NULL DEFAULT 'initializing',
    context jsonb NOT NULL DEFAULT '{}', error text,
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE tool_invocations (
    seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    session_id text NOT NULL, agent_name text NOT NULL, tool_name text NOT NULL,
    input text NOT NULL, output text NOT NULL, latency_ms integer NOT NULL, error text,
    timestamp timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX calls_by_session ON tool_invocations (session_id, seq);

CREATE TABLE adk_events (
    seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    app_name text NOT NULL, user_id text NOT NULL, session_id text NOT NULL,
    event_id text NOT NULL, timestamp double precision NOT NULL, event_data jsonb NOT NULL,
    UNIQUE (app_name, user_id, session_id, event_id)
);

CREATE INDEX events_by_session ON adk_events (app_name, user_id, session_id, timestamp, seq);

GRANT SELECT, INSERT, UPDATE ON sessions, agent_state TO mara_orchestrator;

GRANT SELECT, INSERT ON messages TO mara_orchestrator;

GRANT SELECT ON tool_invocations, users, products TO mara_orchestrator;

GRANT SELECT, DELETE ON user_memory TO mara_orchestrator;

GRANT SELECT ON users TO mara_profile;

GRANT SELECT, INSERT, UPDATE ON user_memory TO mara_profile;

GRANT SELECT ON products TO mara_product;

GRANT INSERT ON tool_invocations TO mara_product, mara_profile;

GRANT SELECT, INSERT, DELETE ON adk_events TO mara_orchestrator, mara_planner, mara_product, mara_profile;

ALTER TABLE adk_events ENABLE ROW LEVEL SECURITY;

CREATE POLICY chat_events ON adk_events TO mara_orchestrator USING (app_name = 'retail-advisor');

CREATE POLICY planner_events ON adk_events TO mara_planner USING (app_name = 'PlannerAgent');

CREATE POLICY product_events ON adk_events TO mara_product USING (app_name = 'ProductAgent');

CREATE POLICY profile_events ON adk_events TO mara_profile USING (app_name = 'ProfileAgent');
