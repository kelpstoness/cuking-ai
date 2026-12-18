import logging
import re
from datetime import datetime, timedelta, timezone
from threading import Lock
from uuid import UUID, uuid5

import httpx

from rag import KnowledgeEntry


# Logger ikut handler uvicorn supaya baris INFO sinkronisasi muncul di docker logs.
logger = logging.getLogger("uvicorn.error").getChild(__name__)

DOCUMENTS_ENDPOINT = "/api/v1/rag/documents"
KNOWLEDGE_ENDPOINT = "/api/v1/rag/knowledge"
SITE_SETTINGS_ENDPOINT = "/api/v1/site-settings"
WIB = timezone(timedelta(hours=7))
CATS_PREFIX = "cats:"
CATS_SUMMARY_PREFIX = "cats_summary:"
CATS_SUMMARY_ID = uuid5(UUID("6f1c9a52-3d1e-4f0b-9a61-2f5f0a8f3c11"), "cats-summary")
CATS_SUMMARY_INDEX_ID = f"{CATS_SUMMARY_PREFIX}{CATS_SUMMARY_ID}"
CATS_STATUS_ORDER = ("Tersedia", "Dalam proses", "Diadopsi", "Tidak Tersedia")
CAT_NAME_PATTERN = re.compile(r"^Kucing[^:]*:\s*(?P<name>.+?)\s*(?:\((?P<code>[^()]+)\))?\s*$")
CAT_STATUS_PATTERN = re.compile(r"^Status Adopsi:\s*(?P<status>[^.\n]+)", re.MULTILINE)
CATEGORY_BY_SOURCE = {
    "site_settings": "Aturan Kafe",
    "menus": "FAQ & Umum",
    "promos": "Event",
    "shelters": "FAQ & Umum",
    "articles": "FAQ & Umum",
    "faqs": "FAQ & Umum",
    "cats": "Panduan Adopsi",
}

DOCUMENT_SOURCES = set(CATEGORY_BY_SOURCE) | {"chatbot_knowledge"}
INDEX_COLUMNS = "document_id,title,category,content,revision"


def _text(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _cat_name(entry) -> str:
    matched = CAT_NAME_PATTERN.match(entry.title.strip())
    if matched and matched.group("name").strip():
        return matched.group("name").strip()
    return entry.title.strip()


def _cat_status(entry) -> str:
    matched = CAT_STATUS_PATTERN.search(entry.content or "")
    return matched.group("status").strip() if matched else ""


def cats_summary_from_feed(documents) -> tuple[str, KnowledgeEntry] | None:
    # Ringkasan dibuat dari dokumen cats di feed karena pencarian hanya mengambil lima dokumen.
    cats = [
        entry for index_id, entry in documents.items()
        if index_id.startswith(CATS_PREFIX) and entry.is_active
    ]
    if not cats:
        return None

    groups: dict[str, list[str]] = {status: [] for status in CATS_STATUS_ORDER}
    for entry in sorted(cats, key=lambda item: _cat_name(item).casefold()):
        status = _cat_status(entry) or "Tanpa status"
        matched = next((key for key in groups if key.casefold() == status.casefold()), None)
        groups.setdefault(matched or status, []).append(_cat_name(entry))

    lines = [f"Jumlah kucing: {len(cats)}."]
    for status, names in groups.items():
        lines.append(f"{status} ({len(names)}): {', '.join(names) if names else '-'}.")
    summary = KnowledgeEntry.model_validate({
        "id": str(CATS_SUMMARY_ID),
        "title": "Daftar kucing dan status adopsi",
        "category": "Panduan Adopsi",
        "content": "\n".join(lines),
        "tags": [],
        "is_active": True,
        "updated_at": max(entry.updated_at for entry in cats),
    })
    return CATS_SUMMARY_INDEX_ID, summary


class WebsiteBackend:
    def __init__(self, base_url, secret, *, client=None):
        self.client = client if client is not None else httpx.Client(
            base_url=base_url,
            headers={"x-rag-webhook-secret": secret},
            timeout=httpx.Timeout(6.0, connect=2.0),
        )

    def admin_whatsapp_number(self) -> str | None:
        try:
            response = self.client.get(SITE_SETTINGS_ENDPOINT, timeout=2.0)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError):
            return None

        if not isinstance(payload, dict) or payload.get("success") is not True:
            return None
        settings = payload.get("data")
        number = settings.get("whatsapp_number") if isinstance(settings, dict) else None
        if isinstance(number, str):
            return number.strip() or None
        return None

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

        # Sumber baru yang belum dikenal tidak boleh menggagalkan sinkronisasi.
        unknown = set(data["sources_included"]) - DOCUMENT_SOURCES
        if source is None and unknown:
            logger.warning("Sumber dokumen RAG tidak dikenal dilewati: %s.", ", ".join(sorted(unknown)))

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
            if source_name == "promos" and self._promo_expired(metadata.get("end_date")):
                continue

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

    @staticmethod
    def _promo_expired(end_date) -> bool:
        # Promo masih berlaku sampai akhir hari tanggal berakhirnya di WIB.
        if not _text(end_date):
            return False
        try:
            moment = datetime.fromisoformat(_text(end_date).replace("Z", "+00:00"))
        except ValueError:
            return False
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return moment.astimezone(WIB).date() < datetime.now(WIB).date()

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

            target_id = event_index_id or index_id
            if target_id is not None and target_id.startswith(CATS_PREFIX):
                result = self._sync_cat_event(event, target_id)
            elif event == "knowledge.deleted":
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

    def _sync_cat_event(self, event, index_id):
        # Satu feed kucing dipakai untuk profil terkait dan ringkasan seluruh kucing.
        documents = self.backend.documents("cats")
        if event == "knowledge.deleted":
            documents.pop(index_id, None)
        elif event not in ("knowledge.created", "knowledge.updated"):
            raise ValueError(f"Jenis event knowledge tidak didukung: {event}")

        result = self._sync_document(index_id, documents.get(index_id))
        self._sync_cats_summary(documents)
        return result

    def _sync_cats_summary(self, documents):
        summary = cats_summary_from_feed(documents)
        entry = summary[1] if summary is not None else None
        self._sync_document(CATS_SUMMARY_INDEX_ID, entry)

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

        documents = self.backend.documents()
        matches = [
            (doc_id, document)
            for doc_id, document in documents.items()
            if str(document.id) == knowledge_id
        ]

        if len(matches) > 1:
            raise ValueError(f"UUID dokumen muncul di beberapa sumber: {knowledge_id}")
        if not matches:
            return "unchanged"

        doc_id, entry = matches[0]
        result = self._sync_document(doc_id, entry)
        if doc_id.startswith(CATS_PREFIX):
            self._sync_cats_summary(documents)
        return result

    def reconcile(self):
        # Menyelaraskan indeks dengan seluruh dokumen dari feed Express.
        with self.sync_lock:
            documents = self.backend.documents()
            existing = {row["document_id"]: row for row in self.index.rows(INDEX_COLUMNS)}
            result = {"added": 0, "updated": 0, "deleted": 0}

            # Pengaman: feed kosong tidak boleh menghapus indeks yang masih terisi.
            if not documents and existing:
                logger.warning("Feed dokumen kosong; indeks yang ada tidak diubah.")
                return result

            summary = cats_summary_from_feed(documents)
            if summary is not None:
                documents[summary[0]] = summary[1]

            for index_id, entry in documents.items():
                previous = existing.get(index_id)
                if entry is None or not entry.is_active:
                    if previous is not None:
                        self.index.delete(index_id)
                        result["deleted"] += 1
                    continue

                revision = entry.updated_at.astimezone(timezone.utc).isoformat()
                if previous is not None and self._unchanged(
                    previous, entry, revision, summary=index_id == CATS_SUMMARY_INDEX_ID,
                ):
                    continue

                vector = self.ai_provider.embed_document(entry.title, entry.content)
                self.index.upsert(index_id, entry, vector, revision)
                result["added" if previous is None else "updated"] += 1

            for index_id in set(existing) - set(documents):
                self.index.delete(index_id)
                result["deleted"] += 1

            if any(result.values()):
                logger.info(
                    "Sinkronisasi selesai: ditambah=%d diubah=%d dihapus=%d",
                    result["added"], result["updated"], result["deleted"],
                )
                self.index.export_snapshot()
            return result

    @staticmethod
    def _unchanged(row, entry, revision, *, summary=False) -> bool:
        previous_revision = _text(row.get("revision"))
        try:
            previous_revision = datetime.fromisoformat(previous_revision).astimezone(timezone.utc).isoformat()
        except ValueError:
            pass
        return (
            row.get("title") == entry.title
            and row.get("category") == entry.category
            and row.get("content") == entry.content
            and (summary or previous_revision == revision)
        )

    def _sync_document(self, index_id, entry):
        # Mengeluarkan dokumen yang hilang atau nonaktif dari indeks.
        if entry is None or not entry.is_active:
            self.index.delete(index_id)
            return "deleted"

        # Ringkasan dibandingkan berdasarkan isi, termasuk ketika revisi maksimum tidak berubah.
        revision = entry.updated_at.astimezone(timezone.utc).isoformat()
        metadata = self.index.metadata(index_id)
        if metadata and self._unchanged(
            metadata, entry, revision, summary=index_id == CATS_SUMMARY_INDEX_ID,
        ):
            return "unchanged"

        vector = self.ai_provider.embed_document(entry.title, entry.content)
        self.index.upsert(index_id, entry, vector, revision)
        return "indexed"
