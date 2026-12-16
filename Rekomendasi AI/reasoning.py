# Import pengolahan respons dan batas waktu.
import asyncio
import json
import logging
from urllib.parse import quote

# Import koneksi Gemini dan daftar fitur model.
import httpx
from preprocessor import ADOPTER_FEATURES, CAT_FEATURES, parse_multilabel


logger = logging.getLogger("uvicorn.error")
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models"
GEMINI_TIMEOUT = 5.0
GEMINI_TOP_COUNT = 3

REASON_SCHEMA = {
    "type": "object",
    "properties": {
        "reasons": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"rank": {"type": "integer"}, "reason": {"type": "string"}},
                "required": ["rank", "reason"],
            },
        },
    },
    "required": ["reasons"],
}


# Memilih maksimal tiga kecocokan untuk template.
def collect_matches(pair: dict) -> list[tuple[str, str]]:
    expected_energy = {"Tenang": "Rendah", "Aktif": "Tinggi"}[pair["pref_energi"]]

    checks = [
        (
            pair["energi"] == expected_energy,
            "tingkat energinya",
            f"{pair['energi'].lower()}, pas untuk kamu yang mencari kucing {pair['pref_energi'].lower()}",
        ),
        (
            pair["pref_umur"] == pair["kategori_usia"],
            "usianya",
            f"masuk kategori {pair['kategori_usia'].lower()}, seperti yang kamu inginkan",
        ),
        (
            pair["pref_ramah"] == pair["skor_ramah"],
            "skor keramahannya",
            f"{pair['skor_ramah']} dari 5, sama dengan tingkat keramahan yang kamu pilih",
        ),
        (
            pair["lokasi_pemeliharaan"] in parse_multilabel(pair["req_pemeliharaan"]),
            "kucing ini",
            f"cocok dipelihara di area {pair['lokasi_pemeliharaan'].lower()}, sesuai dengan lokasi yang kamu pilih",
        ),
        (
            pair["tipe_hunian"] in parse_multilabel(pair["req_hunian"]),
            f"{pair['tipe_hunian'].lower()} yang kamu tempati",
            "termasuk jenis hunian yang disarankan untuk kucing ini",
        ),
        (
            pair["ada_anak"] == "Ya" and pair["cocok_anak"] == "Ya",
            "kucing ini",
            "cocok tinggal bersama anak, sesuai dengan kondisi keluarga kamu",
        ),
        (
            pair["jml_kucing"] != "0" and pair["cocok_kucing"] == "Ya",
            "kucing yang sudah ada di rumah",
            "bisa tinggal bersama kucing ini",
        ),
        (
            pair["pref_gender"] == pair["gender"],
            "jenis kelaminnya",
            f"{pair['gender'].lower()}, seperti yang kamu pilih",
        ),
        (
            pair["pengalaman"] == pair["req_pengalaman"],
            "kebutuhan perawatannya",
            (
                "sesuai untuk kamu yang baru mulai merawat kucing"
                if pair["req_pengalaman"] == "Pemula"
                else "sesuai dengan pengalaman kamu dalam merawat kucing"
            ),
        ),
    ]

    return [(subject, detail) for is_match, subject, detail in checks if is_match][:3]


# Menyusun template dua atau tiga kalimat.
def template_reason(matches: list[tuple[str, str]]) -> str:
    if not matches:
        return (
            "Kucing ini bisa menjadi salah satu pilihan untuk kamu pertimbangkan. "
            "Karakter, usia, dan pola pemeliharaannya menjadi bagian dari penilaian berdasarkan preferensi kamu."
        )

    sentences = []
    for index, (subject, detail) in enumerate(matches):
        if index == 2:
            sentences.append(f"Selain itu, {subject} {detail}.")
        else:
            connector = " juga" if index == 1 else ""
            sentences.append(f"{subject[0].upper()}{subject[1:]}{connector} {detail}.")

    if len(sentences) == 1:
        sentences.append("Kamu bisa melihat kebutuhan perawatannya di profil kucing.")
    return " ".join(sentences)


# Meminta Gemini menganalisis kandidat teratas dalam satu panggilan.
async def generate_top_reasons(client: httpx.AsyncClient, api_key: str, model: str, batch: list[dict]) -> dict[int, str]:
    if not api_key or not batch:
        return {}

    prompt = (
        "Bandingkan sendiri fitur adopter dan kucing untuk setiap rank. "
        "Pilih aspek yang benar-benar cocok berdasarkan nilai pada kedua profil. "
        "Preferensi Tenang sesuai dengan energi Rendah, dan Aktif sesuai dengan Tinggi. "
        "Hunian dan pemeliharaan cocok jika pilihan adopter tercantum pada profil kucing. "
        "Lewati preferensi Tidak Ada. Bahas kecocokan dengan anak atau kucing lain hanya jika relevan dengan kondisi adopter. "
        "Tulis satu paragraf yang mengalir dengan target dua sampai tiga kalimat. "
        "Sapa pembaca dengan kata 'kamu'. "
        "Jika faktanya terbatas, jelaskan kecocokan yang didukung data tanpa menambah klaim. "
        "Gunakan match_score hanya sebagai konteks. Jangan sebut angka skor, peringkat, atau penalti dalam alasan. "
        "Jangan menyimpulkan kecocokan secara keseluruhan. Kembalikan rank dan reason untuk tiap kandidat. "
        "Data kandidat: " + json.dumps(batch, ensure_ascii=False)
    )

    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": REASON_SCHEMA,
            "maxOutputTokens": 512,
        },
    }

    try:
        async with asyncio.timeout(GEMINI_TIMEOUT):
            response = await client.post(
                f"{GEMINI_URL}/{quote(model, safe='')}:generateContent",
                headers={"x-goog-api-key": api_key}, json=body,
            )
            response.raise_for_status()

            candidate = response.json()["candidates"][0]
            if candidate.get("finishReason") != "STOP":
                raise ValueError("Respons Gemini belum selesai.")

            text = "".join(
                part.get("text", "")
                for part in candidate["content"]["parts"]
                if not part.get("thought")
            )
            entries = json.loads(text)["reasons"]
            expected_ranks = {item["rank"] for item in batch}
            reasons = {}

            for entry in entries:
                rank, reason = entry["rank"], entry["reason"]
                if type(rank) is not int or rank not in expected_ranks or rank in reasons or not isinstance(reason, str):
                    raise ValueError("Format alasan Gemini tidak valid.")

                reason = " ".join(reason.split())
                if not reason:
                    raise ValueError("Alasan Gemini kosong.")
                reasons[rank] = reason

            if reasons.keys() != expected_ranks:
                raise ValueError("Alasan Gemini belum lengkap.")

    except httpx.HTTPStatusError as error:
        logger.warning("Gemini HTTP %s. Memakai template.", error.response.status_code)
        return {}
    except (TimeoutError, httpx.RequestError, ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
        logger.warning("Gemini gagal (%s). Memakai template.", type(error).__name__)
        return {}

    logger.info("Gemini berhasil membuat alasan untuk %s kandidat.", len(reasons))
    return reasons


# Mengisi match_reasons sesuai urutan skor model.
async def add_match_reasons(ranked: list[dict], client: httpx.AsyncClient, api_key: str, model: str) -> list[dict]:
    batch = [
        {
            "rank": rank,
            "match_score": float(pair["match_score"]),
            "adopter": {field: pair[field] for field in ADOPTER_FEATURES},
            "kucing": {field: pair[field] for field in CAT_FEATURES},
        }
        for rank, pair in enumerate(ranked[:GEMINI_TOP_COUNT], start=1)
    ]

    generated = await generate_top_reasons(client, api_key, model, batch)
    recommendations = []

    for rank, pair in enumerate(ranked, start=1):
        reason = generated.get(rank) or template_reason(collect_matches(pair))
        recommendations.append({
            "cat_id": pair["cat_id"],
            "match_score": pair["match_score"],
            "match_reasons": [reason],
            "rank_order": rank,
        })

    return recommendations
