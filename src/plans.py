import streamlit as st

from . import charts
from .charts import ramp, readable_on, tip
from .components import context, duo, gcard, h, section, title
from .config import COLORS, DIMS, SCALE, fmt, indicator
from .ranks import ranking


def cluster_profile(data, scope):
    members = scope.group[["ID_Wilayah", "Klaster"]]
    dim = scope.rows(data["Skor_Dimensi"]).merge(
        members, on="ID_Wilayah", validate="many_to_one"
    )
    scores = dim.pivot_table(
        index="Klaster", columns="Dimensi_IKPS", values="Skor_Dimensi"
    ).reindex(columns=DIMS)
    scores.insert(0, "AMPI", scope.group.groupby("Klaster").Skor_AMPI.median())
    low, high = float(scores.min().min()), float(scores.max().max())
    span = (high - low) or 1.0
    cols = list(scores.columns)
    parts = [f'<div class="matrix" style="--cols:{len(cols)}"><span></span>']
    parts += [f'<span class="mx-h">{h(c)}</span>' for c in cols]
    for r, (name, row) in enumerate(scores.iterrows()):
        code = name.split(" ")[0]
        parts.append(
            f'<span class="mx-r"><i style="background:{COLORS[int(code[1:]) - 1]}"></i>{h(code)}</span>'
        )
        for c, (col, value) in enumerate(row.items()):
            bg = ramp(SCALE, (value - low) / span)
            kind = "Median AMPI" if col == "AMPI" else f"Rerata dimensi {col}"
            parts.append(
                f'<span class="mx" tabindex="0" aria-label="{h(code)} {h(kind)} {fmt(value, 2)} poin" '
                f'style="--bg:{bg};--fg:{readable_on(bg)};--i:{r * len(cols) + c}">{fmt(value, 1)}'
                + tip(name, f"{fmt(value, 2)} poin", [kind])
                + "</span>"
            )
    gradient = ",".join(SCALE)
    parts.append(
        f'</div><div class="mx-key"><span>{fmt(low, 1)}</span>'
        f'<i style="background:linear-gradient(90deg,{gradient})"></i><span>{fmt(high, 1)}</span>'
        "<span>· warna menurut rentang nilai pada tabel ini</span></div>"
    )
    return '<div class="chart">' + "".join(parts) + "</div>"


def roadmap(data, scope):
    phases = data["MasterPlan_Klaster"].sort_values("Klaster")
    visible = set(scope.group.Klaster)
    parts = ['<div class="phase-list roadmap">']
    for phase, frame in phases.groupby("Fase_Intervensi", sort=True):
        name, _, period = phase.partition(" (")
        parts.append(
            f'<article><b>{h(name)}</b><strong>{h(period.rstrip(")"))}</strong>'
        )
        current = frame[frame.Klaster.isin(visible)]
        if current.empty:
            parts.append('<span class="phase-empty">0 daerah dalam filter</span>')
        for r in current.itertuples():
            code = r.Klaster.split(" ")[0]
            color = COLORS[int(code[1:]) - 1]
            priorities = " · ".join(
                indicator(i.strip()) for i in r.Indikator_Prioritas.split(",")
            )
            parts.append(
                f'<div class="phase-cluster"><div><i style="background:{color}"></i>'
                f"<b>{h(code)}</b><span>Target AMPI {fmt(r.Target_Skor_AMPI)}</span></div>"
                f"<p>{h(priorities)}</p></div>"
            )
        parts.append("</article>")
    st.html("".join(parts) + "</div>")


def render(d, s):
    title(
        "Peringkat, klaster & master plan",
        "Skor AMPI, profil kelompok dan fase intervensi.",
    )
    context(s)
    if s.group.empty:
        return
    ranking(s)
    duo(
        gcard(
            "Distribusi klaster",
            "Jumlah daerah dalam filter",
            charts.clusters_html(s.group, sorted(s.all.Klaster.unique())),
        ),
        gcard(
            "Profil klaster",
            "Median AMPI · rerata lima dimensi",
            cluster_profile(d, s),
        ),
    )
    section(
        "Master plan intervensi",
        "Target skor dan indikator prioritas klaster · baseline 2024",
    )
    roadmap(d, s)
