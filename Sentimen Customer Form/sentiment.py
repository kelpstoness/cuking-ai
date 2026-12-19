import json
import os
import re
import unicodedata
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

LABELS = ("negative", "neutral", "positive")
MAX_FORM_CHARS = 2000
REVIEW_THRESHOLD = 0.70
REVIEW_MARGIN = 0.15


def normalize_text(text):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()


def summarize_probabilities(values, labels, truncated):
    probs = {label: float(value) for label, value in zip(labels, values, strict=True)}
    ranked = sorted(probs, key=probs.get, reverse=True)
    confidence = probs[ranked[0]]
    score = probs["positive"] - probs["negative"]
    return {
        "status": "predicted",
        "sentiment_label": ranked[0],
        "sentiment_score": score,
        "sentiment_score_0_100": 50.0 * (score + 1.0),
        "confidence": confidence,
        "needs_review": (
            truncated
            or confidence < REVIEW_THRESHOLD
            or confidence - probs[ranked[1]] < REVIEW_MARGIN
        ),
        "truncated": truncated,
        **{f"prob_{label}": prob for label, prob in probs.items()},
    }


class SentimentPredictor:
    def __init__(self, directory, model_version):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        with (directory / "metadata.json").open(encoding="utf-8") as file:
            metadata = json.load(file)
        self.max_length = metadata["max_length"]
        if type(self.max_length) is not int or self.max_length < 4:
            raise ValueError("Nilai max_length di metadata.json tidak valid.")

        torch.set_num_threads(2)
        self.torch = torch
        self.model = AutoModelForSequenceClassification.from_pretrained(
            directory, local_files_only=True, use_safetensors=True
        ).cpu().eval()
        config = self.model.config
        self.labels = tuple(config.id2label[i] for i in range(config.num_labels))
        if (
            len(self.labels) != len(LABELS)
            or set(self.labels) != set(LABELS)
            or self.labels != tuple(metadata["labels"])
        ):
            raise ValueError("Urutan label di config.json dan metadata.json harus cocok.")
        self.tokenizer = AutoTokenizer.from_pretrained(directory, local_files_only=True)
        self.model_version = model_version

    def predict(self, text):
        # Tokenizer menambahkan special tokens pada kedua pemanggilan.
        full_ids = self.tokenizer(text, truncation=False, verbose=False)["input_ids"]
        inputs = self.tokenizer(
            text, truncation=True, max_length=self.max_length, return_tensors="pt"
        )
        with self.torch.inference_mode():
            probabilities = self.model(**inputs).logits.float().softmax(dim=-1)[0].tolist()
        return {
            **summarize_probabilities(probabilities, self.labels, len(full_ids) > self.max_length),
            "model_version": self.model_version,
        }


def load_predictor():
    local_model_dir = os.getenv("MODEL_DIR")
    if local_model_dir:
        return SentimentPredictor(Path(local_model_dir), os.getenv("MODEL_VERSION", "local"))

    from huggingface_hub import hf_hub_download

    repo_id = os.environ["MODEL_REPO_ID"]
    revision = os.environ["MODEL_REVISION"]
    if not re.fullmatch(r"[0-9a-fA-F]{40}", revision):
        raise ValueError("MODEL_REVISION harus berisi SHA commit model sepanjang 40 karakter.")
    archive = hf_hub_download(
        repo_id=repo_id,
        filename="roberta_bilik_kucing_model_revisi.zip",
        revision=revision,
        token=os.getenv("HF_TOKEN") or False,
    )

    with TemporaryDirectory(prefix="bilik-kucing-model-") as temporary:
        directory = Path(temporary)

        with ZipFile(archive) as model_zip:
            for entry in model_zip.infolist():
                filename = entry.filename
                if entry.is_dir() or filename != Path(filename).name:
                    continue
                model_zip.extract(entry, directory)

        return SentimentPredictor(directory, f"{repo_id}@{revision}")
