import logging
from collections.abc import Callable
from pathlib import Path

import joblib


logger = logging.getLogger(__name__)
IntentClassifier = Callable[[str], str | None]
MODEL_PATH = Path(__file__).resolve().parent / "intent_model" / "bilik_intent_pipeline.joblib"

INTENT_CATEGORIES = {
    "faq & umum": ("FAQ & Umum", "FAQ", "Umum", "informasi_umum"),
    "event": ("Event", "event"),
    "aturan kafe": ("Aturan Kafe", "aturan_kafe"),
    "panduan adopsi": ("Panduan Adopsi", "panduan_adopsi", "adopsi"),
}


def load_intent_classifier() -> IntentClassifier | None:
    # Memuat pipeline intent sekali saat API dimulai.
    if not MODEL_PATH.is_file():
        logger.warning("Model intent belum ditemukan. Pencarian memakai semua kategori.")
        return None

    model = joblib.load(MODEL_PATH)

    # Memastikan label model sesuai dengan kategori yang didukung chatbot.
    model_labels = {str(label).strip().casefold() for label in model.classes_}
    if model_labels != set(INTENT_CATEGORIES):
        raise ValueError(f"Label model intent tidak sesuai: {sorted(model_labels)}")

    def classify_intent(message: str) -> str | None:
        # Memprediksi intent dari pertanyaan yang berisi huruf atau angka.
        if not any(character.isalnum() for character in message):
            return None
        return str(model.predict([message])[0])

    return classify_intent


def predict_intent(message: str, classify_intent: IntentClassifier | None) -> str | None:
    # Mengambil label awal yang diprediksi model intent.
    if classify_intent is None:
        return None

    try:
        label = classify_intent(message)
    except Exception as exc:
        logger.warning("Klasifikasi intent gagal (%s). Pencarian dilanjutkan ke semua kategori.", type(exc).__name__)
        return None

    return (label.strip() or None) if isinstance(label, str) else None