import unittest
from unittest.mock import patch

from google.adk.events import Event
from google.genai import types

from app.services import orchestrator


class PlannerResponseTests(unittest.IsolatedAsyncioTestCase):
    async def test_remote_task_state_controls_whether_text_is_a_reply(self):
        for state, text in [
            ("TASK_STATE_FAILED", "'A2AClientError' object has no attribute 'status_code'"),
            ("TASK_STATE_COMPLETED", "The rain jacket costs $135."),
        ]:
            event = Event(
                author="PlannerAgent",
                content=types.Content(role="model", parts=[types.Part(text=text)]),
                custom_metadata={"a2a:response": {"status": {"state": state}}},
            )
            with self.subTest(state=state), patch.object(orchestrator, "_runner") as runner, \
                    patch.object(orchestrator, "mongo") as mongo:
                runner.run_async.return_value.__aiter__.return_value = [event]
                mongo.init_session.return_value = {"user_id": "alice"}
                mongo.find_tool_invocations.return_value = []
                result = await orchestrator.chat(orchestrator.ChatRequest(userId="alice", message="jacket"))
                if state == "TASK_STATE_FAILED":
                    self.assertNotIn("A2AClientError", result.reply)
                    mongo.fail_agent_state.assert_called_once()
                    mongo.complete_agent_state.assert_not_called()
                else:
                    self.assertEqual(result.reply, text)
                    mongo.complete_agent_state.assert_called_once()
                    mongo.fail_agent_state.assert_not_called()
