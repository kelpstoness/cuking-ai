from datetime import timezone
from threading import Lock
from uuid import UUID

import httpx

from rag import KnowledgeEntry


DOCUMENTS_ENDPOINT = "/api/v1/rag/documents"
KNOWLEDGE_ENDPOINT = "/api/v1/rag/knowledge"
CATEGORY_BY_SOURCE = {
    "site_settings": "Aturan Kafe",
    "menus": "FAQ & Umum",
    "promos": "Event",
    "shelters": "FAQ & Umum",
    "articles": "FAQ & Umum",
    "faqs": "FAQ & Umum",
    "cats": "FAQ & Umum",
}

DOCUMENT_SOURCES = set(CATEGORY_BY_SOURCE) | {"chatbot_knowledge"}

class WebsiteBackend:
    def __init__(self, base_url, secret, *, client=None):
        self.client = client if client is not None else httpx.Client(
            base_url=base_url,
            headers={"x-rag-webhook-secret": secret},
            timeout=httpx.Timeout(6.0, connect=2.0),
        )

    def documents(self, source=None):
        # Mengambil feed lengkap atau feed dari satu sumber.
        if source is not None and source not in DOCUMENT_SOURCES:
            raise ValueError(f"Sumber dokumen RAG tidak didukung: {source}")

        expected_sources = {source} if source is not None else DOCUMENT_SOURCES
        params = {"sources": source} if source is not None else None
        response = self.client.get(DOCUMENTS_ENDPOINT, params=params)
        response.raise_for_status()
        payload = response.json()

        if payload["success"] is not True:
            raise ValueError("Express gagal mengembalikan daftar dokumen RAG.")

        data = payload["data"]
        documents = data["documents"]
        if not expected_sources.issubset(data["sources_included"]):
            raise ValueError("Daftar dokumen RAG tidak mencakup sumber yang diminta.")
        if not isinstance(documents, list) or len(documents) != data["total_documents"]:
            raise ValueError("Jumlah dokumen RAG tidak sesuai dengan respons Express.")

        # Menyiapkan ID, kategori, dan isi dokumen untuk indeks.
        entries = {}
        for document in documents:
            doc_id = document["doc_id"]
            source_name, separator, raw_id = doc_id.partition(":")
            if not separator or source_name != document["source"]:
                raise ValueError(f"Sumber dokumen RAG tidak valid: {doc_id}")
            if source_name not in expected_sources:
                continue

            document_id = str(UUID(raw_id))
            metadata = document["metadata"]

            if source_name == "chatbot_knowledge":
                index_id = document_id
                category = metadata["category"]
            else:
                index_id = f"{source_name}:{document_id}"
                category = CATEGORY_BY_SOURCE[source_name]
                if source_name == "menus" and str(metadata.get("category", "")).strip().casefold() == "paket catroom":
                    category = "Aturan Kafe"

            if index_id in entries:
                raise ValueError(f"ID dokumen RAG duplikat: {index_id}")

            entries[index_id] = KnowledgeEntry.model_validate({
                "id": document_id,
                "title": document["title"],
                "category": category,
                "content": document["content"],
                "tags": metadata.get("tags", []),
                "is_active": metadata.get("is_active", True),
                "updated_at": metadata["updated_at"],
            })

        return entries

    def get(self, knowledge_id):
        # Mengambil detail dokumen dari tabel chatbot_knowledge.
        response = self.client.get(f"{KNOWLEDGE_ENDPOINT}/{knowledge_id}")
        if response.status_code == 404:
            try:
                error = response.json()
            except ValueError:
                error = None
            if isinstance(error, dict) and error.get("message") == "Knowledge not found":
                return None

        response.raise_for_status()
        entry = KnowledgeEntry.model_validate(response.json()["data"])
        if entry.id != UUID(knowledge_id):
            raise ValueError("ID pada respons Express berbeda dengan ID yang diminta.")
        return entry

    def close(self):
        self.client.close()


class KnowledgeSync:
    def __init__(self, backend, index, ai_provider):
        self.backend = backend
        self.index = index
        self.ai_provider = ai_provider
        self.sync_lock = Lock()

    def apply_event(self, event, knowledge_id, *, source=None, doc_id=None):
        knowledge_id = str(UUID(str(knowledge_id)))

        # Memproses satu perubahan indeks dan memperbarui snapshot.
        with self.sync_lock:
            index_id = self._find_index_id(knowledge_id)
            event_index_id = self._event_index_id(source, doc_id, knowledge_id)
            if index_id is not None and event_index_id is not None and index_id != event_index_id:
                raise ValueError(f"Sumber event berbeda dengan dokumen yang terindeks: {knowledge_id}")

            if event == "knowledge.deleted":
                delete_id = event_index_id or index_id
                if delete_id is not None:
                    self.index.delete(delete_id)
                result = "deleted"
            elif event in ("knowledge.created", "knowledge.updated"):
                if source is not None:
                    result = self._sync_source_document(source, knowledge_id, event_index_id)
                else:
                    result = self._sync_event_document(knowledge_id, index_id)
            else:
                raise ValueError(f"Jenis event knowledge tidak didukung: {event}")

            self.index.export_snapshot()
            return result

    def _event_index_id(self, source, doc_id, knowledge_id):
        if source is None and doc_id is None:
            return None
        if source not in DOCUMENT_SOURCES or doc_id != f"{source}:{knowledge_id}":
            raise ValueError("Sumber atau ID dokumen event tidak valid.")
        return knowledge_id if source == "chatbot_knowledge" else doc_id

    def _sync_source_document(self, source, knowledge_id, index_id):
        # Payload baru menyebut sumber sehingga tidak perlu memindai seluruh feed.
        if source == "chatbot_knowledge":
            entry = self.backend.get(knowledge_id)
        else:
            entry = self.backend.documents(source).get(index_id)
        return self._sync_document(index_id, entry)

    def _find_index_id(self, knowledge_id):
        # Mencocokkan UUID dari event dengan ID yang tersimpan di indeks.
        candidates = [knowledge_id, *(f"{source}:{knowledge_id}" for source in CATEGORY_BY_SOURCE)]
        matches = self.index.matching_ids(candidates)

        if len(matches) > 1:
            raise ValueError(f"UUID dokumen muncul di beberapa sumber: {knowledge_id}")

        return matches[0] if matches else None

    def _sync_event_document(self, knowledge_id, index_id):
        # Membaca ulang sumber dokumen yang sudah terindeks.
        if index_id is not None:
            if index_id == knowledge_id:
                entry = self.backend.get(knowledge_id)
            else:
                source, _ = index_id.split(":", 1)
                entry = self.backend.documents(source).get(index_id)
            return self._sync_document(index_id, entry)

        # Mencari sumber dokumen yang belum terindeks.
        entry = self.backend.get(knowledge_id)
        if entry is not None:
            return self._sync_document(knowledge_id, entry)

        matches = [
            (doc_id, document)
            for doc_id, document in self.backend.documents().items()
            if str(document.id) == knowledge_id
        ]

        if len(matches) > 1:
            raise ValueError(f"UUID dokumen muncul di beberapa sumber: {knowledge_id}")
        if not matches:
            return "unchanged"

        doc_id, entry = matches[0]
        return self._sync_document(doc_id, entry)

    def reconcile(self):
        # Menyelaraskan indeks dengan seluruh dokumen dari feed Express.
        with self.sync_lock:
            documents = self.backend.documents()

            for index_id, entry in documents.items():
                self._sync_document(index_id, entry)

            for stale_id in set(self.index.ids()) - documents.keys():
                self.index.delete(stale_id)

            self.index.export_snapshot()

    def _sync_document(self, index_id, entry):
        # Mengeluarkan dokumen yang hilang atau nonaktif dari indeks.
        if entry is None or not entry.is_active:
            self.index.delete(index_id)
            return "deleted"

        # Melewati embedding ulang jika revisi dan kategori masih sama.
        revision = entry.updated_at.astimezone(timezone.utc).isoformat()
        metadata = self.index.metadata(index_id)
        if metadata and metadata["revision"] == revision and metadata["category"] == entry.category:
            return "unchanged"

        vector = self.ai_provider.embed_document(entry.title, entry.content)
        self.index.upsert(index_id, entry, vector, revision)
        return "indexed"
