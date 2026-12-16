"""Pure-ASGI middleware that lifts the ``X-Session-Id`` header off an inbound A2A
request into the session contextvar.

It must be *pure ASGI* (not Starlette's BaseHTTPMiddleware): BaseHTTPMiddleware
runs the downstream app in a separate task, so a contextvar set there would not
be visible to the agent/tool execution. A pure-ASGI wrapper sets the value in the
same async context the request is handled in, so the value propagates down to the
tool call (and, via anyio's thread offloading, to the synchronous MongoDB tools).
"""
from __future__ import annotations

from starlette.responses import PlainTextResponse

from ..common import config, context

_HEADER = context.SESSION_HEADER.lower().encode()
_MODEL = context.MODEL_HEADER.lower().encode()


class SessionHeaderMiddleware:
    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers") or [])
        model = headers.get(_MODEL, b"").decode("latin-1")
        if model and (not config.BEDROCK_ENABLED or model not in config.BEDROCK_MODELS):
            return await PlainTextResponse("Invalid model", status_code=400)(scope, receive, send)
        token = context.set_session_id(headers.get(_HEADER, b"").decode("latin-1") or None)
        model_token = context.model_override.set(model or None)
        try:
            await self.app(scope, receive, send)
        finally:
            # Restore the previous value so a session id can't leak into
            # unrelated work if the underlying task/context is reused.
            context.model_override.reset(model_token)
            context.reset_session_id(token)
