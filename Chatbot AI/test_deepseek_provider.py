import json
import unittest
from types import SimpleNamespace

import httpx
from openai import OpenAI

from rag import AiTimeout, AiUnavailable, DeepSeekProvider, GeneratedAnswer, ScopeDecision


class DeepSeekProviderTests(unittest.TestCase):
    def provider(self, handler):
        settings = SimpleNamespace(
            model="deepseek-flash",
            api_key="test-key",
            deepseek_base_url="https://api.deepseek.com",
            request_timeout=12.0,
        )
        client = OpenAI(
            api_key="test-key",
            base_url="https://api.deepseek.com",
            max_retries=0,
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        self.addCleanup(client.close)
        return DeepSeekProvider(settings, client=client)

    def test_generation_parses_scope_and_answer_schemas(self):
        def handle(request):
            self.assertEqual(request.url.host, "api.deepseek.com")
            self.assertTrue(request.url.path.endswith("/responses"))
            payload = json.loads(request.content)
            self.assertEqual(payload["model"], "deepseek-flash")
            self.assertEqual(payload["reasoning"], {"effort": "none"})
            self.assertFalse(payload["store"])
            output_format = payload["text"]["format"]
            self.assertTrue(output_format["strict"])
            if output_format["name"] == "ScopeDecision":
                answer = {"scope": "continue"}
            else:
                self.assertIn("sources", output_format["schema"]["required"])
                answer = {
                    "status": "answered",
                    "answer": "Rp 28.000",
                    "sources": [{"id": "menus:coffee", "title": "Kopi"}],
                }
            return httpx.Response(200, json={
                "status": "completed",
                "output": [{"type": "message", "role": "assistant", "content": [
                    {"type": "output_text", "text": json.dumps(answer), "annotations": []}
                ]}],
            })

        provider = self.provider(handle)
        self.assertEqual(provider.generate("Cek cakupan", {"message": "Kopi?"}, ScopeDecision).scope, "continue")
        result = provider.generate("Jawab", {"message": "Harga kopi?"}, GeneratedAnswer)
        self.assertEqual(result.sources[0].id, "menus:coffee")

    def test_generation_maps_timeout(self):
        def handle(request):
            raise httpx.ReadTimeout("uji timeout", request=request)

        with self.assertRaises(AiTimeout):
            self.provider(handle).generate("Cek cakupan", {}, ScopeDecision)

    def test_generation_maps_rate_limit(self):
        def handle(request):
            return httpx.Response(429, json={"error": {"message": "uji kuota"}})

        with self.assertRaises(AiUnavailable):
            self.provider(handle).generate("Cek cakupan", {}, ScopeDecision)


if __name__ == "__main__":
    unittest.main()
