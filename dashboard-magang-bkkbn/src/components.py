from base64 import b64encode
from contextlib import contextmanager
from html import escape
import pandas as pd
import streamlit as st
from .config import COLORS, area, fmt


def h(value):
    return escape(str(value), quote=True)


@contextmanager
def card(name):
    """Kartu bulat berlatar putih yang terangkat saat disorot (kelas st-key-card_* di style.css)."""
    with st.container(key=f"card_{name}"):
        yield


@contextmanager
def panel(name):
    """Kartu yang sama tanpa efek terangkat, untuk panel berisi formulir atau peta."""
    with st.container(key=f"panel_{name}"):
        yield


def title(name, intro, overline="IKPS Jawa Timur · 2024"):
    st.html(
        f'<header class="titleblock"><div class="overline">{h(overline)}</div><h1>{h(name)}</h1><p>{h(intro)}</p></header>'
    )


def hero(scope, paths):
    regions = []
    if paths:
        ids = set(scope.group.ID_Wilayah)
        for r in scope.all.itertuples():
            color = COLORS[r.Klaster_ID - 1] if r.ID_Wilayah in ids else "#6C7E80"
            regions.append(
                f'<path d="{paths[r.ID_Wilayah]}" fill="{color}" stroke="#d7e4dd" stroke-width=".5" fill-rule="evenodd"/>'
            )
    scale = "".join(f'<i style="background:{c}"></i>' for c in COLORS)
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 185 405 206">'
        + "".join(regions)
        + "</svg>"
    )
    image = b64encode(svg.encode()).decode()
    art = (
        f'<div class="hero-art"><img src="data:image/svg+xml;base64,{image}" alt="Klaster AMPI di daratan utama Jawa Timur dan Madura"><div class="hero-scale">Klaster K1 {scale} K5</div></div>'
        if regions
        else '<div class="hero-art"><span class="hero-tag">5 dimensi IKPS · 9 indikator</span></div>'
    )
    facts = "".join(
        f"<li><b>{n}</b><span>{t}</span></li>"
        for n, t in [("38", "kabupaten & kota"), ("5", "dimensi IKPS"), ("9", "indikator")]
    )
    st.html(
        '<header class="hero"><div class="hero-copy"><div class="hero-tag">Ringkasan eksekutif &nbsp; / &nbsp; 2024</div>'
        "<h1>Capaian IKPS<br>Jawa Timur</h1><p>Pemantauan lima dimensi dan prioritas intervensi stunting di 38 kabupaten dan kota.</p>"
        f'<ul class="hero-facts">{facts}</ul></div>'
        + art
        + "</header>"
    )


def section_html(name, detail=""):
    return (
        f'<div class="sectionhead"><h2>{h(name)}</h2>'
        + (f"<p>{h(detail)}</p>" if detail else "")
        + "</div>"
    )


def section(name, detail=""):
    st.html(section_html(name, detail))


def gcard(name, detail, body):
    """Kartu HTML murni: tampilannya sama dengan card(), tetapi bisa ditaruh berpasangan di dalam `duo`."""
    return f'<section class="gcard">{section_html(name, detail)}<div class="gbody">{body}</div></section>'


def duo(left, right, ratio="1fr 1fr"):
    """Dua kartu HTML dalam satu baris grid: tingginya selalu sama dan tepi kolomnya selalu lurus."""
    st.html(f'<div class="duo" style="--cols:{h(ratio)}">{left}{right}</div>')


def ribbon(items):
    """Kartu angka kunci. Butir: (label, nilai, satuan[, ikon[, kemajuan 0–100]])."""
    cells = []
    for item in items:
        label, value, unit = item[:3]
        icon = item[3] if len(item) > 3 else "score"
        progress = item[4] if len(item) > 4 else None
        bar = (
            f'<div class="kpi-bar" aria-hidden="true"><i style="width:{max(0, min(100, progress)):.1f}%"></i></div>'
            if progress is not None
            else ""
        )
        cells.append(
            f'<div class="kpi" data-icon="{h(icon)}"><div class="kpi-top"><span class="kpi-ico ico-{h(icon)}" aria-hidden="true"></span>'
            f'<span class="kpi-label">{h(label)}</span></div><strong>{h(value)}</strong><small>{h(unit)}</small>{bar}</div>'
        )
    st.html(f'<div class="scoreline n{len(items)}">' + "".join(cells) + "</div>")


def notice(text, tone="info"):
    st.html(f'<div class="notice {h(tone)}"><span class="notice-dot"></span><p>{h(text)}</p></div>')


def context(s, profile_visible=False):
    chips = [
        f'<span class="chip">Kelompok pembanding <b>{h(s.label)}</b></span>',
        f'<span class="chip soft">{len(s.group)} dari 38 daerah</span>',
    ]
    if s.focus is not None:
        f = s.focus
        outside = f.ID_Wilayah not in set(s.group.ID_Wilayah)
        if profile_visible:
            if outside:
                chips.append('<span class="chip warn">Fokus di luar kelompok</span>')
        else:
            suffix = " · di luar kelompok" if outside else ""
            chips.append(
                f'<span class="chip focus">{h(area(f.KabKota))}{suffix} <b>AMPI {fmt(f.Skor_AMPI)}</b></span>'
            )
        if not s.group.empty:
            chips.append(
                f'<span class="chip soft">Median kelompok <b>{fmt(s.group.Skor_AMPI.median())}</b></span>'
            )
        chips.append(
            f'<span class="chip soft">Median 38 daerah <b>{fmt(s.all.Skor_AMPI.median())}</b></span>'
        )
    st.html('<div class="scope-line">' + "".join(chips) + "</div>")
    if s.group.empty:
        st.info(
            "Tidak ada wilayah dalam kombinasi filter ini. Ubah salah satu filter untuk mengisi kelompok pembanding."
        )


def map_table(rows, metric):
    out = rows.loc[:, ["KabKota", "Nilai"]].copy()
    out["KabKota"] = out.KabKota.map(area)
    pattern = "%.0f" if pd.api.types.is_integer_dtype(out.Nilai) else "%.2f"
    st.dataframe(
        out,
        hide_index=True,
        width="stretch",
        height=240,
        column_config={
            "KabKota": st.column_config.TextColumn("Kabupaten/kota"),
            "Nilai": st.column_config.NumberColumn(f"{metric} (poin)", format=pattern),
        },
        alt="Tabel data penelitian",
    )
