import os
import unittest
from unittest.mock import patch

import httpx

from core.providers import (
    available_provider_names,
    configured_providers,
    should_fallback,
)


class ProviderRoutingTests(unittest.TestCase):
    def test_no_keys_means_no_providers(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(configured_providers(), [])
            self.assertEqual(available_provider_names(), [])

    def test_provider_order_uses_only_configured_keys(self):
        env = {
            "GROQ_API_KEY": "groq-secret",
            "GEMINI_API_KEY": "gemini-secret",
            "KIEMAEN_PROVIDER_ORDER": "gemini,groq,openai",
        }
        with patch.dict(os.environ, env, clear=True):
            providers = configured_providers("quick")
        self.assertEqual([item.name for item in providers], ["gemini", "groq"])
        self.assertNotIn("groq-secret", repr(providers))
        self.assertNotIn("gemini-secret", repr(providers))

    def test_groq_keeps_existing_model_fallbacks(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": "secret"}, clear=True):
            provider = configured_providers("deep")[0]
        self.assertEqual(provider.name, "groq")
        self.assertEqual(provider.models[0], "openai/gpt-oss-120b")
        self.assertIn("openai/gpt-oss-20b", provider.models)

    def test_gemini_model_can_be_configured_for_deep_mode(self):
        env = {
            "GEMINI_API_KEY": "secret",
            "KIEMAEN_GEMINI_DEEP_MODEL": "gemini-custom-deep",
            "KIEMAEN_PROVIDER_ORDER": "gemini",
        }
        with patch.dict(os.environ, env, clear=True):
            provider = configured_providers("deep")[0]
        self.assertEqual(provider.models, ("gemini-custom-deep", "gemini-3.8-flash"))
        self.assertTrue(provider.endpoint.endswith("/v1beta/openai/chat/completions"))

    def test_fallback_is_limited_to_retryable_provider_errors(self):
        request = httpx.Request("POST", "https://provider.example/chat")
        for status in (401, 403, 404, 408, 409, 429, 500, 503):
            response = httpx.Response(status, request=request)
            error = httpx.HTTPStatusError("failed", request=request, response=response)
            self.assertTrue(should_fallback(error))
        response = httpx.Response(400, request=request)
        error = httpx.HTTPStatusError("bad request", request=request, response=response)
        self.assertFalse(should_fallback(error))

    def test_transport_errors_trigger_fallback(self):
        self.assertTrue(should_fallback(httpx.ConnectError("offline")))
        self.assertTrue(should_fallback(TimeoutError("timed out")))
        self.assertFalse(should_fallback(ValueError("bad payload")))


if __name__ == "__main__":
    unittest.main()
