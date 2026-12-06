import unittest
from unittest.mock import AsyncMock, patch

from core.brain import ask_kiemaen
from core.providers import ProviderConfig


class BrainProviderRoutingTests(unittest.IsolatedAsyncioTestCase):
    async def test_uses_gemini_when_groq_is_not_configured(self):
        gemini = ProviderConfig("gemini", "https://example.invalid/chat", "not-a-real-key", ("test-model",))
        with (
            patch("core.brain.get_conversation_history", new=AsyncMock(return_value=[])),
            patch("core.brain.configured_providers", return_value=[gemini]),
            patch("core.brain.create_chat_completion", new=AsyncMock(return_value={"choices": [{"message": {"content": "Hello from Gemini"}}]})) as call,
        ):
            answer, category = await ask_kiemaen("Hello")
        self.assertEqual(answer, "Hello from Gemini")
        self.assertEqual(category, "quick")
        self.assertEqual(call.await_args.args[0].name, "gemini")

    async def test_falls_back_to_next_provider_after_retryable_error(self):
        import httpx
        groq = ProviderConfig("groq", "https://example.invalid/groq", "secret", ("g-model",))
        gemini = ProviderConfig("gemini", "https://example.invalid/gemini", "secret", ("m-model",))
        request = httpx.Request("POST", "https://example.invalid/groq")
        failure = httpx.HTTPStatusError("provider unavailable", request=request, response=httpx.Response(503, request=request))
        with (
            patch("core.brain.get_conversation_history", new=AsyncMock(return_value=[])),
            patch("core.brain.configured_providers", return_value=[groq, gemini]),
            patch("core.brain.create_chat_completion", new=AsyncMock(side_effect=[failure, {"choices": [{"message": {"content": "Fallback worked"}}]}])) as call,
        ):
            answer, category = await ask_kiemaen("Hello")
        self.assertEqual(answer, "Fallback worked")
        self.assertEqual(category, "quick")
        self.assertEqual(call.await_count, 2)

    async def test_signed_in_user_can_use_task_tool_loop(self):
        provider = ProviderConfig("gemini", "https://example.invalid/chat", "secret", ("test-model",))
        tool_request = {
            "choices": [{"message": {
                "content": None,
                "tool_calls": [{
                    "id": "",
                    "type": "function",
                    "function": {"name": "create_task", "arguments": '{"title":"Pay rent"}'},
                }],
            }}]
        }
        final = {"choices": [{"message": {"content": "I've added Pay rent to your planner."}}]}
        with (
            patch("core.brain.get_conversation_history", new=AsyncMock(return_value=[])),
            patch("core.brain.save_conversation_turn", new=AsyncMock(return_value=True)),
            patch("core.brain.configured_providers", return_value=[provider]),
            patch("core.brain.execute_tool", return_value=({"ok": True, "message": "Added to your planner: Pay rent"}, True)) as execute,
            patch("core.brain.create_chat_completion", new=AsyncMock(side_effect=[tool_request, final])) as call,
        ):
            answer, category = await ask_kiemaen("Remember to pay rent", user_key="account:test", user_id=7)
        self.assertEqual(category, "quick")
        self.assertIn("added Pay rent", answer)
        self.assertEqual(execute.call_count, 1)
        self.assertEqual(call.await_count, 2)
        messages = call.await_args.args[2]
        assistant_tool_message = messages[-2]
        tool_result_message = messages[-1]
        self.assertEqual(assistant_tool_message["role"], "assistant")
        self.assertTrue(assistant_tool_message["content"])
        self.assertEqual(assistant_tool_message["tool_calls"][0]["id"], tool_result_message["tool_call_id"])
        self.assertEqual(tool_result_message["role"], "tool")
        self.assertEqual(tool_result_message["name"], "create_task")

    async def test_guest_does_not_receive_personal_tools(self):
        provider = ProviderConfig("gemini", "https://example.invalid/chat", "secret", ("test-model",))
        with (
            patch("core.brain.get_conversation_history", new=AsyncMock(return_value=[])),
            patch("core.brain.configured_providers", return_value=[provider]),
            patch("core.brain.create_chat_completion", new=AsyncMock(return_value={"choices": [{"message": {"content": "Hello"}}]})) as call,
        ):
            answer, _ = await ask_kiemaen("Hello")
        self.assertEqual(answer, "Hello")
        self.assertNotIn("tools", call.await_args.args[3])

    async def test_no_provider_returns_clear_configuration_message(self):
        with (
            patch("core.brain.get_conversation_history", new=AsyncMock(return_value=[])),
            patch("core.brain.configured_providers", return_value=[]),
        ):
            answer, category = await ask_kiemaen("Hello")
        self.assertEqual(category, "configuration")
        self.assertIn("no configured ai provider", answer.lower())


if __name__ == "__main__":
    unittest.main()
