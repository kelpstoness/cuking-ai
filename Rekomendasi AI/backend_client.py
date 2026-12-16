import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


class BackendFeedError(RuntimeError):
    """Menandai kegagalan mengambil atau membaca data dari backend."""

# Menyamakan nama field Express dengan kolom katalog AI.
FIELD_ALIASES = {
    "cat_id": ("cat_id", "id"),
    "cat_code": ("cat_code", "kucing_id"),
    "nama": ("nama", "name"),
    "status_adopsi": ("status_adopsi", "status"),
    "kategori_usia": ("kategori_usia", "age_category"),
    "gender": ("gender", "jenis_kelamin"),
    "skor_ramah": ("skor_ramah", "friendliness_score"),
    "energi": ("energi", "energy_level"),
    "butuh_main": ("butuh_main", "needs_regular_play"),
    "cocok_anak": ("cocok_anak", "compatible_with_kids"),
    "cocok_kucing": ("cocok_kucing", "compatible_with_cats"),
    "wajib_teman": ("wajib_teman", "requires_cat_companion"),
    "req_pengalaman": ("req_pengalaman", "req_experience"),
    "req_hunian": ("req_hunian", "req_housing"),
    "req_pemeliharaan": ("req_pemeliharaan", "req_care_area"),
}

PROFILE_FIELDS = (
    "cat_id", "cat_code", "nama", "status_adopsi", "updated_at", "skor_ramah",
    "energi", "butuh_main", "gender", "kategori_usia", "cocok_anak",
    "cocok_kucing", "wajib_teman", "req_pengalaman", "req_hunian", "req_pemeliharaan",
)

VALID_STATUSES = {"Tersedia", "Dalam proses", "Diadopsi", "Tidak Tersedia"}


# Membaca field wajib berdasarkan nama yang tersedia.
def read_field(profile: dict, field: str):
    for name in FIELD_ALIASES.get(field, (field,)):
        if name in profile and profile[name] is not None:
            return profile[name]

    raise BackendFeedError(f"Profil kucing tidak memiliki field {field}.")


# Mengubah satu profil backend menjadi data yang siap masuk katalog.
def normalize_candidate(profile: dict) -> dict | None:
    if not isinstance(profile, dict):
        raise BackendFeedError("Profil kucing harus berupa objek JSON.")

    status = read_field(profile, "status_adopsi")
    if not isinstance(status, str) or status not in VALID_STATUSES:
        raise BackendFeedError(f"Status adopsi tidak valid: {status!r}")

    if status != "Tersedia" or profile.get("deceased_date") is not None:
        return None

    candidate = {field: read_field(profile, field) for field in PROFILE_FIELDS}

    # Menyamakan format kategori jamak dengan input preprocessor.
    for field in ("req_hunian", "req_pemeliharaan"):
        value = candidate[field]
        if isinstance(value, list) and all(isinstance(item, str) and item.strip() for item in value):
            candidate[field] = "; ".join(item.strip() for item in value)

    score = candidate["skor_ramah"]
    if type(score) is not int or not 1 <= score <= 5:
        raise BackendFeedError("skor_ramah harus berupa bilangan bulat 1–5.")

    for field, value in candidate.items():
        if field != "skor_ramah" and (not isinstance(value, str) or not value.strip()):
            raise BackendFeedError(f"Field {field} harus berupa teks yang terisi.")

    return candidate


class BackendClient:
    def __init__(self, base_url: str, webhook_secret: str, timeout: float = 5.0):
        self.feed_url = f"{base_url.rstrip('/')}/api/v1/cats/ai-feed"
        self.webhook_secret = webhook_secret
        self.timeout = timeout

    # Mengirim GET ke feed dengan secret yang disepakati.
    def _get_json(self, url: str, allow_not_found: bool = False):
        request = Request(url, headers={
            "Accept": "application/json",
            "x-ai-webhook-secret": self.webhook_secret,
        })

        try:
            with urlopen(request, timeout=self.timeout) as response:
                payload = json.load(response)
        except HTTPError as error:
            if allow_not_found and error.code == 404:
                return None
            raise BackendFeedError(f"Backend mengembalikan HTTP {error.code}.") from error
        except (URLError, TimeoutError) as error:
            raise BackendFeedError("Feed backend tidak bisa dihubungi.") from error
        except (ValueError, UnicodeError) as error:
            raise BackendFeedError("Respons feed backend bukan JSON yang valid.") from error

        # Menerima payload langsung atau payload di dalam field data.
        data = payload.get("data", payload) if isinstance(payload, dict) else payload
        if data is None:
            raise BackendFeedError("Respons feed tidak berisi data.")
        return data

    # Menarik seluruh kandidat untuk sinkronisasi awal.
    def get_available_cats(self) -> list[dict]:
        query = urlencode({"status": "Tersedia"})
        data = self._get_json(f"{self.feed_url}?{query}")

        profiles = data.get("cats") if isinstance(data, dict) else data
        if not isinstance(profiles, list):
            raise BackendFeedError("Feed harus berisi daftar kucing pada field cats.")

        # Memastikan feed lengkap sebelum mengganti katalog Supabase.
        total_cats = data.get("total_cats") if isinstance(data, dict) else None
        if total_cats is not None and total_cats != len(profiles):
            raise BackendFeedError(
                f"Feed mengirim {len(profiles)} profil, tetapi total_cats = {total_cats}."
            )

        candidates = []
        for profile in profiles:
            candidate = normalize_candidate(profile)
            if candidate is not None:
                candidates.append(candidate)

        return candidates

    # Menarik profil terkini berdasarkan UUID atau kode kucing.
    def get_candidate(self, id_or_code: str) -> dict | None:
        identifier = quote(id_or_code, safe="")
        profile = self._get_json(f"{self.feed_url}/{identifier}", allow_not_found=True)

        return normalize_candidate(profile) if profile is not None else None