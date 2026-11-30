"""Uji alur admin mengganti workbook: pemeriksaan format, rumus, perbandingan, dan penerapan."""

import io
import shutil

import pandas as pd
import pytest

from src import admin_view, data_loader
from src.config import WORKBOOK

REGION = "ID_Wilayah"


@pytest.fixture(scope="module")
def original():
    return data_loader.check_workbook(WORKBOOK)


def to_xlsx(tables):
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for name, frame in tables.items():
            frame.to_excel(writer, sheet_name=name, index=False)
    return buffer.getvalue()


def recompute(tables):
    """Hitung ulang kolom turunan dari nilai analisis, seperti yang dilakukan notebook penelitian."""
    t = {k: v.copy() for k, v in tables.items()}
    obs = t["Capaian_Indikator"]
    obs["Skor_Normalisasi"] = (obs.Nilai_Analisis / obs.Target * 100).clip(upper=100)
    dim = obs.groupby([REGION, "Dimensi_IKPS"]).Skor_Normalisasi.mean().rename("Skor_Dimensi").reset_index()
    t["Skor_Dimensi"] = t["Skor_Dimensi"][[REGION, "KabKota", "Dimensi_IKPS"]].merge(dim, on=[REGION, "Dimensi_IKPS"])
    stats = dim.groupby(REGION).Skor_Dimensi.agg(["mean", lambda s: s.var(ddof=0)])
    stats.columns = ["mean", "var"]
    idx = t["Indeks_Wilayah"].set_index(REGION)
    idx["Penalti_AMPI"] = (stats["var"] / stats["mean"]).reindex(idx.index)
    idx["Skor_AMPI"] = (stats["mean"] - idx.Penalti_AMPI).reindex(idx.index)
    idx["Rank_AMPI"] = idx.Skor_AMPI.rank(ascending=False, method="min").astype(int)
    t["Indeks_Wilayah"] = idx.reset_index()[t["Indeks_Wilayah"].columns]
    return t


def changed_values(original):
    """Workbook berformat sama, tetapi capaian satu daerah diturunkan 15 poin."""
    t = {k: v.copy() for k, v in original.items()}
    obs = t["Capaian_Indikator"]
    mask = obs[REGION].eq("JT2024-14")
    obs.loc[mask, "Nilai_Analisis"] = obs.loc[mask, "Nilai_Analisis"] - 15
    return recompute(t)


def test_current_workbook_is_formula_consistent(original):
    assert data_loader.consistency_warnings(original) == []


def test_recomputed_copy_with_new_values_is_accepted(original):
    new = changed_values(original)
    fresh = data_loader.check_workbook(io.BytesIO(to_xlsx(new)))
    assert data_loader.consistency_warnings(fresh) == []
    before = original["Indeks_Wilayah"].set_index(REGION).Skor_AMPI["JT2024-14"]
    after = fresh["Indeks_Wilayah"].set_index(REGION).Skor_AMPI["JT2024-14"]
    assert after < before - 5

    rows = {r["Ukuran"]: r for r in data_loader.compare(original, fresh)}
    assert "Penurunan skor terbesar" in rows
    assert "Kab. Malang" in rows["Penurunan skor terbesar"]["Berkas baru"]


def test_inconsistent_derived_values_only_warn(original):
    t = {k: v.copy() for k, v in original.items()}
    t["Indeks_Wilayah"].loc[0, "Skor_AMPI"] = 50.0
    fresh = data_loader.check_workbook(io.BytesIO(to_xlsx(t)))  # tidak ditolak
    notes = " ".join(data_loader.consistency_warnings(fresh))
    assert "Skor AMPI" in notes and "Peringkat AMPI" in notes


def test_wrong_format_is_rejected_with_readable_reason(original):
    with pytest.raises(ValueError, match="bukan workbook"):
        data_loader.check_workbook(io.BytesIO(b"bukan excel"))
    missing_sheet = {k: v for k, v in original.items() if k != "Gap_Prioritas"}
    with pytest.raises(ValueError, match="sheet"):
        data_loader.check_workbook(io.BytesIO(to_xlsx(missing_sheet)))
    no_column = {k: v.copy() for k, v in original.items()}
    no_column["Indeks_Wilayah"] = no_column["Indeks_Wilayah"].drop(columns=["Skor_AMPI"])
    with pytest.raises(ValueError, match="Skor_AMPI"):
        data_loader.check_workbook(io.BytesIO(to_xlsx(no_column)))
    short = {k: v.copy() for k, v in original.items()}
    short["Indeks_Wilayah"] = short["Indeks_Wilayah"].iloc[:-1]
    with pytest.raises(ValueError, match="38 baris"):
        data_loader.check_workbook(io.BytesIO(to_xlsx(short)))


def test_apply_workbook_replaces_file_and_keeps_backup(original, tmp_path, monkeypatch):
    live = tmp_path / "data" / WORKBOOK.name
    live.parent.mkdir()
    shutil.copy2(WORKBOOK, live)
    logged = []
    monkeypatch.setattr(admin_view, "ROOT", tmp_path)
    monkeypatch.setattr(admin_view, "WORKBOOK", live)
    monkeypatch.setattr(data_loader, "WORKBOOK", live)
    monkeypatch.setattr(admin_view.auth, "store", lambda: type("Log", (), {"log": lambda self, *a: logged.append(a)})())

    raw = to_xlsx(changed_values(original))
    admin_view.apply_workbook(raw, "admin")

    assert live.read_bytes() == raw
    assert len(list((tmp_path / "data" / "backup").glob("*.xlsx"))) == 1
    assert logged and logged[0][1] == "data_diperbarui"
    shown = data_loader.load()["Indeks_Wilayah"].set_index(REGION).Skor_AMPI["JT2024-14"]
    old = original["Indeks_Wilayah"].set_index(REGION).Skor_AMPI["JT2024-14"]
    assert shown < old - 5, "Dashboard harus membaca nilai dari berkas yang baru"
