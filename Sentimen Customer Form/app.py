import os
import secrets
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field, field_validator

from sentiment import MAX_FORM_CHARS, load_predictor, normalize_text


class FeedbackInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(min_length=1, max_length=MAX_FORM_CHARS)

    @field_validator("text")
    @classmethod
    def clean_text(cls, text):
        normalized = normalize_text(text)
        if not normalized:
            raise ValueError("Komentar wajib diisi.")
        return normalized


class PredictionOutput(BaseModel):
    status: Literal["predicted"]
    sentiment_label: Literal["negative", "neutral", "positive"]
    sentiment_score: float = Field(ge=-1, le=1)
    sentiment_score_0_100: float = Field(ge=0, le=100)
    confidence: float = Field(ge=0, le=1)
    needs_review: bool
    truncated: bool
    prob_negative: float = Field(ge=0, le=1)
    prob_neutral: float = Field(ge=0, le=1)
    prob_positive: float = Field(ge=0, le=1)
    model_version: str


@asynccontextmanager
async def lifespan(app):
    key = os.environ.get("SENTIMENT_API_KEY", "")
    if len(key) < 32:
        raise RuntimeError("SENTIMENT_API_KEY wajib diatur dan minimal 32 karakter.")
    app.state.api_key = key.encode("utf-8")
    app.state.predictor = load_predictor()
    yield


app = FastAPI(title="Bilik Kucing Sentiment Model Review API", version="1.0.0", lifespan=lifespan)
sentiment_key_header = APIKeyHeader(name="X-Sentiment-Key", auto_error=False)


def require_key(request: Request, key: str | None = Depends(sentiment_key_header)):
    if key is None or not secrets.compare_digest(key.encode("utf-8"), request.app.state.api_key):
        raise HTTPException(status_code=401, detail="Kunci layanan sentimen tidak valid.")


@app.exception_handler(RequestValidationError)
async def invalid_feedback(request: Request, error: RequestValidationError):
    # Jangan menyertakan komentar asli pada respons validasi.
    return JSONResponse(status_code=422, content={
        "detail": f"Kirim JSON dengan kolom text berupa komentar 1 sampai {MAX_FORM_CHARS} karakter."
    })


@app.get("/")
def index():
    return {"service": "bilik-kucing-sentiment", "health": "/healthz", "docs": "/docs"}


@app.get("/healthz")
def health(request: Request):
    return {"status": "ready", "model_version": request.app.state.predictor.model_version}


@app.post("/predict", response_model=PredictionOutput, dependencies=[Depends(require_key)])
def predict(payload: FeedbackInput, request: Request):
    return request.app.state.predictor.predict(payload.text)
