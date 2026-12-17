import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parent


def _positive_seconds(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} harus berupa angka detik.") from exc
    if value <= 0:
        raise ValueError(f"{name} harus lebih dari nol.")
    return value


def _non_negative_seconds(name: str, default: float) -> float:
    # Nilai 0 berarti fitur dimatikan, jadi nol diterima di sini.
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} harus berupa angka detik.") from exc
    if value < 0:
        raise ValueError(f"{name} tidak boleh negatif.")
    return value


@dataclass(frozen=True)
class Settings:
    openai_api_key: str
    openai_model: str
    embedding_model: str
    openai_base_url: str
    gemini_api_key: str
    gemini_model: str
    gemini_fallback_models: tuple[str, ...]
    inbound_token: str
    source: str
    backend_url: str
    backend_token: str
    supabase_url: str
    supabase_secret_key: str
    vector_path: Path = ROOT / "vectordb"
    timeout: float = 30.0
    request_timeout: float = 12.0
    reconcile_on_startup: bool = True
    sync_interval: float = 60.0

    @classmethod
    def load(cls, *, source: str | None = None):
        # Membaca konfigurasi dari file .env versi Supabase.
        load_dotenv(ROOT / ".env")
        if source is None:
            source = os.getenv("CHATBOT_KNOWLEDGE_SOURCE", "backend").strip()
        if source not in {"dummy", "backend"}:
            raise ValueError("CHATBOT_KNOWLEDGE_SOURCE harus dummy atau backend.")

        # Membaca pilihan sinkronisasi penuh saat startup.
        reconcile_value = os.getenv("CHATBOT_RECONCILE_ON_STARTUP", "true").strip().lower()
        if reconcile_value not in {"true", "false"}:
            raise ValueError("CHATBOT_RECONCILE_ON_STARTUP harus true atau false.")

        timeout = _positive_seconds("CHATBOT_CHAT_TIMEOUT", 30.0)
        request_timeout = _positive_seconds("OPENAI_REQUEST_TIMEOUT", _positive_seconds("GEMINI_REQUEST_TIMEOUT", 12.0))
        sync_interval = _non_negative_seconds("CHATBOT_SYNC_INTERVAL_SECONDS", 60.0)
        fallback_raw = os.getenv("GEMINI_FALLBACK_MODELS", "")
        gemini_fallback_models = tuple(
            dict.fromkeys(model.strip() for model in fallback_raw.split(",") if model.strip())
        )
        openai_base_url = (
            os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
            or "https://api.openai.com/v1"
        )

        data_dir = Path(os.getenv("CHATBOT_DATA_DIR") or ROOT)
        settings = cls(
            openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
            openai_model=os.getenv("OPENAI_MODEL", "gpt-5.4-mini").strip(),
            embedding_model=os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small").strip(),
            openai_base_url=openai_base_url,
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
            gemini_fallback_models=gemini_fallback_models,
            inbound_token=os.getenv("CHATBOT_INBOUND_TOKEN", "").strip(),
            source=source,
            backend_url=os.getenv("CHATBOT_BACKEND_URL", "").strip().rstrip("/"),
            backend_token=os.getenv("CHATBOT_BACKEND_TOKEN", "").strip(),
            supabase_url=os.getenv("SUPABASE_URL", "").strip().rstrip("/"),
            supabase_secret_key=os.getenv("SUPABASE_SECRET_KEY", "").strip(),
            vector_path=data_dir / "vectordb",
            timeout=timeout,
            request_timeout=request_timeout,
            reconcile_on_startup=reconcile_value == "true",
            sync_interval=sync_interval,
        )

        # Memeriksa konfigurasi Supabase, OpenAI, Gemini, dan Express sebelum aplikasi dimulai.
        required = {
            "OPENAI_API_KEY": settings.openai_api_key,
            "GEMINI_API_KEY": settings.gemini_api_key,
            "SUPABASE_URL": settings.supabase_url,
            "SUPABASE_SECRET_KEY": settings.supabase_secret_key,
        }
        if source == "backend":
            required.update({
                "CHATBOT_BACKEND_URL": settings.backend_url,
                "CHATBOT_BACKEND_TOKEN": settings.backend_token,
                "CHATBOT_INBOUND_TOKEN": settings.inbound_token,
            })

        missing = [name for name, value in required.items() if not value]
        if missing:
            raise ValueError(f"Konfigurasi belum lengkap. Isi {', '.join(missing)}.")

        data_dir.mkdir(parents=True, exist_ok=True)
        return settings
