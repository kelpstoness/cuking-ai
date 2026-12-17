import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from app import create_app
from knowledge_sync import DOCUMENT_SOURCES, KnowledgeSync, WebsiteBackend
from rag import ANSWER_PROMPT, SCOPE_PROMPT, VECTOR_DIMENSIONS, Chatbot, VectorIndex


AUTH = {"Authorization": "Bearer token-uji"}


class FakeAIProvider:
    def __init__(self):
        self.document_calls = 0
        self.vector = [1.0] + [0.0] * (VECTOR_DIMENSIONS - 1)

    def embed_document(self, title, content):
        self.document_calls += 1
        return self.vector

    def embed_query(self, message):
        return self.vector

    def generate(self, instructions, data, schema):
        if instructions == SCOPE_PROMPT:
            return schema(scope="continue")

        assert instructions == ANSWER_PROMPT
        entry = data["context"][0]
        return schema(
            status="answered",
            answer=entry["content"],
            sources=[{"id": entry["id"], "title": entry["title"]}],
        )


class KnowledgeSyncTests(unittest.TestCase):
    def setUp(self):
        self.knowledge_id = str(uuid4())
        self.detail_requests = 0
        self.feed_requests = []
        self.menu = None
        self.rows = {}
        self.search_filters = []
        self.entry = {
            "id": self.knowledge_id,
            "title": "Aturan Catroom",
            "category": "Aturan Kafe",
            "content": "Pengunjung wajib mencuci tangan.",
            "tags": [],
            "is_active": True,
            "updated_at": "2026-12-13T10:00:00Z",
        }

        # Menjalankan adapter Supabase dengan respons HTTP tiruan.
        folder = Path(self.enterContext(TemporaryDirectory()))
        settings = SimpleNamespace(
            source="backend", inbound_token="token-uji", timeout=12,
            embedding_model="text-embedding-3-small", vector_path=folder,
        )
        supabase_http = self.enterContext(httpx.Client(
            base_url="https://supabase.test",
            headers={"apikey": "supabase-uji"},
            transport=httpx.MockTransport(self.mock_supabase),
            trust_env=False,
        ))
        self.index = VectorIndex(settings, client=supabase_http)

        # Menyambungkan API asli ke Express dan model AI tiruan.
        backend_http = self.enterContext(httpx.Client(
            base_url="http://express.test",
            headers={"x-rag-webhook-secret": "secret-uji"},
            transport=httpx.MockTransport(self.mock_express),
        ))
        backend = WebsiteBackend("http://express.test", "secret-uji", client=backend_http)
        self.ai_provider = FakeAIProvider()
        sync = KnowledgeSync(backend, self.index, self.ai_provider)
        chatbot = Chatbot(self.ai_provider, self.index, classify_intent=lambda _: "Aturan Kafe")
        self.client = self.enterContext(TestClient(create_app(
            settings=settings, chatbot=chatbot, knowledge_sync=sync,
        )))

    def mock_express(self, request):
        self.assertEqual(request.headers["x-rag-webhook-secret"], "secret-uji")
        if request.url.path == "/api/v1/rag/documents":
            source = request.url.params.get("sources")
            self.feed_requests.append(source)
            documents = [self.menu] if self.menu and source in (None, self.menu["source"]) else []
            return httpx.Response(200, json={"success": True, "data": {
                "sources_included": [source] if source else sorted(DOCUMENT_SOURCES),
                "total_documents": len(documents),
                "documents": documents,
            }})

        self.assertEqual(request.url.path, f"/api/v1/rag/knowledge/{self.knowledge_id}")
        self.detail_requests += 1
        if self.entry is None:
            return httpx.Response(404, json={"success": False, "message": "Knowledge not found"})
        return httpx.Response(200, json={"success": True, "data": self.entry})

    def mock_supabase(self, request):
        self.assertEqual(request.headers["apikey"], "supabase-uji")
        params = request.url.params

        if request.url.path == "/rest/v1/rpc/match_chatbot_documents":
            self.assertEqual(request.method, "POST")
            body = json.loads(request.content)
            self.assertEqual(body["p_knowledge_source"], "backend")
            self.assertEqual(body["p_embedding_profile"], self.index.profile)
            self.assertEqual(json.loads(body["p_query_embedding"]), self.ai_provider.vector)
            self.assertEqual(body["p_match_count"], 5)
            categories = body["p_categories"]
            self.search_filters.append(categories)
            return httpx.Response(200, json=[
                {"id": row["document_id"], "title": row["title"], "category": row["category"], "content": row["content"]}
                for row in self.rows.values() if not categories or row["category"] in categories
            ])

        self.assertEqual(request.url.path, "/rest/v1/chatbot_documents")
        if request.method == "POST":
            self.assertEqual(params["on_conflict"], "knowledge_source,embedding_profile,document_id")
            self.assertEqual(request.headers["prefer"], "resolution=merge-duplicates,return=minimal")
            row = json.loads(request.content)
            self.assertEqual(row["knowledge_source"], "backend")
            self.assertEqual(row["embedding_profile"], self.index.profile)
            self.assertEqual(json.loads(row["embedding"]), self.ai_provider.vector)
            self.rows[row["document_id"]] = row
            return httpx.Response(201)

        self.assertEqual(params["knowledge_source"], "eq.backend")
        self.assertEqual(params["embedding_profile"], f"eq.{self.index.profile}")
        predicate = params.get("document_id", "")
        if predicate.startswith("eq."):
            ids = [predicate[3:]]
        elif predicate.startswith("in."):
            ids = json.loads("[" + predicate[4:-1] + "]")
        else:
            ids = sorted(self.rows)
        rows = [self.rows[key] for key in ids if key in self.rows]

        if request.method == "DELETE":
            self.assertTrue(predicate.startswith("eq."))
            for row in rows:
                del self.rows[row["document_id"]]
            return httpx.Response(204)

        self.assertEqual(request.method, "GET")
        columns = params["select"].split(",")
        offset, limit = int(params.get("offset", 0)), int(params.get("limit", len(rows)))
        return httpx.Response(200, json=[
            {column: row[column] for column in columns} for row in rows[offset:offset + limit]
        ])

    def event(self, name):
        return {
            "event_id": str(uuid4()),
            "event": name,
            "knowledge_id": self.knowledge_id,
            "updated_at": "2026-12-13T10:05:00Z",
        }

    def send_event(self, payload, expected_status):
        response = self.client.post("/events", headers=AUTH, json=payload)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {"event_id": payload["event_id"], "status": expected_status})

    def chat(self):
        response = self.client.post("/chat", headers=AUTH, json={"message": "Apa aturan catroom?"})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_changes_are_visible_in_chat_after_webhook_returns(self):
        self.send_event(self.event("knowledge.created"), "indexed")
        self.assertEqual(self.chat()["sources"][0]["id"], self.knowledge_id)

        self.entry.update(content="Pengunjung wajib memakai sandal khusus.", updated_at="2026-12-13T10:01:00Z")
        update = self.event("knowledge.updated")
        self.send_event(update, "indexed")
        answer = self.chat()
        self.assertEqual(answer["answer"], self.entry["content"])
        self.assertEqual(answer["category"], "Aturan Kafe")

        # Memastikan revisi yang sama tidak membuat embedding ulang.
        calls_before_retry = self.ai_provider.document_calls
        self.send_event(update, "unchanged")
        self.assertEqual(self.ai_provider.document_calls, calls_before_retry)

        self.entry.update(is_active=False, updated_at="2026-12-13T10:02:00Z")
        self.send_event(self.event("knowledge.updated"), "deleted")
        self.assertEqual(self.chat()["status"], "no_context")

        self.entry.update(is_active=True, updated_at="2026-12-13T10:03:00Z")
        self.send_event(self.event("knowledge.updated"), "indexed")
        self.assertEqual(self.chat()["status"], "answered")

        requests_before_delete = self.detail_requests
        self.send_event(self.event("knowledge.deleted"), "deleted")
        self.assertEqual(self.detail_requests, requests_before_delete)
        self.assertEqual(self.chat()["status"], "no_context")

        snapshot = json.loads(self.index.snapshot_path.read_text(encoding="utf-8"))
        self.assertEqual(snapshot["entries"], [])

    def test_update_cleans_index_when_express_confirms_document_is_missing(self):
        self.send_event(self.event("knowledge.created"), "indexed")
        self.entry = None

        self.send_event(self.event("knowledge.updated"), "deleted")
        self.assertEqual(self.index.ids(), [])
        self.assertEqual(self.chat()["status"], "no_context")

    def test_snapshot_failure_can_be_retried_without_reembedding(self):
        payload = self.event("knowledge.created")

        with patch.object(self.index, "export_snapshot", side_effect=OSError("Snapshot gagal ditulis")):
            response = self.client.post("/events", headers=AUTH, json=payload)

        self.assertEqual(response.status_code, 503, response.text)
        self.assertEqual(response.json()["error"]["code"], "KNOWLEDGE_SYNC_FAILED")
        self.assertEqual(self.ai_provider.document_calls, 1)

        self.send_event(payload, "unchanged")
        self.assertEqual(self.ai_provider.document_calls, 1)
        self.assertTrue(self.index.snapshot_path.is_file())

    def test_menu_event_routes_to_its_source_and_chat_uses_fallback(self):
        self.entry = None
        index_id = f"menus:{self.knowledge_id}"
        self.menu = {
            "doc_id": index_id,
            "source": "menus",
            "title": "Es Kopi Uji",
            "content": "Harga: Rp17.000.",
            "metadata": {"category": "Minuman", "updated_at": "2026-12-13T10:00:00Z"},
        }
        self.send_event(self.event("knowledge.created"), "indexed")
        self.assertEqual(self.feed_requests, [None])

        self.menu["content"] = "Harga: Rp19.000."
        self.menu["metadata"]["updated_at"] = "2026-12-13T10:01:00Z"
        self.send_event(self.event("knowledge.updated"), "indexed")
        self.assertEqual(self.feed_requests, [None, "menus"])
        self.assertEqual(self.index.ids(), [index_id])

        answer = self.chat()
        self.assertEqual(answer["predicted_intent"], "Aturan Kafe")
        self.assertEqual(answer["category"], "FAQ & Umum")
        self.assertEqual(answer["sources"][0]["id"], index_id)
        self.assertEqual(answer["answer"], "Harga: Rp19.000.")
        self.assertIsNone(self.search_filters[-1])
        self.assertIn("Aturan Kafe", self.search_filters[-2])

        self.send_event(self.event("knowledge.deleted"), "deleted")
        self.assertEqual(self.feed_requests, [None, "menus"])
        self.assertEqual(self.index.ids(), [])

    def test_cat_event_uses_declared_source_and_is_available_to_chat(self):
        self.entry = None
        index_id = f"cats:{self.knowledge_id}"
        self.menu = {
            "doc_id": index_id,
            "source": "cats",
            "title": "Kucing Bilik Kucing: Petsy (BK001)",
            "content": "Nama Kucing: Petsy. Status Adopsi: Tersedia.",
            "metadata": {"updated_at": "2026-12-13T10:00:00Z"},
        }
        payload = {
            **self.event("knowledge.created"),
            "source": "cats",
            "doc_id": index_id,
        }

        self.send_event(payload, "indexed")
        self.assertEqual(self.feed_requests, ["cats"])
        answer = self.chat()
        self.assertEqual(answer["status"], "answered")
        self.assertEqual(answer["sources"][0]["id"], index_id)

    def test_event_rejects_doc_id_that_does_not_match_source(self):
        payload = {
            **self.event("knowledge.updated"),
            "source": "cats",
            "doc_id": f"menus:{self.knowledge_id}",
        }
        response = self.client.post("/events", headers=AUTH, json=payload)
        self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(response.json()["error"]["code"], "VALIDATION_ERROR")


class StartupSyncTests(unittest.TestCase):
    def test_toggle_only_controls_startup_reconciliation(self):
        for enabled in (True, False):
            with self.subTest(reconcile_on_startup=enabled):
                settings = SimpleNamespace(
                    source="backend", inbound_token="token-uji", reconcile_on_startup=enabled,
                    backend_url="http://express.test", backend_token="secret-uji",
                )
                sync = Mock()
                sync.apply_event.return_value = "unchanged"
                with patch.multiple(
                    "app", GeminiProvider=Mock(), OpenAIProvider=Mock(), VectorIndex=Mock(), WebsiteBackend=Mock(),
                    KnowledgeSync=Mock(return_value=sync),
                ):
                    with TestClient(create_app(settings=settings, classify_intent=lambda _: "FAQ & Umum")) as client:
                        self.assertEqual(sync.reconcile.call_count, int(enabled))
                        response = client.post("/events", headers=AUTH, json={
                            "event_id": str(uuid4()), "event": "knowledge.updated",
                            "knowledge_id": str(uuid4()), "updated_at": "2026-12-13T10:00:00Z",
                        })
                        self.assertEqual(response.status_code, 200, response.text)
                        sync.apply_event.assert_called_once()


if __name__ == "__main__":
    unittest.main()
