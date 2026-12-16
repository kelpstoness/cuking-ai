# Import koneksi HTTPS dan pengolahan JSON.
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class CatalogError(RuntimeError):
    """Menandai kegagalan membaca atau memperbarui katalog."""


class SupabaseCatalog:
    def __init__(self, project_url: str, secret_key: str, timeout: float = 5.0):
        self.api_url = f"{project_url.rstrip('/')}/rest/v1"
        self.secret_key = secret_key
        self.timeout = timeout

    # Mengirim request ke Supabase Data API.
    def _request(
        self, method: str, path: str, params: dict | None = None,
        payload: dict | None = None, prefer: str | None = None
    ):
        url = f"{self.api_url}/{path}"
        if params:
            url = f"{url}?{urlencode(params)}"

        headers = {"apikey": self.secret_key, "Accept": "application/json"}
        body = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload).encode("utf-8")
        if prefer is not None:
            headers["Prefer"] = prefer

        request = Request(url, data=body, headers=headers, method=method)

        try:
            with urlopen(request, timeout=self.timeout) as response:
                content = response.read()
            return json.loads(content) if content else None
        except HTTPError as error:
            # Membaca kode dan pesan error dari Supabase.
            try:
                info = json.loads(error.read())
            except ValueError:
                info = {}

            if not isinstance(info, dict):
                info = {}

            code = info.get("code", "tanpa kode")
            message = str(info.get("message") or error.reason)
            if self.secret_key:
                message = message.replace(self.secret_key, "[disembunyikan]")

            raise CatalogError(
                f"Supabase menolak {method} {path} (HTTP {error.code}, kode {code}): {message}"
            ) from error
        except (URLError, TimeoutError) as error:
            raise CatalogError("Supabase tidak bisa dihubungi.") from error
        except ValueError as error:
            raise CatalogError("Respons Supabase tidak bisa dibaca sebagai JSON.") from error

    # Membaca kandidat per halaman agar seluruh baris terbaca.
    def list_candidates(self) -> list[dict]:
        candidates = []
        while True:
            page = self._request("GET", "cat_candidates", params={
                "select": "*",
                "order": "cat_code.asc,cat_id.asc",
                "limit": 500,
                "offset": len(candidates),
            })
            if not isinstance(page, list):
                raise CatalogError("Supabase tidak mengembalikan daftar kandidat.")
            if not page:
                return candidates

            candidates.extend(page)

    # Menambah atau memperbarui satu kucing berdasarkan UUID.
    def upsert_cat(self, cat: dict):
        self._request(
            "POST", "cat_candidates", params={"on_conflict": "cat_id"},
            payload=cat, prefer="resolution=merge-duplicates,return=minimal"
        )

    # Mengeluarkan satu kucing dari katalog kandidat.
    def remove_cat(self, cat_id: str):
        self._request(
            "DELETE", "cat_candidates", params={"cat_id": f"eq.{cat_id}"},
            prefer="return=minimal"
        )

    # Mengganti isi katalog dalam satu transaksi di Supabase.
    def replace_candidates(self, cats: list[dict]):
        self._request("POST", "rpc/replace_cat_candidates", payload={"p_candidates": cats})