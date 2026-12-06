import unittest
from unittest.mock import AsyncMock, patch

from core.brain import ask_kiemaen
from core.providers import ProviderConfig


class BrainProviderRoutingTests(unittest.IsolatedAsyncioTestCase):
    async def test_uses_gemini_when_groq_is_not_configured(self):
        gemini = ProviderConfig(
            name="gemini",
            endpoint="https://example.invalid/chat",
            api_key="not-a-real-key",
            models=("test-model",),
        )
        with (
            patch("core.brain.get_conversation_history", new=AsyncMock(return_value=[])),
            patch("core.brain.configured_providers", return_value=[gemini]),
            patch(
                "core.brain.create_chat_completion",
                new=AsyncMock(return_value={"choices": [{"message": {"content": "Hello from Gemini"}}]}),
            ) as call,
        ):
            answer, category = await ask_kiemaen("Hello")
        self.assertEqual(answer, "Hello from Gemini")
        self.assertEqual(category, "quick")
        self.assertEqual(call.await_args.args[0].name, "gemini")

    async def test_falls_back_to_next_provider_after_retryable_error(self):
        groq = ProviderConfig("groq", "https://example.invalid/groq", "secret", ("g-model",))
        gemini = ProviderConfig("gemini", "https://example.invalid/gemini", "secret", ("m-model",))
        import httpx
        request = httpx.Request("POST", "https://example.invalid/groq")
        failure = httpx.HTTPStatusError(
            "provider unavailable",
            request=request,
            response=httpx.Response(503, request=request),
        )
        with (
            patch("core.brain.get_conversation_history", new=AsyncMock(return_value=[])),
            patch("core.brain.configured_providers", return_value=[groq, gemini]),
            patch(
                "core.brain.create_chat_completion",
                new=AsyncMock(side_effect=[failure, {"choices": [{"message": {"content": "Fallback worked"}}]}]),
            ) as call,
        ):
            answer, category = await ask_kiemaen("Hello")
        self.assertEqual(answer, "Fallback worked")
        self.assertEqual(category, "quick")
        self.assertEqual(call.await_count, 2)

    async def test_no_provider_returns_clear_configuration_message(self):
        with (
            patch("core.brain.get_conversation_history", new=AsyncMock(return_value=[])),
            patch("core.brain.configured_providers", return_value=[]),
        ):
            answer, category = await ask_kiemaen("Hello")
        self.assertEqual(category, "configuration")
        self.assertIn("no configured AI provider", answer.lower())


if __name__ == "__main__":
    unittest.main()
