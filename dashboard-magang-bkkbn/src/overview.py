import streamlit as st
from . import charts as ch
from .components import card, context, duo, gcard, hero, notice, ribbon, section
from .config import OCHRE, TEAL, area, fmt


def render(d, s, paths, note=""):
    hero(s, paths)
    context(s)
    if note:
        notice(note)
    if s.group.empty:
        return
    g = s.group
    changed = int(g.Geser_Peringkat_AMPI.ne(0).sum())
    lowest = int(g.Klaster_ID.eq(5).sum())
    ribbon(
        [
            (
                "Median AMPI",
                fmt(g.Skor_AMPI.median()),
                "poin · antarwilayah",
                "score",
                g.Skor_AMPI.median(),
            ),
            ("Rerata penalti", fmt(g.Penalti_AMPI.mean()), "poin · lima dimensi", "penalty"),
            (
                "Peringkat berubah",
                str(changed),
                f"dari {len(g)} daerah",
                "shift",
                100 * changed / len(g),
            ),
            (
                "Klaster terendah",
                str(lowest),
                "daerah di K5",
                "low",
                100 * lowest / len(g),
            ),
        ]
    )
    dim = (
        s.rows(d["Skor_Dimensi"])
        .groupby("Dimensi_IKPS")
        .Skor_Dimensi.mean()
        .sort_values()
    )
    duo(
        gcard(
            "Capaian lima dimensi",
            "Rerata kelompok · poin",
            ch.bars_html(dim.index, dim, "Skor dimensi (poin)", colors=[OCHRE] + [TEAL] * 4),
        ),
        gcard(
            "Sebaran klaster",
            "K1 tertinggi · K5 terendah",
            ch.clusters_html(g, sorted(s.all.Klaster.unique())),
        ),
    )
    top_five = g.sort_values(["Skor_AMPI", "KabKota"], ascending=[False, True]).head(5)
    bottom_five = g.sort_values(["Skor_AMPI", "KabKota"], ascending=[True, True]).head(5)
    duo(
        *[
            gcard(
                label,
                "Skor AMPI kelompok pembanding",
                ch.bars_html(
                    rows.KabKota.map(area),
                    rows.Skor_AMPI,
                    "AMPI (poin)",
                    colors=color,
                    precision=2,
                ),
            )
            for label, color, rows in (
                ("Lima skor tertinggi", TEAL, top_five),
                ("Lima skor terendah", OCHRE, bottom_five),
            )
        ]
    )
    with card("prioritas"):
        section(
            "Indikator yang sering menjadi prioritas",
            "Frekuensi dalam tiga prioritas daerah",
        )
        ch.prior_frequency(s.rows(d["Gap_Prioritas"]), d["Referensi_Indikator"])
