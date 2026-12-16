# Import library standar.
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from secrets import compare_digest
from threading import Lock
from typing import Annotated, Literal
from uuid import UUID

# Import library API dan model.
import httpx
import joblib
import numpy as np
import pandas as pd
from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from starlette.concurrency import run_in_threadpool

# Import komponen rekomendasi.
from backend_client import BackendClient, BackendFeedError
from catalog import CatalogError, SupabaseCatalog
from preprocessor import CAT_CATEGORIES, CAT_MULTILABEL, MODEL_INPUT_COLUMNS, validate_categories, validate_multilabel
from reasoning import add_match_reasons


BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "best_model.joblib"
logger = logging.getLogger("uvicorn.error")

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
StatusAdopsi = Literal["Tersedia", "Dalam proses", "Diadopsi", "Tidak Tersedia"]


# Mendefinisikan profil adopter sesuai input model.
class AdopterProfile(BaseModel):
    adopter_id: Text
    pref_ramah: Annotated[int, Field(strict=True, ge=1, le=5)]
    pref_energi: Literal["Tenang", "Aktif"]
    jam_ditinggal: Literal["0-4", "5-8", ">8"]
    pref_gender: Literal["Jantan", "Betina", "Tidak Ada"]
    pref_umur: Literal["Kitten", "Remaja", "Dewasa", "Tidak Ada"]
    ada_anak: Literal["Ya", "Tidak"]
    jml_kucing: Literal["0", "1-2", "3-5", ">5"]
    pengalaman: Literal["Pemula", "Berpengalaman"]
    tipe_hunian: Literal["Rumah tapak", "Apartemen", "Kontrakan", "Kost"]
    lokasi_pemeliharaan: Literal["Indoor", "Semi-Outdoor", "Outdoor"]

    # Menyeragamkan kategori sumber untuk preprocessor.
    @field_validator("pref_energi", "ada_anak", "jml_kucing", "pengalaman", mode="before")
    @classmethod
    def normalize_source_values(cls, value, info):
        mappings = {
            "pref_energi": {1: "Tenang", 2: "Aktif", "Rendah": "Tenang", "Tinggi": "Aktif"},
            "ada_anak": {0: "Tidak", 1: "Ya"},
            "jml_kucing": {0: "0"},
            "pengalaman": {0: "Pemula", 1: "Berpengalaman"},
        }
        if type(value) in (int, str):
            return mappings[info.field_name].get(value, value)
        return value


# Menentukan format request rekomendasi.
class RecommendationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    adopter: AdopterProfile


# Menentukan format respons rekomendasi untuk Express.
class RecommendedCat(BaseModel):
    cat_id: UUID
    match_score: float = Field(ge=0, le=1)
    match_reasons: list[str] = Field(default_factory=list)
    rank_order: int = Field(ge=1)


class RecommendationResponse(BaseModel):
    recommendations: list[RecommendedCat]


# Menentukan format webhook dari Express.
class CatEvent(BaseModel):
    event_id: UUID
    event: Literal["cat.created", "cat.updated", "cat.status_changed", "cat.deleted"]
    cat_id: UUID
    cat_code: Text
    status: StatusAdopsi | None = None
    updated_at: datetime


# Memvalidasi kategori profil sebelum disimpan di katalog.
def validate_candidates(candidates: list[dict]):
    if not candidates:
        return

    data = pd.DataFrame(candidates)
    for field, allowed in CAT_CATEGORIES.items():
        column = "gender" if field == "jenis_kelamin" else field
        validate_categories(data[column], allowed, column)

    for column, allowed in CAT_MULTILABEL.items():
        validate_multilabel(data[column], allowed, column)


# Menyiapkan model dan koneksi saat FastAPI mulai.
@asynccontextmanager
async def lifespan(app: FastAPI):
    backend_url = os.getenv("BACKEND_BASE_URL", "").strip()
    webhook_secret = os.getenv("AI_WEBHOOK_SECRET", "").strip()
    supabase_url = os.getenv("SUPABASE_URL", "").strip()
    supabase_key = os.getenv("SUPABASE_SECRET_KEY", "").strip()

    if not backend_url or not webhook_secret:
        raise RuntimeError("BACKEND_BASE_URL dan AI_WEBHOOK_SECRET wajib diisi.")
    if not supabase_url.startswith("https://") or not supabase_key:
        raise RuntimeError("Isi SUPABASE_URL dengan Project URL HTTPS dan SUPABASE_SECRET_KEY dengan secret key.")

    app.state.webhook_secret = webhook_secret
    app.state.inbound_token = os.getenv("AI_MODEL_INBOUND_TOKEN", "").strip()
    app.state.backend = BackendClient(backend_url, webhook_secret)
    app.state.catalog = SupabaseCatalog(supabase_url, supabase_key)
    app.state.sync_lock = Lock()
    app.state.model = joblib.load(MODEL_PATH)

    # Menyegarkan katalog dari Express saat startup.
    try:
        candidates = app.state.backend.get_available_cats()
        validate_candidates(candidates)
    except (BackendFeedError, ValueError) as error:
        if not app.state.catalog.list_candidates():
            raise RuntimeError("Sinkronisasi awal gagal dan katalog Supabase masih kosong.") from error
        logger.warning("Feed Express belum bisa dibaca. Memakai katalog yang tersimpan di Supabase.")
    else:
        app.state.catalog.replace_candidates(candidates)

    # Menyiapkan koneksi Gemini selama API berjalan.
    app.state.gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip()
    app.state.gemini_model = os.getenv("GEMINI_MODEL", "").strip() or "gemini-3.5-flash-lite"

    async with httpx.AsyncClient() as client:
        app.state.gemini_client = client
        yield


app = FastAPI(title="Rekomendasi Adopsi Bilik Kucing", lifespan=lifespan)


# Membandingkan secret yang dikirim lewat header.
def match_secret(received: str | None, expected: str) -> bool:
    return compare_digest((received or "").encode("utf-8"), expected.encode("utf-8"))


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/events")
def receive_event(
    event: CatEvent,
    request: Request,
    webhook_secret: Annotated[str | None, Header(alias="x-ai-webhook-secret")] = None,
    authorization: Annotated[str | None, Header()] = None,
):
    state = request.app.state

    # Memvalidasi webhook secret dan Bearer token opsional.
    if not match_secret(webhook_secret, state.webhook_secret):
        raise HTTPException(status_code=401, detail="Webhook secret tidak valid.")
    if state.inbound_token and not match_secret(authorization, f"Bearer {state.inbound_token}"):
        raise HTTPException(status_code=401, detail="Bearer token tidak valid.")

    cat_id = str(event.cat_id)

    # Menyinkronkan satu kucing sesuai event yang diterima.
    with state.sync_lock:
        try:
            candidate = None if event.event == "cat.deleted" else state.backend.get_candidate(cat_id)

            if candidate is None:
                state.catalog.remove_cat(cat_id)
                result = "removed"
            else:
                if candidate["cat_id"] != cat_id:
                    raise BackendFeedError("UUID profil dari feed berbeda dari UUID event.")
                validate_candidates([candidate])
                state.catalog.upsert_cat(candidate)
                result = "upserted"

        except (BackendFeedError, CatalogError, ValueError) as error:
            logger.warning("Sinkronisasi event %s gagal: %s", event.event_id, error)
            raise HTTPException(status_code=503, detail="Sinkronisasi katalog gagal. Coba lagi.") from error

    return {"event_id": str(event.event_id), "status": result}


# Membaca katalog dan mengurutkan semua pasangan berdasarkan skor model.
def rank_candidates(payload: RecommendationRequest, state) -> list[dict]:
    try:
        candidates = state.catalog.list_candidates()
    except CatalogError as error:
        logger.warning("Katalog gagal dibaca: %s", error)
        raise HTTPException(status_code=503, detail="Katalog kucing sedang tidak bisa diakses.") from error

    if not candidates:
        return []

    adopter = pd.DataFrame([payload.adopter.model_dump()])
    pairs = adopter.merge(pd.DataFrame(candidates), how="cross")
    pairs["match_score"] = np.clip(state.model.predict(pairs[MODEL_INPUT_COLUMNS]), 0, 1)

    ranked = pairs.sort_values(["match_score", "cat_code"], ascending=[False, True])
    return ranked.to_dict(orient="records")


@app.post("/recommendations", response_model=RecommendationResponse)
async def recommendations(payload: RecommendationRequest, request: Request):
    state = request.app.state

    # Menjalankan pembacaan katalog dan prediksi di thread terpisah.
    ranked = await run_in_threadpool(rank_candidates, payload, state)

    # Menambahkan alasan setelah urutan kandidat tersedia.
    results = await add_match_reasons(
        ranked, state.gemini_client, state.gemini_api_key, state.gemini_model
    )
    return {"recommendations": results}