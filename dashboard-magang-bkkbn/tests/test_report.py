"""Uji pembuatan laporan PDF dan kelas warna bersama (tanpa server Streamlit)."""

import io

import pandas as pd
import pytest

from src import report
from src.config import WORKBOOK
from src.data_loader import check_workbook
from src.filters import Scope
from src.scales import class_index, classes


@pytest.fixture(scope="module")
def data():
    return check_workbook(WORKBOOK)


def make_scope(data, group_mask=None, focus_name=None):
    idx = data["Indeks_Wilayah"]
    group = idx if group_mask is None else idx[group_mask(idx)]
    focus = None if focus_name is None else idx[idx.KabKota.eq(focus_name)].iloc[0]
    return Scope(idx, group, focus, "Seluruh Jawa Timur")


def square_paths(data):
    """Peta sintetis: satu persegi kecil per wilayah, cukup untuk menguji jalur menggambar."""
    ids = data["Indeks_Wilayah"].ID_Wilayah.tolist()
    return {
        ident: f"M{10 + 8 * (i % 20)},{200 + 8 * (i // 20)} {16 + 8 * (i % 20)},{200 + 8 * (i // 20)} "
        f"{16 + 8 * (i % 20)},{206 + 8 * (i // 20)} {10 + 8 * (i % 20)},{206 + 8 * (i // 20)}Z"
        for i, ident in enumerate(ids)
    }


def page_count(pdf):
    pypdf = pytest.importorskip("pypdf")
    return len(pypdf.PdfReader(io.BytesIO(pdf)).pages)


def test_safe_keeps_text_encodable_in_builtin_fonts():
    assert report.safe("≥92,1 → naik") == ">=92,1 -> naik"
    assert report.safe(None) == ""
    report.safe("Kab. Malang · Tahun 2024").encode("cp1252")
    assert report.safe("日本").encode("cp1252")


def test_build_pdf_for_all_regions(data):
    pdf = report.build_pdf(data, make_scope(data), square_paths(data))
    assert pdf.startswith(b"%PDF") and len(pdf) > 10_000
    assert page_count(pdf) == 3


def test_build_pdf_with_focus_filter_and_no_map(data):
    scope = make_scope(data, lambda idx: idx.Tipe.eq("Kota"), "KAB. MALANG")
    pdf = report.build_pdf(data, scope, None)
    assert pdf.startswith(b"%PDF")
    assert page_count(pdf) >= 2


def test_build_pdf_with_empty_group_is_still_valid(data):
    scope = make_scope(data, lambda idx: idx.KabKota.eq("tidak ada"))
    pdf = report.build_pdf(data, scope, None)
    assert pdf.startswith(b"%PDF")
    assert page_count(pdf) == 1


def test_file_name_is_ascii_and_dated(data):
    name = report.file_name(make_scope(data))
    assert name.startswith("laporan-ikps-") and name.endswith(".pdf")
    assert name.isascii() and " " not in name


def test_class_index_matches_threshold_rule():
    values = pd.Series([70.0, 75.0, 80.0, 85.0, 90.0, 95.0, 99.0])
    cuts, colors, labels = classes(values)
    assert len(colors) == len(cuts) + 1 == len(labels)
    assert class_index(min(values) - 1, cuts) == 0
    assert class_index(max(values) + 1, cuts) == len(cuts)
    for cut in cuts:  # nilai tepat di batas masuk kelas yang lebih tinggi, seperti pada peta
        assert class_index(cut, cuts) > class_index(cut - 0.01, cuts)
