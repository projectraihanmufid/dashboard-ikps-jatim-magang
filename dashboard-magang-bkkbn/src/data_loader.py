"""Membaca dan memeriksa tujuh tabel baseline yang dipakai aplikasi."""

from zipfile import BadZipFile

import pandas as pd
import streamlit as st

from .config import DIMS, WORKBOOK, area, fmt

REGION = "ID_Wilayah"
CODE = "Kode_Indikator"

# Jumlah baris, kunci unik, dan kolom yang dibutuhkan tampilan atau validasi.
TABLES = {
    "Wilayah": (38, [REGION], "KabKota Tipe Bakorwil Tahun"),
    "Indeks_Wilayah": (
        38,
        [REGION],
        "KabKota Tipe Bakorwil Klaster Klaster_ID Skor_AMPI Rank_AMPI "
        "Penalti_AMPI Geser_Peringkat_AMPI Prioritas_Intervensi",
    ),
    "Referensi_Indikator": (9, [CODE], "Indikator Dimensi_IKPS Target"),
    "Capaian_Indikator": (
        342,
        [REGION, CODE],
        "KabKota Indikator Dimensi_IKPS Nilai_Mentah Nilai_Analisis Target "
        "Skor_Normalisasi Flag_Imputasi Flag_Estimasi",
    ),
    "Skor_Dimensi": (190, [REGION, "Dimensi_IKPS"], "KabKota Skor_Dimensi"),
    "Gap_Prioritas": (
        342,
        [REGION, CODE],
        "KabKota Indikator Rank_Prioritas Flag_Top3",
    ),
    "MasterPlan_Klaster": (
        5,
        ["Klaster"],
        "Jumlah_Daerah Fase_Intervensi Target_Skor_AMPI Indikator_Prioritas",
    ),
}


def validate(data):
    for name, (count, key, fields) in TABLES.items():
        table = data[name]
        missing = (set(key) | set(fields.split())) - set(table)
        if missing:
            raise ValueError(f"{name} kehilangan kolom {', '.join(sorted(missing))}.")
        if (
            len(table) != count
            or table[key].isna().any().any()
            or table.duplicated(key).any()
        ):
            raise ValueError(
                f"{name} memerlukan {count} baris dengan kunci unik {', '.join(key)}."
            )

    regions = data["Wilayah"].set_index(REGION)
    ref = data["Referensi_Indikator"].set_index(CODE)
    if (
        regions.Tipe.value_counts().to_dict() != {"Kabupaten": 29, "Kota": 9}
        or not regions.Tahun.eq(2024).all()
        or not regions.KabKota.is_unique
    ):
        raise ValueError("Identitas 38 wilayah pada baseline 2024 tidak cocok.")
    for name, table in data.items():
        if (
            REGION in table
            and not table[REGION].map(regions.KabKota).eq(table.KabKota).all()
        ):
            raise ValueError(f"Relasi wilayah pada {name} tidak cocok.")
        if (
            CODE in table
            and not table[CODE].map(ref.Indikator).eq(table.Indikator).all()
        ):
            raise ValueError(f"Relasi indikator pada {name} tidak cocok.")
        if "Dimensi_IKPS" in table and set(table.Dimensi_IKPS) != set(DIMS):
            raise ValueError(f"Lima dimensi IKPS pada {name} tidak cocok.")

    idx = data["Indeks_Wilayah"]
    for col in ("Tipe", "Bakorwil"):
        if not idx[REGION].map(regions[col]).eq(idx[col]).all():
            raise ValueError(f"{col} berbeda antara tabel indeks dan wilayah.")
    codes = idx.Klaster.str.extract(r"^K([1-5])\b", expand=False)
    if (
        set(idx.Klaster_ID) != set(range(1, 6))
        or not codes.eq(idx.Klaster_ID.astype(str)).all()
    ):
        raise ValueError("ID dan label klaster K1–K5 tidak cocok.")
    if (
        not idx.Skor_AMPI.between(0, 100).all()
        or not idx.Rank_AMPI.between(1, 38).all()
    ):
        raise ValueError("Skor atau peringkat AMPI di luar rentang baseline.")
    plan = data["MasterPlan_Klaster"]
    if not plan.Klaster.map(idx.Klaster.value_counts()).eq(plan.Jumlah_Daerah).all():
        raise ValueError("Jumlah anggota klaster berbeda dari master plan.")

    obs = data["Capaian_Indikator"]
    for col in ("Dimensi_IKPS", "Target"):
        if not obs[CODE].map(ref[col]).eq(obs[col]).all():
            raise ValueError(f"{col} berbeda antara capaian dan referensi indikator.")
    if not obs.Nilai_Mentah.isna().eq(obs.Flag_Imputasi).all():
        raise ValueError("Penanda imputasi tidak sesuai dengan nilai mentah kosong.")
    gaps = data["Gap_Prioritas"]
    if (
        not gaps.Flag_Top3.eq(gaps.Rank_Prioritas.between(1, 3)).all()
        or not gaps.groupby(REGION).Flag_Top3.sum().eq(3).all()
    ):
        raise ValueError("Tiga prioritas per wilayah tidak konsisten.")


@st.cache_data(show_spinner="Membaca workbook IKPS…", max_entries=2)
def read(path, stamp, size):
    # Waktu modifikasi dan ukuran menjadi bagian dari kunci cache Streamlit.
    data = pd.read_excel(path, sheet_name=list(TABLES), engine="openpyxl")
    validate(data)
    return data


def load():
    stat = WORKBOOK.stat()
    return read(WORKBOOK, stat.st_mtime_ns, stat.st_size)


def check_workbook(source):
    """Baca dan periksa workbook unggahan (path atau berkas) tanpa menyimpannya.

    Melempar ValueError dengan alasan yang dapat dibaca admin bila berkas belum layak dipakai.
    """
    try:
        data = pd.read_excel(source, sheet_name=list(TABLES), engine="openpyxl")
    except (BadZipFile, OSError, KeyError, TypeError) as exc:
        raise ValueError("Berkas bukan workbook Excel (.xlsx) yang valid.") from exc
    except ValueError as exc:
        raise ValueError(f"Tujuh sheet yang diwajibkan tidak lengkap. {exc}") from exc
    validate(data)
    return data


def summarize(data):
    """Ringkasan jumlah baris dan kolom setiap tabel untuk panel admin."""
    return [
        {"Tabel": name, "Baris": len(data[name]), "Kolom": data[name].shape[1], "Wajib": rows}
        for name, (rows, _, _) in TABLES.items()
    ]


TOLERANCE = 0.01  # selisih skor yang masih dianggap pembulatan


def consistency_warnings(data):
    """Pemeriksaan rumus (tidak memblokir): nilai turunan harus sejalan dengan nilai dasarnya.

    Dashboard menampilkan nilai yang tertulis di workbook. Bila admin mengubah nilai dasar tetapi
    tidak menghitung ulang kolom turunannya, peringatan ini menunjukkan di mana ketidaksesuaian itu.
    """
    obs = data["Capaian_Indikator"]
    dim = data["Skor_Dimensi"].set_index([REGION, "Dimensi_IKPS"]).Skor_Dimensi
    idx = data["Indeks_Wilayah"].set_index(REGION)
    notes = []

    def off(a, b, limit=TOLERANCE):
        return int(((a - b).abs() > limit).sum())

    n = off((obs.Nilai_Analisis / obs.Target * 100).clip(upper=100), obs.Skor_Normalisasi)
    if n:
        notes.append(f"Skor normalisasi pada {n} baris tidak sama dengan nilai analisis ÷ target (maksimum 100).")
    mean_dim = obs.groupby([REGION, "Dimensi_IKPS"]).Skor_Normalisasi.mean()
    n = off(mean_dim.reindex(dim.index), dim)
    if n:
        notes.append(f"Skor dimensi pada {n} baris tidak sama dengan rerata skor normalisasi indikatornya.")
    stats = dim.groupby(level=0).agg(["mean", lambda s: s.var(ddof=0)])
    stats.columns = ["mean", "var"]
    penalty = stats["var"] / stats["mean"]
    n = off(penalty.reindex(idx.index), idx.Penalti_AMPI)
    if n:
        notes.append(f"Penalti AMPI pada {n} daerah tidak sama dengan varians antardimensi ÷ rerata dimensi.")
    n = off((stats["mean"] - penalty).reindex(idx.index), idx.Skor_AMPI)
    if n:
        notes.append(f"Skor AMPI pada {n} daerah tidak sama dengan rerata dimensi dikurangi penalti.")
    n = int((idx.Skor_AMPI.rank(ascending=False, method="min") != idx.Rank_AMPI).sum())
    if n:
        notes.append(f"Peringkat AMPI pada {n} daerah tidak sesuai urutan skor.")
    return notes


def signed(value):
    """Selisih bertanda dengan format angka Indonesia, mis. +1,25 atau -0,40."""
    return ("+" if value > 0 else "-" if value < 0 else "") + fmt(abs(value))


def compare(old, new):
    """Perbandingan ringkas workbook aktif dan workbook baru untuk pratinjau admin."""
    a = old["Indeks_Wilayah"].set_index(REGION)
    b = new["Indeks_Wilayah"].set_index(REGION).reindex(a.index)
    delta = (b.Skor_AMPI - a.Skor_AMPI).dropna()
    rank_changed = int((a.Rank_AMPI != b.Rank_AMPI).sum())
    cluster_changed = int((a.Klaster_ID != b.Klaster_ID).sum())
    rows = [
        {"Ukuran": "Median AMPI", "Sekarang": fmt(a.Skor_AMPI.median()), "Berkas baru": fmt(b.Skor_AMPI.median())},
        {"Ukuran": "Rerata penalti", "Sekarang": fmt(a.Penalti_AMPI.mean()), "Berkas baru": fmt(b.Penalti_AMPI.mean())},
        {"Ukuran": "Daerah berubah peringkat", "Sekarang": "-", "Berkas baru": f"{rank_changed} dari {len(a)}"},
        {"Ukuran": "Daerah berpindah klaster", "Sekarang": "-", "Berkas baru": f"{cluster_changed} dari {len(a)}"},
    ]
    if not delta.empty and delta.abs().max() > 0:
        up, down = delta.idxmax(), delta.idxmin()
        rows.append({"Ukuran": "Kenaikan skor terbesar", "Sekarang": "-", "Berkas baru": f"{area(a.KabKota[up])} ({signed(delta[up])})"})
        rows.append({"Ukuran": "Penurunan skor terbesar", "Sekarang": "-", "Berkas baru": f"{area(a.KabKota[down])} ({signed(delta[down])})"})
    return rows
