import json
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from app import create_app
from knowledge_sync import DOCUMENT_SOURCES, KnowledgeSync, WebsiteBackend
from rag import ANSWER_PROMPT, NO_CONTEXT, SCOPE_PROMPT, VECTOR_DIMENSIONS, Chatbot, VectorIndex


AUTH = {"Authorization": "Bearer token-uji"}
WIB = timezone(timedelta(hours=7))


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
        self.site_settings = httpx.Response(503)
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
        chatbot = Chatbot(
            self.ai_provider, self.index, classify_intent=lambda _: "Aturan Kafe",
            get_admin_whatsapp=backend.admin_whatsapp_number,
        )
        self.client = self.enterContext(TestClient(create_app(
            settings=settings, chatbot=chatbot, knowledge_sync=sync,
        )))

    def mock_express(self, request):
        self.assertEqual(request.headers["x-rag-webhook-secret"], "secret-uji")
        if request.url.path == "/api/v1/site-settings":
            return self.site_settings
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

    def test_no_context_reads_latest_admin_whatsapp_and_handles_missing_settings(self):
        for number in ("081200000001", "081200000002"):
            self.site_settings = httpx.Response(200, json={
                "success": True, "data": {"whatsapp_number": number},
            })
            reply = self.chat()
            self.assertEqual(reply["status"], "no_context")
            self.assertEqual(reply["sources"], [])
            self.assertIn(number, reply["answer"])

        self.site_settings = httpx.Response(503)
        self.assertEqual(self.chat()["answer"], NO_CONTEXT)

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
        self.assertEqual(self.rows[index_id]["category"], "Panduan Adopsi")
        # Respons profil kucing tetap memakai kategori bisnis yang benar selama migrasi indeks lama.
        self.rows[index_id]["category"] = "FAQ & Umum"
        answer = self.chat()
        self.assertEqual(answer["status"], "answered")
        self.assertEqual(answer["sources"][0]["id"], index_id)
        self.assertEqual(answer["category"], "Panduan Adopsi")

    def test_event_rejects_doc_id_that_does_not_match_source(self):
        payload = {
            **self.event("knowledge.updated"),
            "source": "cats",
            "doc_id": f"menus:{self.knowledge_id}",
        }
        response = self.client.post("/events", headers=AUTH, json=payload)
        self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(response.json()["error"]["code"], "VALIDATION_ERROR")

    def test_health_reports_last_sync_at_after_event(self):
        health = self.client.get("/health").json()
        self.assertEqual(health["status"], "ok")
        self.assertIsNone(health["last_sync_at"])

        self.send_event(self.event("knowledge.created"), "indexed")
        self.assertIsNotNone(self.client.get("/health").json()["last_sync_at"])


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


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.rows = {}
        self.feed = []
        self.sources = sorted(DOCUMENT_SOURCES)
        self.feed_fail = False
        settings = SimpleNamespace(
            source="backend", inbound_token="token-uji", timeout=12,
            embedding_model="text-embedding-3-small", vector_path=self.folder,
        )
        supabase_http = self.enterContext(httpx.Client(
            base_url="https://supabase.test",
            headers={"apikey": "supabase-uji"},
            transport=httpx.MockTransport(self.mock_supabase),
            trust_env=False,
        ))
        self.index = VectorIndex(settings, client=supabase_http)
        express_http = self.enterContext(httpx.Client(
            base_url="http://express.test",
            headers={"x-rag-webhook-secret": "secret-uji"},
            transport=httpx.MockTransport(self.mock_express),
            trust_env=False,
        ))
        self.backend = WebsiteBackend("http://express.test", "secret-uji", client=express_http)
        self.ai_provider = FakeAIProvider()
        self.sync = KnowledgeSync(self.backend, self.index, self.ai_provider)

    def mock_express(self, request):
        self.assertEqual(request.headers["x-rag-webhook-secret"], "secret-uji")
        path = request.url.path
        if path == "/api/v1/rag/documents":
            if self.feed_fail:
                return httpx.Response(500, json={"success": False})
            source = request.url.params.get("sources")
            documents = [row for row in self.feed if source is None or row["source"] == source]
            return httpx.Response(200, json={"success": True, "data": {
                "sources_included": [source] if source else self.sources,
                "total_documents": len(documents),
                "documents": documents,
            }})
        return httpx.Response(404, json={"success": False, "message": "Knowledge not found"})

    def mock_supabase(self, request):
        self.assertEqual(request.headers["apikey"], "supabase-uji")
        self.assertEqual(request.url.path, "/rest/v1/chatbot_documents")
        params = request.url.params
        predicate = params.get("document_id", "")

        if request.method == "POST":
            row = json.loads(request.content)
            self.assertEqual(row["knowledge_source"], "backend")
            self.assertEqual(json.loads(row["embedding"]), self.ai_provider.vector)
            self.rows[row["document_id"]] = row
            return httpx.Response(201)

        if request.method == "DELETE":
            self.assertTrue(predicate.startswith("eq."))
            self.rows.pop(predicate[3:], None)
            return httpx.Response(204)

        self.assertEqual(request.method, "GET")
        columns = params["select"].split(",")
        if predicate.startswith("eq."):
            ids = [predicate[3:]]
        elif predicate.startswith("in."):
            ids = json.loads("[" + predicate[4:-1] + "]")
        else:
            ids = sorted(self.rows)
        rows = [self.rows[key] for key in ids if key in self.rows]
        offset = int(params.get("offset", 0))
        limit = int(params.get("limit", len(rows) or 1))
        return httpx.Response(200, json=[
            {column: row[column] for column in columns} for row in rows[offset:offset + limit]
        ])

    def menu(self, menu_id, price="Rp17.000", updated_at="2026-12-13T10:00:00Z"):
        return {
            "doc_id": f"menus:{menu_id}", "source": "menus",
            "title": "Menu Kafe: Es Kopi Uji", "content": f"Harga: {price}.",
            "metadata": {"category": "Minuman", "updated_at": updated_at},
        }

    def promo(self, promo_id, title, end_date, updated_at="2026-12-13T10:00:00Z"):
        return {
            "doc_id": f"promos:{promo_id}", "source": "promos",
            "title": f"Promo Kafe: {title}", "content": f"Judul Promo: {title}.",
            "metadata": {
                "start_date": "2026-01-01T00:00:00.000Z", "end_date": end_date,
                "is_active": True, "updated_at": updated_at,
            },
        }

    def cat_doc(self, name, status, updated_at="2026-12-13T10:00:00Z"):
        cat_id = str(uuid4())
        return {
            "doc_id": f"cats:{cat_id}", "source": "cats",
            "title": f"Kucing Bilik Kucing: {name} (BK001)",
            "content": f"Nama Kucing: {name} (BK001).\nStatus Adopsi: {status}.",
            "metadata": {"status": status, "updated_at": updated_at},
        }

    def test_price_change_reindexes_and_unchanged_round_skips_embedding(self):
        menu_id = str(uuid4())
        self.feed = [self.menu(menu_id)]
        result = self.sync.reconcile()
        self.assertEqual(result, {"added": 1, "updated": 0, "deleted": 0})
        self.assertIn("Rp17.000", self.rows[f"menus:{menu_id}"]["content"])
        self.assertEqual(self.ai_provider.document_calls, 1)

        self.feed = [self.menu(menu_id, price="Rp19.000", updated_at="2026-12-13T11:00:00Z")]
        result = self.sync.reconcile()
        self.assertEqual(result, {"added": 0, "updated": 1, "deleted": 0})
        self.assertIn("Rp19.000", self.rows[f"menus:{menu_id}"]["content"])
        self.assertEqual(self.ai_provider.document_calls, 2)

        calls_before = self.ai_provider.document_calls
        result = self.sync.reconcile()
        self.assertEqual(result, {"added": 0, "updated": 0, "deleted": 0})
        self.assertEqual(self.ai_provider.document_calls, calls_before)

    def test_removed_menu_leaves_index(self):
        keep_id, drop_id = str(uuid4()), str(uuid4())
        self.feed = [self.menu(keep_id), self.menu(drop_id, price="Rp21.000")]
        self.sync.reconcile()
        self.assertIn(f"menus:{drop_id}", self.rows)

        self.feed = [self.menu(keep_id)]
        result = self.sync.reconcile()
        self.assertEqual(result["deleted"], 1)
        self.assertNotIn(f"menus:{drop_id}", self.rows)
        self.assertIn(f"menus:{keep_id}", self.rows)

    def test_content_change_with_same_updated_at_is_applied(self):
        menu_id = str(uuid4())
        self.feed = [self.menu(menu_id)]
        self.sync.reconcile()

        self.feed = [self.menu(menu_id, price="Rp25.000")]
        result = self.sync.reconcile()
        self.assertEqual(result["updated"], 1)
        self.assertIn("Rp25.000", self.rows[f"menus:{menu_id}"]["content"])

    def test_empty_feed_keeps_existing_index(self):
        menu_id = str(uuid4())
        self.feed = [self.menu(menu_id)]
        self.sync.reconcile()
        before = dict(self.rows)
        self.assertIn(f"menus:{menu_id}", before)

        self.feed = []
        result = self.sync.reconcile()
        self.assertEqual(result, {"added": 0, "updated": 0, "deleted": 0})
        self.assertEqual(set(self.rows), set(before))

    def test_expired_promo_leaves_index_and_promo_ending_today_stays(self):
        today = datetime.now(WIB).date()
        yesterday = (today - timedelta(days=1)).isoformat()
        active_id, expired_id = str(uuid4()), str(uuid4())
        menu_id = str(uuid4())
        self.feed = [
            self.menu(menu_id),
            self.promo(active_id, "Promo Hari Ini", f"{today.isoformat()}T00:00:00.000Z"),
            self.promo(expired_id, "Promo Kemarin", f"{yesterday}T00:00:00.000Z"),
        ]
        result = self.sync.reconcile()
        self.assertEqual(result["added"], 2)
        self.assertIn(f"promos:{active_id}", self.rows)
        self.assertNotIn(f"promos:{expired_id}", self.rows)

        self.feed = [
            self.menu(menu_id),
            self.promo(active_id, "Promo Hari Ini", f"{yesterday}T00:00:00.000Z",
                       updated_at="2026-12-13T12:00:00Z"),
        ]
        result = self.sync.reconcile()
        self.assertEqual(result["deleted"], 1)
        self.assertNotIn(f"promos:{active_id}", self.rows)

    def test_cat_status_change_updates_cat_and_summary(self):
        cat = self.cat_doc("Merry", "Tersedia")
        self.feed = [self.menu(str(uuid4())), cat]
        self.sync.reconcile()
        cat_key = cat["doc_id"]
        self.assertIn("Status Adopsi: Tersedia", self.rows[cat_key]["content"])
        summary_key = next(key for key in self.rows if key.startswith("cats_summary:"))
        self.assertIn("Tersedia (1): Merry", self.rows[summary_key]["content"])
        self.assertEqual(self.rows[cat_key]["category"], "Panduan Adopsi")

        cat["content"] = "Nama Kucing: Merry (BK001).\nStatus Adopsi: Dalam proses."
        cat["metadata"]["updated_at"] = "2026-12-13T13:00:00Z"
        result = self.sync.reconcile()
        self.assertGreaterEqual(result["updated"], 2)
        self.assertIn("Status Adopsi: Dalam proses", self.rows[cat_key]["content"])
        self.assertIn("Dalam proses (1): Merry", self.rows[summary_key]["content"])
        self.assertIn("Tersedia (0): -", self.rows[summary_key]["content"])

    def test_cat_removed_from_feed_leaves_index(self):
        cat = self.cat_doc("Merry", "Tersedia")
        menu_id = str(uuid4())
        self.feed = [self.menu(menu_id), cat]
        self.sync.reconcile()
        cat_keys = {key for key in self.rows if key.startswith(("cats:", "cats_summary:"))}
        self.assertEqual(len(cat_keys), 2)

        self.feed = [self.menu(menu_id)]
        result = self.sync.reconcile()
        self.assertEqual(result["deleted"], 2)
        self.assertFalse(cat_keys & set(self.rows))
        self.assertIn(f"menus:{menu_id}", self.rows)

    def test_cat_events_update_summary_without_periodic_sync(self):
        first = self.cat_doc("Merry", "Tersedia", updated_at="2026-12-13T10:00:00Z")
        second = self.cat_doc("Petsy", "Tersedia", updated_at="2026-12-13T15:00:00Z")
        menu = self.menu(str(uuid4()))
        self.feed = [menu, second, first]
        self.sync.reconcile()
        summary_key = next(key for key in self.rows if key.startswith("cats_summary:"))

        def send(event, cat):
            index_id = cat["doc_id"]
            return self.sync.apply_event(event, index_id.split(":", 1)[1], source="cats", doc_id=index_id)

        # Status berubah meski revisi maksimum ringkasan tetap milik Petsy.
        first["content"] = "Nama Kucing: Merry.\nStatus Adopsi: Dalam proses."
        first["metadata"]["updated_at"] = "2026-12-13T11:00:00Z"
        before = self.ai_provider.document_calls
        self.assertEqual(send("knowledge.updated", first), "indexed")
        self.assertEqual(self.ai_provider.document_calls, before + 2)
        self.assertIn("Dalam proses (1): Merry", self.rows[summary_key]["content"])
        self.assertIn("Tersedia (1): Petsy", self.rows[summary_key]["content"])

        # Perubahan detail profil tanpa perubahan daftar/status tidak membuat embedding ringkasan baru.
        first["content"] += "\nKarakter: Ramah."
        first["metadata"]["updated_at"] = "2026-12-13T16:00:00Z"
        before = self.ai_provider.document_calls
        self.assertEqual(send("knowledge.updated", first), "indexed")
        self.assertEqual(self.ai_provider.document_calls, before + 1)
        self.assertEqual(send("knowledge.updated", first), "unchanged")
        self.assertEqual(self.ai_provider.document_calls, before + 1)

        third = self.cat_doc("Boncil", "Tersedia")
        self.feed.append(third)
        self.assertEqual(send("knowledge.created", third), "indexed")
        self.assertIn("Tersedia (2): Boncil, Petsy", self.rows[summary_key]["content"])

        for cat in (first, second, third):
            self.feed.remove(cat)
            self.assertEqual(send("knowledge.deleted", cat), "deleted")
            self.assertNotIn(cat["doc_id"], self.rows)
        self.assertNotIn(summary_key, self.rows)
        self.assertEqual(list(self.rows), [menu["doc_id"]])
        snapshot = json.loads(self.index.snapshot_path.read_text(encoding="utf-8"))
        self.assertEqual([entry["id"] for entry in snapshot["entries"]], [menu["doc_id"]])

    def test_failed_round_keeps_existing_index(self):
        menu_id = str(uuid4())
        self.feed = [self.menu(menu_id)]
        self.sync.reconcile()
        before = dict(self.rows)

        self.feed_fail = True
        with self.assertRaises(Exception):
            self.sync.reconcile()
        self.assertEqual(set(self.rows), set(before))
        self.assertEqual(self.rows[f"menus:{menu_id}"]["content"], "Harga: Rp17.000.")

    def test_unknown_source_is_skipped_without_failing_sync(self):
        menu_id = str(uuid4())
        self.sources = sorted(DOCUMENT_SOURCES | {"panduan_baru"})
        self.feed = [
            self.menu(menu_id),
            {
                "doc_id": f"panduan_baru:{uuid4()}", "source": "panduan_baru",
                "title": "Panduan Baru", "content": "Isi panduan baru.",
                "metadata": {"updated_at": "2026-12-13T10:00:00Z"},
            },
        ]
        result = self.sync.reconcile()
        self.assertEqual(result["added"], 1)
        self.assertEqual(list(self.rows), [f"menus:{menu_id}"])


class PeriodicSyncTests(unittest.TestCase):
    def test_failed_round_is_retried_on_the_next_round(self):
        calls = {"count": 0}

        def reconcile():
            calls["count"] += 1
            if calls["count"] == 1:
                raise RuntimeError("gagal")
            return {"added": 0, "updated": 0, "deleted": 0}

        sync = Mock()
        sync.reconcile.side_effect = reconcile
        settings = SimpleNamespace(
            source="backend", inbound_token="token-uji", reconcile_on_startup=False, sync_interval=0.01,
            backend_url="http://express.test", backend_token="secret-uji",
        )
        with patch.multiple(
            "app", GeminiProvider=Mock(), OpenAIProvider=Mock(), VectorIndex=Mock(), WebsiteBackend=Mock(),
            KnowledgeSync=Mock(return_value=sync),
        ):
            with TestClient(create_app(settings=settings, classify_intent=lambda _: "FAQ & Umum")) as client:
                deadline = time.time() + 3
                while calls["count"] < 2 and time.time() < deadline:
                    time.sleep(0.01)
                self.assertGreaterEqual(calls["count"], 2)
                health = client.get("/health").json()
                self.assertEqual(health["status"], "ok")
                self.assertIsNotNone(health["last_sync_at"])

    def test_zero_interval_disables_periodic_sync(self):
        sync = Mock()
        sync.reconcile.return_value = {"added": 0, "updated": 0, "deleted": 0}
        settings = SimpleNamespace(
            source="backend", inbound_token="token-uji", reconcile_on_startup=False, sync_interval=0,
            backend_url="http://express.test", backend_token="secret-uji",
        )
        with patch.multiple(
            "app", GeminiProvider=Mock(), OpenAIProvider=Mock(), VectorIndex=Mock(), WebsiteBackend=Mock(),
            KnowledgeSync=Mock(return_value=sync),
        ):
            with TestClient(create_app(settings=settings, classify_intent=lambda _: "FAQ & Umum")):
                time.sleep(0.05)
                self.assertEqual(sync.reconcile.call_count, 0)


if __name__ == "__main__":
    unittest.main()
