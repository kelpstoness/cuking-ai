import json
import unittest
from types import SimpleNamespace

import httpx
from openai import OpenAI

from rag import AiUnavailable, GeneratedAnswer, OpenAIProvider, ScopeDecision


class OpenAIProviderTests(unittest.TestCase):
    def provider(self, handler):
        settings = SimpleNamespace(
            openai_model="gpt-5.4-mini",
            openai_api_key="test-key",
            openai_base_url="https://api.openai.com/v1",
            request_timeout=12.0,
        )
        client = OpenAI(
            api_key="test-key",
            base_url="https://api.openai.com/v1",
            max_retries=0,
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        self.addCleanup(client.close)
        return OpenAIProvider(settings, client=client)

    def test_generation_parses_answer_schema(self):
        def handle(request):
            self.assertEqual(request.url.host, "api.openai.com")
            self.assertEqual(request.url.path, "/v1/responses")
            payload = json.loads(request.content)
            self.assertEqual(payload["model"], "gpt-5.4-mini")
            self.assertEqual(payload["reasoning"], {"effort": "none"})
            self.assertFalse(payload["store"])
            return httpx.Response(200, json={
                "status": "completed",
                "output": [{"type": "message", "role": "assistant", "content": [
                    {"type": "output_text", "text": json.dumps({
                        "status": "answered",
                        "answer": "Rp 28.000",
                        "sources": [{"id": "menus:coffee", "title": "Kopi"}],
                    }), "annotations": []}
                ]}],
            })

        result = self.provider(handle).generate("Jawab", {"message": "Harga kopi?"}, GeneratedAnswer)
        self.assertEqual(result.sources[0].id, "menus:coffee")

    def test_generation_maps_rate_limit(self):
        def handle(request):
            return httpx.Response(429, json={"error": {"message": "uji kuota"}})

        with self.assertRaises(AiUnavailable):
            self.provider(handle).generate("Cek cakupan", {}, ScopeDecision)


if __name__ == "__main__":
    unittest.main()
