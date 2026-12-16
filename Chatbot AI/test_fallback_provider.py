import unittest

from rag import AiUnavailable, FallbackProvider, ScopeDecision


class StubProvider:
    def __init__(self, fail=False):
        self.fail = fail
        self.generate_calls = 0
        self.embed_calls = 0
        self.closed = False

    def generate(self, instructions, data, schema):
        self.generate_calls += 1
        if self.fail:
            raise AiUnavailable("uji")
        return schema(scope="continue")

    def embed_document(self, title, content):
        self.embed_calls += 1
        return [1.0, 0.0]

    def embed_query(self, message):
        self.embed_calls += 1
        return [1.0, 0.0]

    def close(self):
        self.closed = True


class FallbackProviderTests(unittest.TestCase):
    def test_primary_success_skips_fallback(self):
        primary, fallback = StubProvider(), StubProvider()
        provider = FallbackProvider(primary, fallback)
        self.assertEqual(provider.generate("system", {"message": "halo"}, ScopeDecision).scope, "continue")
        self.assertEqual(primary.generate_calls, 1)
        self.assertEqual(fallback.generate_calls, 0)

    def test_primary_failure_uses_fallback(self):
        primary, fallback = StubProvider(fail=True), StubProvider()
        provider = FallbackProvider(primary, fallback)
        self.assertEqual(provider.generate("system", {"message": "halo"}, ScopeDecision).scope, "continue")
        self.assertEqual(primary.generate_calls, 1)
        self.assertEqual(fallback.generate_calls, 1)

    def test_embeddings_use_fallback_provider(self):
        primary, fallback = StubProvider(), StubProvider()
        provider = FallbackProvider(primary, fallback)
        provider.embed_query("halo")
        provider.embed_document("Judul", "Isi")
        self.assertEqual(primary.embed_calls, 0)
        self.assertEqual(fallback.embed_calls, 2)

    def test_close_closes_both_providers(self):
        primary, fallback = StubProvider(), StubProvider()
        FallbackProvider(primary, fallback).close()
        self.assertTrue(primary.closed)
        self.assertTrue(fallback.closed)


if __name__ == "__main__":
    unittest.main()
