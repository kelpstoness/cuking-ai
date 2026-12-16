import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from google.genai import errors

from rag import GEMINI_MAX_ATTEMPTS, AiUnavailable, GeminiProvider, ScopeDecision


def server_error(code):
    return errors.ServerError(code, {"error": {"code": code, "message": "uji", "status": "UNAVAILABLE"}})


class FakeModels:
    def __init__(self, outcomes):
        self.outcomes = {model: list(queue) for model, queue in outcomes.items()}
        self.calls = []

    def generate_content(self, *, model, contents, config):
        self.calls.append(model)
        queue = self.outcomes.get(model) or []
        item = queue.pop(0) if queue else server_error(503)
        if isinstance(item, Exception):
            raise item
        return SimpleNamespace(text=item)


class FakeClient:
    def __init__(self, outcomes):
        self.models = FakeModels(outcomes)

    def close(self):
        pass


class GeminiProviderTests(unittest.TestCase):
    def make_provider(self, outcomes, fallback=()):
        settings = SimpleNamespace(
            gemini_api_key="", gemini_model="primary", embedding_model="embedding",
            gemini_fallback_models=fallback, request_timeout=12.0,
        )
        client = FakeClient(outcomes)
        return GeminiProvider(settings, client=client), client

    @patch("rag.time.sleep")
    def test_retries_same_model_on_503(self, _sleep):
        provider, client = self.make_provider({
            "primary": [server_error(503), server_error(503), json.dumps({"scope": "continue"})],
        })
        result = provider.generate("system", {"message": "halo"}, ScopeDecision)
        self.assertEqual(result.scope, "continue")
        self.assertEqual(client.models.calls, ["primary"] * GEMINI_MAX_ATTEMPTS)

    @patch("rag.time.sleep")
    def test_falls_back_to_second_model(self, _sleep):
        provider, client = self.make_provider(
            {
                "primary": [server_error(503)],
                "fallback": [json.dumps({"scope": "continue"})],
            },
            fallback=("fallback",),
        )
        result = provider.generate("system", {"message": "halo"}, ScopeDecision)
        self.assertEqual(result.scope, "continue")
        self.assertEqual(client.models.calls, ["primary", "fallback"])

    @patch("rag.time.sleep")
    def test_retries_after_timeout(self, _sleep):
        provider, client = self.make_provider({
            "primary": [httpx.ReadTimeout("lambat"), json.dumps({"scope": "continue"})],
        })
        result = provider.generate("system", {"message": "halo"}, ScopeDecision)
        self.assertEqual(result.scope, "continue")
        self.assertEqual(client.models.calls, ["primary", "primary"])

    @patch("rag.time.sleep")
    def test_raises_after_all_attempts_fail(self, _sleep):
        provider, client = self.make_provider({
            "primary": [server_error(503)] * GEMINI_MAX_ATTEMPTS,
        })
        with self.assertRaises(AiUnavailable):
            provider.generate("system", {"message": "halo"}, ScopeDecision)
        self.assertEqual(len(client.models.calls), GEMINI_MAX_ATTEMPTS)


if __name__ == "__main__":
    unittest.main()
