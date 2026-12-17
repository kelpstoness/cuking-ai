import asyncio
import logging
import secrets
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime, BaseModel, ConfigDict, StringConstraints, model_validator

from config import Settings
from intent import IntentClassifier, load_intent_classifier
from knowledge_sync import KnowledgeSync, WebsiteBackend
from rag import (
    AiTimeout,
    AiUnavailable,
    Chatbot,
    ChatResult,
    FallbackProvider,
    GeminiProvider,
    OpenAIProvider,
    VectorIndex,
)


logger = logging.getLogger("uvicorn.error").getChild(__name__)
inbound_auth = HTTPBearer(auto_error=False, scheme_name="ChatbotInboundToken")


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class KnowledgeEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: UUID
    event: Literal["knowledge.created", "knowledge.updated", "knowledge.deleted"]
    source: Literal[
        "site_settings", "chatbot_knowledge", "menus", "promos", "shelters", "articles", "faqs", "cats"
    ] | None = None
    doc_id: str | None = None
    knowledge_id: UUID
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def validate_document_source(self):
        # Payload lama tanpa source tetap diterima, sedangkan payload baru harus konsisten.
        if (self.source is None) != (self.doc_id is None):
            raise ValueError("source dan doc_id harus dikirim bersama.")
        if self.source is not None and self.doc_id != f"{self.source}:{self.knowledge_id}":
            raise ValueError("doc_id tidak sesuai dengan source dan knowledge_id.")
        return self


class KnowledgeEventResult(BaseModel):
    event_id: UUID
    status: Literal["indexed", "deleted", "unchanged"]


class ServiceError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _sync_loop(state, interval: float):
    # Putaran berikutnya dimulai setelah putaran sebelumnya selesai.
    while True:
        await asyncio.sleep(interval)
        try:
            await asyncio.to_thread(state.knowledge_sync.reconcile)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Sinkronisasi berkala gagal (%s).", type(exc).__name__)
            continue
        state.last_sync_at = _utc_now()


def create_app(settings=None, *, chatbot=None, knowledge_sync=None, classify_intent: IntentClassifier | None = None):
    @asynccontextmanager
    async def lifespan(service):
        # Menyiapkan komponen yang dipakai bersama oleh chat dan sinkronisasi.
        config = settings if settings is not None else Settings.load()
        service.state.settings = config
        service.state.chatbot = chatbot
        service.state.knowledge_sync = knowledge_sync
        service.state.last_sync_at = None
        ai_provider = gemini = openai_provider = backend = index = None
        sync_task = None

        try:
            needs_sync = knowledge_sync is None and config.source == "backend"
            if chatbot is None or needs_sync:
                openai_provider = OpenAIProvider(config)
                gemini = GeminiProvider(config)
                ai_provider = FallbackProvider(openai_provider, gemini)
                index = VectorIndex(config)

            if config.source == "backend" and (chatbot is None or needs_sync):
                backend = WebsiteBackend(config.backend_url, config.backend_token)

            if chatbot is None:
                classifier = classify_intent if classify_intent is not None else load_intent_classifier()
                service.state.chatbot = Chatbot(
                    ai_provider,
                    index,
                    classify_intent=classifier,
                    get_admin_whatsapp=backend.admin_whatsapp_number if backend is not None else None,
                )

            if needs_sync:
                service.state.knowledge_sync = KnowledgeSync(backend, index, ai_provider)

                # Menjalankan sinkronisasi penuh jika diaktifkan.
                if config.reconcile_on_startup:
                    logger.info("Sinkronisasi penuh saat startup dimulai.")
                    try:
                        await asyncio.to_thread(service.state.knowledge_sync.reconcile)
                        service.state.last_sync_at = _utc_now()
                    except Exception as exc:
                        if not index.ids():
                            raise RuntimeError("Sinkronisasi awal gagal dan indeks Supabase masih kosong.") from exc
                        logger.warning("Sinkronisasi awal gagal (%s). Memakai indeks yang tersedia.", type(exc).__name__)
                else:
                    logger.info("Sinkronisasi penuh saat startup dinonaktifkan.")

                # Sinkronisasi berkala; nilai 0 mematikan fitur ini.
                interval = getattr(config, "sync_interval", 0) or 0
                if interval > 0:
                    sync_task = asyncio.create_task(_sync_loop(service.state, interval))

            yield
        finally:
            if sync_task is not None:
                sync_task.cancel()
                with suppress(asyncio.CancelledError):
                    await sync_task
            if index is not None:
                index.close()
            if backend is not None:
                backend.close()
            if ai_provider is not None:
                ai_provider.close()
            else:
                if gemini is not None:
                    gemini.close()
                if openai_provider is not None:
                    openai_provider.close()

    service = FastAPI(title="Chatbot Rekom Bilik Kucing", lifespan=lifespan)

    def require_token(request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(inbound_auth)]):
        # Memeriksa token inbound untuk endpoint chat dan webhook.
        expected = request.app.state.settings.inbound_token
        if not expected or credentials is None or not secrets.compare_digest(credentials.credentials.encode(), expected.encode()):
            raise ServiceError(401, "UNAUTHORIZED", "Token layanan hilang atau tidak valid.")

    @service.exception_handler(ServiceError)
    async def service_error(request, exc):
        headers = {"WWW-Authenticate": "Bearer"} if exc.status == 401 else None
        return JSONResponse(
            status_code=exc.status,
            content={"error": {"code": exc.code, "message": exc.message}},
            headers=headers,
        )

    @service.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        message = "Pesan harus berisi 1 sampai 2000 karakter." if request.url.path.endswith("/chat") else "Data event knowledge tidak valid."
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "VALIDATION_ERROR", "message": message}},
        )

    @service.exception_handler(Exception)
    async def unexpected_error(request, exc):
        logger.error("Kesalahan internal chatbot (%s).", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "INTERNAL_ERROR", "message": "Terjadi kendala pada layanan chatbot."}},
        )

    @service.get("/health")
    def health(request: Request) -> dict[str, str | None]:
        return {"status": "ok", "last_sync_at": getattr(request.app.state, "last_sync_at", None)}

    @service.post("/chat", response_model=ChatResult, dependencies=[Depends(require_token)])
    async def chat(body: ChatRequest, request: Request):
        # Membatasi waktu alur jawaban agar backend menerima pesan error yang jelas.
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(request.app.state.chatbot.answer, body.message),
                timeout=request.app.state.settings.timeout,
            )
        except (AiTimeout, TimeoutError) as exc:
            raise ServiceError(504, "AI_TIMEOUT", "Jawaban terlalu lama. Silakan coba lagi.") from exc
        except AiUnavailable as exc:
            raise ServiceError(503, "AI_UNAVAILABLE", "Chatbot sedang tidak tersedia. Silakan coba lagi.") from exc

    @service.post("/events", response_model=KnowledgeEventResult, dependencies=[Depends(require_token)])
    def knowledge_event(body: KnowledgeEvent, request: Request):
        sync = request.app.state.knowledge_sync
        if sync is None:
            raise ServiceError(503, "KNOWLEDGE_SYNC_UNAVAILABLE", "Sinkronisasi knowledge belum tersedia.")

        # Memproses event dan mencatat hasil setelah indeks serta snapshot siap.
        try:
            result = sync.apply_event(
                body.event,
                str(body.knowledge_id),
                source=body.source,
                doc_id=body.doc_id,
            )
        except Exception as exc:
            logger.warning(
                "Sinkronisasi gagal: event_id=%s knowledge_id=%s error=%s",
                body.event_id, body.knowledge_id, type(exc).__name__,
            )
            raise ServiceError(503, "KNOWLEDGE_SYNC_FAILED", "Sinkronisasi knowledge gagal. Silakan coba lagi.") from exc

        logger.info(
            "Sinkronisasi selesai: event_id=%s knowledge_id=%s hasil=%s",
            body.event_id, body.knowledge_id, result,
        )
        request.app.state.last_sync_at = _utc_now()
        return KnowledgeEventResult(event_id=body.event_id, status=result)

    return service


app = create_app()
