"""Chart HTML/CSS: batang membulat, animasi tumbuh, dan tooltip saat disorot.

Dibuat tanpa pustaka grafik supaya sudut membulat, efek sorot, dan tooltip dapat dikendalikan
penuh dan tetap terbaca oleh pembaca layar (setiap batang memuat label teks dan nilainya).
Gaya ada di assets/style.css.
"""

import streamlit as st

from .components import h
from .config import COLORS, RED, TEAL, fmt, indicator


def mix(a, b, t):
    pa, pb = [int(a[i : i + 2], 16) for i in (1, 3, 5)], [int(b[i : i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(pa, pb))


def ramp(stops, t):
    """Warna pada posisi t (0–1) di sepanjang daftar warna heksadesimal."""
    t = min(1.0, max(0.0, t)) * (len(stops) - 1)
    i = min(len(stops) - 2, int(t))
    return mix(stops[i], stops[i + 1], t - i)


def readable_on(color):
    """Warna teks (putih atau tinta) yang kontras di atas latar `color`."""
    r, g, b = [int(color[i : i + 2], 16) for i in (1, 3, 5)]
    return "#ffffff" if (0.299 * r + 0.587 * g + 0.114 * b) < 150 else "#1f3447"


def tip(title, headline, lines=()):
    small = "".join(f"<small>{h(t)}</small>" for t in lines)
    return f'<span class="tip" role="tooltip"><b>{h(title)}</b><span>{h(headline)}</span>{small}</span>'


def hbars_html(items, limit=100.0, note=""):
    """Batang horizontal. Butir: dict(label, value, color, text, lines)."""
    rows = []
    for i, it in enumerate(items):
        value = max(0.0, min(float(it["value"]), float(limit)))
        text = it.get("text") or fmt(it["value"], 1)
        rows.append(
            f'<div class="hb" role="listitem" tabindex="0" aria-label="{h(it["label"])}: {h(text)}" '
            f'style="--v:{value:.4f};--max:{float(limit):.4f};--c:{h(it["color"])};--i:{i}">'
            f'<span class="hb-label">{h(it["label"])}</span>'
            f'<span class="hb-track"><i class="hb-bar"></i>{tip(it["label"], text, it.get("lines", ()))}</span>'
            f'<strong class="hb-val">{h(it.get("short") or text)}</strong></div>'
        )
    footer = f'<p class="chart-note">{h(note)}</p>' if note else ""
    return f'<div class="chart"><div class="hbars" role="list">{"".join(rows)}</div>{footer}</div>'


def hbars(items, limit=100.0, note=""):
    st.html(hbars_html(items, limit, note))


def bars_html(labels, values, axis, *, colors=TEAL, limit=100.0, precision=1, note=None):
    labels, values = list(labels), list(values)
    colors = colors if isinstance(colors, list) else [colors] * len(values)
    return hbars_html(
        [
            dict(
                label=lab,
                value=val,
                color=col,
                text=f"{axis}: {fmt(val, precision)}",
                short=fmt(val, precision),
            )
            for lab, val, col in zip(labels, values, colors)
        ],
        limit=limit,
        note=f"Skala 0–{fmt(limit, 0)}" if note is None else note,
    )


def bars(labels, values, axis, **options):
    st.html(bars_html(labels, values, axis, **options))


def clusters_html(group, all_clusters):
    counts = group.Klaster.value_counts().reindex(all_clusters, fill_value=0)
    top = max(int(counts.max()), 1)
    total = max(int(counts.sum()), 1)
    cells = []
    for i, (name, n) in enumerate(counts.items()):
        code, _, rest = name.partition(" ")
        share = 100 * n / total
        cells.append(
            f'<div class="vc" role="listitem" tabindex="0" aria-label="{h(name)}: {int(n)} daerah" '
            f'style="--v:{int(n)};--max:{top};--c:{COLORS[i % len(COLORS)]};--i:{i}">'
            f'<div class="vc-plot"><i class="vc-gap"></i><span class="vc-val">{int(n)}</span><i class="vc-bar"></i></div>'
            f'<span class="vc-label">{h(code)}</span><span class="vc-sub">{h(rest.strip("()"))}</span>'
            + tip(name, f"{int(n)} daerah", [f"{fmt(share, 0)}% dari kelompok"])
            + "</div>"
        )
    return (
        f'<div class="chart"><div class="vcols" role="list" style="--n:{len(cells)}">{"".join(cells)}</div>'
        '<p class="chart-note">Jumlah daerah pada setiap klaster AMPI</p></div>'
    )


def clusters(group, all_clusters):
    st.html(clusters_html(group, all_clusters))


def prior_frequency_html(gaps, ref):
    freq = (
        gaps.groupby("Indikator")
        .Flag_Top3.sum()
        .reindex(ref.Indikator, fill_value=0)
        .sort_values(ascending=False, kind="stable")
    )
    top = max(int(freq.max()), 1)
    return bars_html(
        [indicator(i) for i in freq.index],
        freq,
        "Jumlah daerah",
        precision=0,
        colors=[RED if v == freq.max() and v else "#78A69A" for v in freq],
        limit=top,
        note="Banyaknya daerah yang menempatkan indikator ini dalam tiga prioritas teratas",
    )


def prior_frequency(gaps, ref):
    st.html(prior_frequency_html(gaps, ref))
