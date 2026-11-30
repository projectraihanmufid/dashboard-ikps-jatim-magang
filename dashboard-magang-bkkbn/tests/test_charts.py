"""Uji keluaran HTML untuk grafik dan tabel peringkat (tanpa menjalankan server Streamlit)."""

import pandas as pd
import pytest

from src import charts, ranks


@pytest.fixture
def captured(monkeypatch):
    calls = []
    monkeypatch.setattr(charts.st, "html", lambda body, **kwargs: calls.append(body))
    return calls


def test_ramp_and_mix_stay_within_stops():
    assert charts.mix("#000000", "#ffffff", 0) == "#000000"
    assert charts.mix("#000000", "#ffffff", 1) == "#ffffff"
    stops = ["#ff0000", "#00ff00", "#0000ff"]
    assert charts.ramp(stops, -5) == "#ff0000"
    assert charts.ramp(stops, 5) == "#0000ff"
    assert charts.ramp(stops, 0.5) == "#00ff00"


def test_readable_on_picks_contrasting_text():
    assert charts.readable_on("#195e5c") == "#ffffff"
    assert charts.readable_on("#f1e1c9") != "#ffffff"


def test_hbars_has_value_tooltip_and_escapes_text(captured):
    charts.hbars(
        [
            dict(label="Kab. <b>X</b>", value=80, color="#267F7A", text="Skor: 80,0"),
            dict(label="Kota Y", value=250, color="#AB742F"),
        ],
        limit=100,
    )
    html = captured[0]
    assert html.count('class="hb"') == 2
    assert "&lt;b&gt;X&lt;/b&gt;" in html and "<b>X</b>" not in html
    assert 'role="tooltip"' in html
    assert "--v:100.0000" in html, "Nilai di atas batas harus dipotong ke batas skala"


def test_bars_formats_values_and_scale_note(captured):
    charts.bars(["A", "B"], [10.5, 20.25], "Skor", precision=1)
    html = captured[0]
    assert "10,5" in html and "Skala 0–100" in html


def test_clusters_counts_every_cluster_even_when_empty(captured):
    group = pd.DataFrame({"Klaster": ["K1 (Tertinggi)", "K1 (Tertinggi)", "K2 (Tinggi)"]})
    names = ["K1 (Tertinggi)", "K2 (Tinggi)", "K3 (Sedang)"]
    charts.clusters(group, names)
    html = captured[0]
    assert html.count('class="vc"') == 3
    assert "2 daerah" in html and "0 daerah" in html
    assert "67% dari kelompok" in html


def _rank_rows():
    return pd.DataFrame(
        {
            "ID_Wilayah": ["JT1", "JT2"],
            "KabKota": ["KAB. A", "KOTA <B>"],
            "Tipe": ["Kabupaten", "Kota"],
            "Bakorwil": ["Bakorwil I (Madiun)", "Bakorwil II (Malang)"],
            "Rank_AMPI": [1, 2],
            "Skor_AMPI": [95.5, 80.25],
            "Klaster": ["K1 (Tertinggi)", "K5 (Terendah)"],
            "Klaster_ID": [1, 5],
            "Geser_Peringkat_AMPI": [2, -1],
            "Prioritas_Intervensi": ["Sanitasi, PAUD", "Air_Layak"],
        }
    )


def test_rank_table_rows_focus_and_shift():
    html = ranks.table(_rank_rows(), "JT2")
    assert html.count('class="rt-row') == 2
    assert "is-focus" in html and "top3" in html
    assert "▲ 2" in html and "▼ 1" in html
    assert "Kota &lt;B&gt;" in html and "<B>" not in html
    assert "Air minum layak" in html


def test_rank_table_empty_message():
    html = ranks.table(_rank_rows().iloc[0:0], None)
    assert "Tidak ada daerah" in html


@pytest.mark.parametrize("value, symbol", [(3, "▲ 3"), (-4, "▼ 4"), (0, "–")])
def test_shift_cell_direction(value, symbol):
    assert symbol in ranks.shift_cell(value)
