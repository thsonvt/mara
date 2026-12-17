import asyncio
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from app.common import config, context, mongo
from app.common.a2a import _inject_session_header
from app.common.model import GatewayClient
from app.services.orchestrator import ChatRequest, _begin_chat, chat_models
from app.services.session_middleware import SessionHeaderMiddleware
from fastapi import HTTPException
from google.adk.models.lite_llm import LiteLLMClient


class ModelRoutingTests(unittest.IsolatedAsyncioTestCase):
    async def test_slow_qwen_budget_is_isolated_from_cloud_models(self):
        messages = [{"role": "system", "content": "Use tools."}]
        with patch.object(config, "COMPACT_QWEN", True), \
             patch.object(LiteLLMClient, "acompletion", new_callable=AsyncMock) as send:
            client = GatewayClient()
            await client.acompletion(model="openai/mara-qwen", messages=messages)
            self.assertEqual(send.call_args.kwargs["max_tokens"], 192)
            self.assertIn("60 words", send.call_args.kwargs["messages"][0]["content"])
            self.assertEqual(messages[0]["content"], "Use tools.")
            token = context.model_override.set("mara-nova")
            try:
                await client.acompletion(model="openai/mara-qwen", messages=messages)
            finally:
                context.model_override.reset(token)
            self.assertNotIn("max_tokens", send.call_args.kwargs)
            self.assertEqual(send.call_args.kwargs["messages"], messages)

    def test_cloud_is_opt_in_and_unknown_routes_are_rejected_before_writes(self):
        for enabled, model in [(False, "mara-nova"), (True, "unlisted")]:
            with patch.object(config, "BEDROCK_ENABLED", enabled), patch.object(mongo, "init_session") as init:
                self.assertEqual(bool(chat_models()), enabled)
                with self.assertRaises(HTTPException) as error:
                    _begin_chat("s", ChatRequest(userId="alice", message="test", model=model))
                self.assertEqual(error.exception.status_code, 400)
                init.assert_not_called()

    def test_existing_local_history_cannot_be_switched_to_bedrock(self):
        with patch.object(config, "BEDROCK_ENABLED", True), \
             patch.object(mongo, "init_session", return_value={"user_id": "alice"}), \
             patch.object(mongo, "append_message") as append:
            with self.assertRaises(HTTPException) as error:
                _begin_chat("s", ChatRequest(userId="alice", message="test", model="mara-haiku"))
            self.assertEqual(error.exception.status_code, 409)
            append.assert_not_called()

    async def test_concurrent_a2a_calls_keep_their_own_model_and_session(self):
        async def agent(scope, receive, send):
            await asyncio.sleep(0)
            request = httpx.Request("POST", "http://product")
            await _inject_session_header(request)
            await GatewayClient().acompletion(model="openai/mara-qwen")
            self.assertEqual(request.headers.get(context.MODEL_HEADER), scope["expected"])

        async def invoke(role, model):
            headers = [(b"x-session-id", role.encode())]
            if model:
                headers.append((b"x-mara-model", model.encode()))
            scope = {"type": "http", "headers": headers, "expected": model}
            await SessionHeaderMiddleware(agent)(scope, None, None)
            self.assertIsNone(context.get_session_id())
            self.assertIsNone(context.model_override.get())

        with patch.object(config, "BEDROCK_ENABLED", True), \
             patch.object(LiteLLMClient, "acompletion", new_callable=AsyncMock) as client:
            await asyncio.gather(invoke("a", "mara-nova"), invoke("b", "mara-haiku"), invoke("c", None))
            routes = {c.kwargs["extra_body"]["litellm_session_id"]: c.kwargs["model"]
                      for c in client.await_args_list}
            self.assertEqual(routes, {"a": "openai/mara-nova", "b": "openai/mara-haiku", "c": "openai/mara-qwen"})
