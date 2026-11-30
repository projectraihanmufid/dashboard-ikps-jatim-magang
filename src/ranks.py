import streamlit as st

from .components import card, h, section
from .config import COLORS, area, bak, fmt, indicator

SHIFT_HINT = (
    "Selisih peringkat setelah penalti antardimensi dibanding skor aritmetik. "
    "Panah naik berarti peringkat membaik."
)


def shift_cell(value):
    if value > 0:
        return f'<span class="rt-shift up" title="{h(SHIFT_HINT)}">▲ {int(value)}</span>'
    if value < 0:
        return f'<span class="rt-shift down" title="{h(SHIFT_HINT)}">▼ {int(-value)}</span>'
    return f'<span class="rt-shift" title="{h(SHIFT_HINT)}">–</span>'


def table(rows, focus_id):
    if rows.empty:
        return '<div class="rank-table"><p class="rt-empty">Tidak ada daerah yang cocok dengan pencarian.</p></div>'
    body = []
    for r in rows.itertuples():
        color = COLORS[int(r.Klaster_ID) - 1]
        chips = "".join(
            f"<u>{h(indicator(i.strip()))}</u>" for i in r.Prioritas_Intervensi.split(",")
        )
        code = r.Klaster.split(" ")[0]
        label = f"{area(r.KabKota)}, peringkat {r.Rank_AMPI}, AMPI {fmt(r.Skor_AMPI)} poin, {r.Klaster}"
        body.append(
            f'<div class="rt-row{" is-focus" if r.ID_Wilayah == focus_id else ""}{" top3" if r.Rank_AMPI <= 3 else ""}" tabindex="0" aria-label="{h(label)}">'
            f'<span class="rt-rank">{int(r.Rank_AMPI)}</span>'
            f'<span class="rt-name"><b>{h(area(r.KabKota))}</b><small>{h(r.Tipe)} · {h(bak(r.Bakorwil))}</small></span>'
            f'<span class="rt-score"><span class="rt-track"><i style="--v:{r.Skor_AMPI:.3f};--c:{color}"></i></span><b>{fmt(r.Skor_AMPI)}</b></span>'
            f'<span class="rt-cl"><em style="--c:{color}">{h(code)}</em></span>'
            f"{shift_cell(r.Geser_Peringkat_AMPI)}"
            f'<span class="rt-pri">{chips}</span></div>'
        )
    head = (
        '<div class="rt-head"><span>#</span><span>Daerah</span><span>Skor AMPI</span>'
        "<span>Klaster</span><span>Geser</span><span>Prioritas intervensi</span></div>"
    )
    return (
        f'<div class="rank-table"><div class="rt-scroll">{head}{"".join(body)}</div></div>'
    )


def ranking(scope):
    with card("ranking"):
        section(
            "Peringkat AMPI",
            "Peringkat baseline dari 38 daerah. Sorot baris untuk membaca skor dan prioritasnya.",
        )
        left, right = st.columns([1.1, 1], gap="small")
        with left:
            view = st.segmented_control(
                "Cakupan peringkat",
                ["Top 10", "Bottom 10", "Semua"],
                default="Top 10",
                required=True,
                key="cakupan_peringkat",
                label_visibility="collapsed",
            )
        with right:
            query = st.text_input(
                "Cari daerah",
                key="cari_peringkat",
                placeholder="Cari kabupaten atau kota",
                label_visibility="collapsed",
            )
        rows = scope.group.sort_values(
            ["Skor_AMPI", "Rank_AMPI", "KabKota"], ascending=[False, True, True]
        )
        query = (query or "").strip()
        if query:
            rows = rows[rows.KabKota.str.contains(query, case=False, regex=False)]
        elif view == "Top 10":
            rows = rows.head(10)
        elif view == "Bottom 10":
            rows = rows.tail(10)
        focus_id = None if scope.focus is None else scope.focus.ID_Wilayah
        st.html(table(rows, focus_id))
