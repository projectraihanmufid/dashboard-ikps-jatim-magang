import math

import streamlit as st

from .components import card, context, map_table, panel, ribbon, section, title
from .config import DIMS, MAP_RAMP, ROOT, area, fmt, indicator
from .filters import select_filter
from .profiles import indicator_profile
from .scales import classes

assets = ROOT / "assets"
map_widget = st.components.v2.component(
    "ikps_atlas",
    html=(assets / "map.html").read_text(encoding="utf-8"),
    css=(assets / "map.css").read_text(encoding="utf-8"),
    js=(assets / "map.js").read_text(encoding="utf-8"),
)


def set_focus(names):
    ident = st.session_state.get("atlas", {}).get("picked")
    if ident in names:
        select_filter("fokus", names[ident])


def metric_values(data, scope):
    """Slicer metrik: keluarga (AMPI, dimensi, indikator) lalu pilihan spesifiknya."""
    family = st.segmented_control(
        "Metrik peta",
        ["AMPI", "Dimensi", "Indikator"],
        default="AMPI",
        required=True,
        key="jenis_peta",
    )
    if family == "Dimensi":
        metric = st.selectbox("Dimensi IKPS", DIMS, key="peta_dimensi")
        scores = data["Skor_Dimensi"]
        return (
            metric,
            scores.loc[scores.Dimensi_IKPS.eq(metric)]
            .set_index("ID_Wilayah")
            .Skor_Dimensi,
            f"dim-{metric}",
        )
    if family == "Indikator":
        ref = data["Referensi_Indikator"]
        metric = st.selectbox(
            "Indikator",
            ref.Indikator.tolist(),
            format_func=indicator,
            key="peta_indikator",
        )
        scores = data["Capaian_Indikator"]
        return (
            indicator(metric),
            scores.loc[scores.Indikator.eq(metric)]
            .set_index("ID_Wilayah")
            .Skor_Normalisasi,
            f"ind-{metric}",
        )
    return "Skor AMPI", scope.all.set_index("ID_Wilayah").Skor_AMPI, "ampi"


def score_range(values, key):
    """Slicer rentang skor. Daerah di luar rentang diredupkan seperti daerah di luar filter."""
    lo = math.floor(float(values.min()) * 2) / 2
    hi = math.ceil(float(values.max()) * 2) / 2
    if hi - lo < 1:
        return lo, hi
    return st.slider(
        "Rentang skor yang ditampilkan",
        min_value=lo,
        max_value=hi,
        value=(lo, hi),
        step=0.5,
        key=f"rentang_{key}",
    )


def atlas(scope, paths, name, values, key, span):
    ids = set(scope.group.ID_Wilayah)
    focus = scope.focus.ID_Wilayah if scope.focus is not None else None
    cuts, colors, labels = classes(values)
    ranks = values.rank(ascending=False, method="min")
    lo, hi = span
    rows = []
    for r in scope.all.itertuples():
        value = values.at[r.ID_Wilayah]
        missing = value is None or value != value
        in_range = (not missing) and lo <= value <= hi
        active = r.ID_Wilayah in ids and in_range
        priorities = ", ".join(
            indicator(i.strip()) for i in r.Prioritas_Intervensi.split(",")
        )
        rows.append(
            dict(
                id=r.ID_Wilayah,
                path=paths[r.ID_Wilayah],
                name=area(r.KabKota),
                value=None if missing else round(float(value), 4),
                metric=f"{name}: {fmt(value)} poin",
                rank=(
                    ""
                    if missing
                    else f"Peringkat {int(ranks.at[r.ID_Wilayah])} dari {len(values)} pada metrik ini"
                ),
                detail=(
                    r.Klaster
                    if name == "Skor AMPI"
                    else f"AMPI {fmt(r.Skor_AMPI)} poin · {r.Klaster}"
                ),
                priority="Prioritas: " + priorities,
                active=bool(active),
                focus=r.ID_Wilayah == focus,
            )
        )
    names = scope.all.set_index("ID_Wilayah").KabKota.to_dict()
    map_widget(
        key="atlas",
        data={
            "rows": sorted(rows, key=lambda r: r["focus"]),
            "title": f"{name} (poin)",
            "key": key,
            "scale": dict(
                vmin=round(float(values.min()), 4),
                vmax=round(float(values.max()), 4),
                cuts=cuts,
                colors=colors,
                labels=labels,
                ramp=MAP_RAMP,
            ),
        },
        on_picked_change=lambda: set_focus(names),
    )


def render(d, s, paths, geo_error):
    title(
        "Peta sebaran & profil daerah",
        "Pilih skor, putar ke tampilan 3D, lalu klik daerah untuk melihat profilnya.",
    )
    context(s, profile_visible=True)
    left, right = st.columns([1.25, 1], gap="small")
    with left:
        with panel("peta"):
            section("Atlas skor", "Slicer metrik · tampilan 2D/3D · gaya warna")
            name, values, key = metric_values(d, s)
            span = score_range(values, key)
            if paths:
                atlas(s, paths, name, values, key, span)
            else:
                st.warning("Peta belum dapat ditampilkan. " + geo_error)
                fallback = s.group[["KabKota", "ID_Wilayah"]].copy()
                fallback["Nilai"] = fallback.ID_Wilayah.map(values)
                map_table(fallback.sort_values("Nilai", ascending=False), name)
    with right:
        with card("fokus"):
            if s.focus is not None:
                r = s.focus
                section(area(r.KabKota))
                numbers = [
                    ("AMPI", fmt(r.Skor_AMPI), "poin", "score"),
                    ("Peringkat", str(r.Rank_AMPI), "dari 38 daerah", "rank"),
                    ("Klaster", f"K{r.Klaster_ID}", r.Klaster.split("(", 1)[-1].rstrip(")"), "cluster"),
                ]
            else:  # tanpa daerah terpilih: ringkasan kelompok, supaya kolom kanan tetap seimbang dengan peta
                g = s.group
                common = g.Klaster.value_counts()
                section("Ringkasan kelompok", "Klik daerah pada peta untuk melihat profilnya.")
                numbers = [
                    ("Median AMPI", fmt(g.Skor_AMPI.median()), "poin", "score"),
                    ("Daerah", str(len(g)), "dari 38 daerah", "users"),
                    (
                        "Klaster terbanyak",
                        common.index[0].split(" ")[0] if len(common) else "—",
                        f"{int(common.iloc[0])} daerah" if len(common) else "tanpa daerah",
                        "cluster",
                    ),
                ]
            with st.container(key="profil_angka"):
                ribbon(numbers)
        with card("profil"):
            indicator_profile(d, s)
