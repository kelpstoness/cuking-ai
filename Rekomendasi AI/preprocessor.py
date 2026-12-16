
import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin

# Menentukan kategori yang diizinkan pada data sumber.
ADOPTER_CATEGORIES = {
    "pref_ramah": [1, 2, 3, 4, 5],
    "pref_energi": ["Rendah", "Tinggi"],
    "jam_ditinggal": ["0-4", "5-8", ">8"],
    "pref_gender": ["Jantan", "Betina", "Tidak Ada"],
    "pref_umur": ["Kitten", "Remaja", "Dewasa", "Tidak Ada"],
    "ada_anak": ["Ya", "Tidak"],
    "jml_kucing": ["0", "1-2", "3-5", ">5"],
    "pengalaman": ["Pemula", "Berpengalaman"],
    "tipe_hunian": ["Rumah tapak", "Apartemen", "Kontrakan", "Kost"],
    "lokasi_pemeliharaan": ["Indoor", "Semi-Outdoor", "Outdoor"]
}

CAT_CATEGORIES = {
    "skor_ramah": [1, 2, 3, 4, 5],
    "energi": ["Rendah", "Tinggi"],
    "butuh_main": ["Ya", "Tidak"],
    "jenis_kelamin": ["Jantan", "Betina"],
    "kategori_usia": ["Kitten", "Remaja", "Dewasa"],
    "cocok_anak": ["Ya", "Tidak"],
    "cocok_kucing": ["Ya", "Tidak"],
    "wajib_teman": ["Ya", "Tidak"],
    "req_pengalaman": ["Pemula", "Berpengalaman"],
    "status_adopsi": ["Tersedia", "Dalam proses", "Diadopsi", "Tidak Tersedia"]
}

CAT_MULTILABEL = {
    "req_hunian": ["Rumah tapak", "Apartemen"],
    "req_pemeliharaan": ["Indoor", "Semi-Outdoor", "Outdoor"]
}

# Memeriksa kolom wajib, nilai kosong, dan ID.
def validate_structure(data, required_columns, id_column):
    missing_columns = sorted(set(required_columns) - set(data.columns))
    if missing_columns:
        raise ValueError(f"Kolom tidak ditemukan: {missing_columns}")

    missing_counts = data[required_columns].isna().sum()
    missing_counts = missing_counts[missing_counts > 0]
    if not missing_counts.empty:
        raise ValueError(f"Nilai kosong pada kolom wajib: {missing_counts.to_dict()}")

    if not data[id_column].is_unique:
        raise ValueError(f"{id_column} harus unik.")

# Memeriksa kategori tunggal dan kategori yang dipisahkan titik koma.
def validate_categories(series, allowed, name):
    invalid = sorted(set(series.dropna()) - set(allowed), key=str)
    if invalid:
        raise ValueError(f"Nilai tidak valid pada {name}: {invalid}")

def parse_multilabel(value):
    return {item.strip() for item in value.split(";")}

def validate_multilabel(series, allowed, name):
    values = {item for value in series for item in parse_multilabel(value)}
    invalid = sorted(values - set(allowed))
    if invalid:
        raise ValueError(f"Nilai tidak valid pada {name}: {invalid}")

# Menentukan urutan yang sama untuk kedua vektor cosine.
VECTOR_FEATURES = [
    "ramah_1", "ramah_2", "ramah_3", "ramah_4", "ramah_5",
    "energi_tenang", "energi_aktif",
    "ditinggal_0_4", "ditinggal_5_8", "ditinggal_lebih_8",
    "gender_jantan", "gender_betina",
    "usia_kitten", "usia_remaja", "usia_dewasa"
]
VECTOR_SIZE = len(VECTOR_FEATURES)

# Menyimpan besaran pengurangan sebagai angka positif.
PENALTY_WEIGHTS = {
    "kost": 0.35,
    "anak_tidak_cocok": 0.35,
    "kucing_lain_tidak_cocok": 0.35,
    "wajib_teman_tidak_terpenuhi": 0.25,
    "pengalaman_tidak_sesuai": 0.25,
    "hunian_tidak_sesuai": 0.20,
    "pemeliharaan_tidak_sesuai": 0.20,
    "kontrakan": 0.10
}

PENALTY_FEATURES = list(PENALTY_WEIGHTS)
PENALTY_VALUES = np.array(list(PENALTY_WEIGHTS.values()))
PENALTY_COLUMNS = [f"penalti_{name}" for name in PENALTY_FEATURES]

ADOPTER_FEATURES = list(ADOPTER_CATEGORIES)
CAT_FEATURES = [
    "skor_ramah", "energi", "butuh_main", "gender", "kategori_usia", "cocok_anak", "cocok_kucing",
    "wajib_teman", "req_pengalaman", "req_hunian", "req_pemeliharaan"
]
MODEL_INPUT_COLUMNS = ADOPTER_FEATURES + CAT_FEATURES
MODEL_FEATURE_NAMES = [f"adopter_{name}" for name in VECTOR_FEATURES] + [f"kucing_{name}" for name in VECTOR_FEATURES] + PENALTY_COLUMNS

# Mengubah kategori tunggal dan skor keramahan menjadi vektor biner.
def encode_single(value, categories):
    return [int(value == category) for category in categories]

def encode_friendly(score):
    return [int(position <= score) for position in range(1, 6)]

# Menandai setiap kondisi penalti sesuai urutan konfigurasi.
def encode_penalties(row):
    req_hunian = parse_multilabel(row.req_hunian)
    req_pemeliharaan = parse_multilabel(row.req_pemeliharaan)

    conditions = {
        "kost": row.tipe_hunian == "Kost",
        "anak_tidak_cocok": row.ada_anak == "Ya" and row.cocok_anak == "Tidak",
        "kucing_lain_tidak_cocok": row.jml_kucing != "0" and row.cocok_kucing == "Tidak",
        "wajib_teman_tidak_terpenuhi": row.jml_kucing == "0" and row.wajib_teman == "Ya",
        "pengalaman_tidak_sesuai": row.pengalaman == "Pemula" and row.req_pengalaman == "Berpengalaman",
        "hunian_tidak_sesuai": row.tipe_hunian in {"Rumah tapak", "Apartemen"} and row.tipe_hunian not in req_hunian,
        "pemeliharaan_tidak_sesuai": row.lokasi_pemeliharaan not in req_pemeliharaan,
        "kontrakan": row.tipe_hunian == "Kontrakan"
    }
    return [int(conditions[name]) for name in PENALTY_FEATURES]

# Membentuk vektor adopter, vektor kucing, dan penanda penalti.
class PairPreprocessor(TransformerMixin, BaseEstimator):
    def fit(self, X, y=None):
        return self

    def transform(self, pairs):
        vectors = []
        gender_categories = ["Jantan", "Betina"]
        age_categories = ["Kitten", "Remaja", "Dewasa"]

        for row in pairs[MODEL_INPUT_COLUMNS].itertuples(index=False):
            adopter = encode_friendly(row.pref_ramah)
            cat = encode_friendly(row.skor_ramah)

            adopter += encode_single(row.pref_energi, ["Tenang", "Aktif"])
            cat += encode_single(row.energi, ["Rendah", "Tinggi"])

            adopter += encode_single(row.jam_ditinggal, ["0-4", "5-8", ">8"])
            cat += [1, 1, 0] if row.butuh_main == "Ya" else [1, 1, 1]

            adopter += [1, 1] if row.pref_gender == "Tidak Ada" else encode_single(row.pref_gender, gender_categories)
            cat += encode_single(row.gender, gender_categories)

            adopter += [1, 1, 1] if row.pref_umur == "Tidak Ada" else encode_single(row.pref_umur, age_categories)
            cat += encode_single(row.kategori_usia, age_categories)

            vectors.append(adopter + cat + encode_penalties(row))

        return np.asarray(vectors, dtype=int)

HARD_FILTER_RULES = ["anak_tidak_cocok", "kucing_lain_tidak_cocok", "wajib_teman_tidak_terpenuhi"]
HARD_FILTER_COLUMNS = [f"penalti_{name}" for name in HARD_FILTER_RULES]
