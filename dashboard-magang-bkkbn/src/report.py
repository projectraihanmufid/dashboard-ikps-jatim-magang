"""Laporan PDF: ringkasan dashboard sesuai filter yang sedang aktif.

Dibuat dengan ReportLab (Python murni, tanpa layanan eksternal). Memakai font bawaan PDF
(Helvetica dan Times), sehingga semua teks dibersihkan ke aksara Latin-1 lewat `safe`.
Warna, kelas peta, dan rumus ringkasan sama dengan yang tampil di dashboard.
"""

import io
import re
from datetime import datetime, timedelta, timezone
from math import ceil
from xml.sax.saxutils import escape

import pandas as pd
from reportlab.graphics.shapes import Circle, Drawing, Path, Rect, String
from reportlab.lib import colors as rl
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    KeepTogether,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from .charts import ramp, readable_on
from .config import COLORS, DIMS, NAVY, OCHRE, SCALE, TEAL, TITLE, area, fmt, indicator
from .scales import class_index, classes

PAGE_W, PAGE_H = A4
MARGIN = 36
W = PAGE_W - 2 * MARGIN
GAP = 12
INK, MUTED, LINE, TRACK = "#23364D", "#5E7280", "#D9DDD5", "#E7EAE2"
INACTIVE = "#D3D9D2"
SOFT = "#F5F5EE"
GOOD, BAD = "#2B7A5B", "#AF5544"
WIB = timezone(timedelta(hours=7))
MONTHS = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]  # fmt: skip
# Kotak peta daratan utama (satuan koordinat path SVG pada src/geo.py), sama dengan tampilan awal peta.
MAP_BOX = (0.0, 185.0, 397.0, 389.0)

REPLACE = {
    "≥": ">=", "≤": "<=", "→": "->", "−": "-", "▲": "+", "▼": "-", "…": "...",
    " ": " ",
}  # fmt: skip


def safe(text):
    """Teks aman untuk font bawaan PDF (aksara Latin-1)."""
    text = "" if text is None else str(text)
    for src, dst in REPLACE.items():
        text = text.replace(src, dst)
    return text.encode("cp1252", "replace").decode("cp1252")


def esc(text):
    return escape(safe(text))


def hexc(value):
    return rl.HexColor(value)


def fit(text, font, size, width):
    """Pangkas teks dengan '...' bila lebih lebar dari `width`."""
    text = safe(text)
    if stringWidth(text, font, size) <= width:
        return text
    while text and stringWidth(text + "...", font, size) > width:
        text = text[:-1]
    return text.rstrip() + "..."


def stamp(moment=None):
    moment = moment or datetime.now(WIB)
    return f"{moment.day} {MONTHS[moment.month - 1]} {moment.year}, {moment:%H.%M} WIB"


# ---------- gaya paragraf ----------


def style(name, **kw):
    base = dict(fontName="Helvetica", fontSize=8.5, leading=11, textColor=hexc(INK))
    base.update(kw)
    return ParagraphStyle(name, **base)


BODY = style("body")
SMALL = style("small", fontSize=7.5, leading=10, textColor=hexc(MUTED))
H2 = style("h2", fontName="Times-Roman", fontSize=16, leading=19, spaceBefore=4, spaceAfter=1)
SUB = style("sub", fontSize=8, leading=10.5, textColor=hexc(MUTED), spaceAfter=6)
CELL = style("cell", fontSize=8, leading=10)
CELL_B = style("cellb", fontName="Helvetica-Bold", fontSize=8, leading=10)
CELL_S = style("cells", fontSize=7.3, leading=9.2, textColor=hexc(MUTED))
HEAD = style("head", fontName="Helvetica-Bold", fontSize=6.8, leading=8, textColor=hexc(MUTED))


def heading(text, sub=""):
    items = [Paragraph(esc(text), H2)]
    if sub:
        items.append(Paragraph(esc(sub), SUB))
    return items


# ---------- elemen gambar ----------


def card_bg(d, w, h, fill="#FFFFFF"):
    d.add(
        Rect(0.5, 0.5, w - 1, h - 1, rx=11, ry=11, fillColor=hexc(fill), strokeColor=hexc(LINE), strokeWidth=0.8)
    )


def card_title(d, w, h, title, sub=""):
    d.add(String(14, h - 24, safe(title), fontName="Times-Roman", fontSize=13.5, fillColor=hexc(INK)))
    if sub:
        d.add(String(14, h - 36, fit(sub, "Helvetica", 7.4, w - 28), fontName="Helvetica", fontSize=7.4, fillColor=hexc(MUTED)))


def pill(d, x, y, w, h, fill, opacity=1.0):
    r = min(h / 2, w / 2)
    shape = Rect(x, y, max(w, 0.1), h, rx=r, ry=r, fillColor=hexc(fill), strokeColor=None, strokeWidth=0)
    shape.fillOpacity = opacity
    d.add(shape)


def hero(width, scope, user_note=""):
    h = 92
    d = Drawing(width, h)
    d.add(Rect(0, 0, width, h, rx=14, ry=14, fillColor=hexc(NAVY), strokeColor=None, strokeWidth=0))
    d.add(String(22, h - 26, "IKPS JAWA TIMUR  /  2024", fontName="Helvetica-Bold", fontSize=7.2, fillColor=hexc("#8FD0C6"), charSpace=1.1))
    d.add(String(22, h - 52, "Laporan capaian IKPS", fontName="Times-Roman", fontSize=25, fillColor=rl.white))
    group = f"{len(scope.group)} dari {len(scope.all)} daerah"
    line = f"Kelompok pembanding: {scope.label}  ·  {group}"
    d.add(String(22, h - 70, fit(line, "Helvetica", 8.5, width - 200), fontName="Helvetica", fontSize=8.5, fillColor=hexc("#C9D6DC")))
    d.add(String(22, h - 83, "Dibuat " + stamp() + (f"  ·  {user_note}" if user_note else ""), fontName="Helvetica", fontSize=7.3, fillColor=hexc("#9DB1BC")))
    # skala klaster K1..K5 di kanan atas, seperti pada tampilan hero dashboard
    x = width - 22
    d.add(String(x, h - 26, "K5", fontName="Helvetica-Bold", fontSize=6.8, fillColor=hexc("#9DB1BC"), textAnchor="end"))
    x -= 17
    for color in reversed(COLORS):
        d.add(Circle(x, h - 24, 4.2, fillColor=hexc(color), strokeColor=None, strokeWidth=0))
        x -= 12
    d.add(String(x + 4, h - 26, "K1", fontName="Helvetica-Bold", fontSize=6.8, fillColor=hexc("#9DB1BC"), textAnchor="end"))
    return d


def kpi_row(width, items):
    """Kartu ringkasan: (label, nilai, keterangan, persen atau None)."""
    n = len(items)
    gap = 10
    cw = (width - gap * (n - 1)) / n
    h = 80
    d = Drawing(width, h)
    for i, (label, value, unit, pct) in enumerate(items):
        x = i * (cw + gap)
        d.add(Rect(x + 0.5, 0.5, cw - 1, h - 1, rx=11, ry=11, fillColor=rl.white, strokeColor=hexc(LINE), strokeWidth=0.8))
        d.add(String(x + 13, h - 18, safe(label).upper(), fontName="Helvetica-Bold", fontSize=6.4, fillColor=hexc(MUTED), charSpace=0.5))
        d.add(String(x + 13, h - 48, safe(value), fontName="Times-Roman", fontSize=23, fillColor=hexc(INK)))
        d.add(String(x + 13, 11, fit(unit, "Helvetica", 7, cw - 26), fontName="Helvetica", fontSize=7, fillColor=hexc(MUTED)))
        if pct is not None:
            pill(d, x + 13, 24, cw - 26, 3.6, TRACK)
            pill(d, x + 13, 24, (cw - 26) * max(0.02, min(pct, 100)) / 100, 3.6, TEAL)
    return d


def bar_card(width, title, sub, items, limit=100.0, label_w=104, row=19, note=""):
    """Kartu batang horizontal membulat. Butir: (label, nilai, warna, teks nilai)."""
    h = 46 + row * len(items) + (22 if note else 8)
    d = Drawing(width, h)
    card_bg(d, width, h)
    card_title(d, width, h, title, sub)
    track_x, val_w = 14 + label_w, 40
    track_w = width - track_x - val_w - 14
    for i, (label, value, color, text) in enumerate(items):
        y = h - 52 - row * i - 10
        d.add(String(14, y + 1.5, fit(label, "Helvetica", 8, label_w - 8), fontName="Helvetica", fontSize=8, fillColor=hexc(INK)))
        pill(d, track_x, y, track_w, 7.5, TRACK)
        pill(d, track_x, y, track_w * max(0.0, min(float(value), limit)) / limit if limit else 0, 7.5, color)
        d.add(String(width - 14, y + 1.5, safe(text), fontName="Helvetica-Bold", fontSize=8.2, fillColor=hexc(INK), textAnchor="end"))
    if note:
        d.add(String(14, 9, fit(note, "Helvetica", 6.8, width - 28), fontName="Helvetica", fontSize=6.8, fillColor=hexc(MUTED)))
    return d


def cluster_card(width, group, all_clusters, height=168):
    counts = group.Klaster.value_counts().reindex(all_clusters, fill_value=0)
    top = max(int(counts.max()), 1)
    total = max(int(counts.sum()), 1)
    d = Drawing(width, height)
    card_bg(d, width, height)
    card_title(d, width, height, "Sebaran klaster", "K1 tertinggi · K5 terendah")
    n = len(counts)
    slot = (width - 28) / n
    bw = min(34, slot - 12)
    base, room = 46, height - 46 - 62
    for i, (name, count) in enumerate(counts.items()):
        code, _, rest = str(name).partition(" ")
        cx = 14 + slot * i + slot / 2
        bh = max(6.0, room * int(count) / top) if count else 3.0
        d.add(Rect(cx - bw / 2, base, bw, bh, rx=min(8, bw / 2.5, bh / 2), ry=min(8, bw / 2.5, bh / 2), fillColor=hexc(COLORS[i % len(COLORS)]), strokeColor=None, strokeWidth=0))
        d.add(String(cx, base + bh + 5, str(int(count)), fontName="Times-Roman", fontSize=12.5, fillColor=hexc(INK), textAnchor="middle"))
        d.add(String(cx, base - 12, safe(code), fontName="Helvetica-Bold", fontSize=8, fillColor=hexc(INK), textAnchor="middle"))
        d.add(String(cx, base - 22, fit(rest.strip("()"), "Helvetica", 6.6, slot - 2), fontName="Helvetica", fontSize=6.6, fillColor=hexc(MUTED), textAnchor="middle"))
    d.add(String(14, 9, f"{total} daerah pada kelompok pembanding", fontName="Helvetica", fontSize=6.8, fillColor=hexc(MUTED)))
    return d


# ---------- peta statis ----------


def parse_rings(path):
    rings = []
    for chunk in path.split("M")[1:]:
        pts = []
        for pair in chunk.replace("Z", "").split():
            x, _, y = pair.partition(",")
            pts.append((float(x), float(y)))
        if len(pts) >= 3:
            rings.append(pts)
    return rings


def thin(points, step=0.45):
    """Buang titik yang terlalu rapat; cukup untuk gambar sekecil halaman PDF."""
    kept = [points[0]]
    for x, y in points[1:-1]:
        if abs(x - kept[-1][0]) >= step or abs(y - kept[-1][1]) >= step:
            kept.append((x, y))
    kept.append(points[-1])
    return kept


def map_card(width, height, paths, scope):
    d = Drawing(width, height)
    card_bg(d, width, height)
    card_title(d, width, height, "Peta skor AMPI", "Warna menurut kelas kuantil · daerah di luar filter diredupkan")
    values = scope.all.set_index("ID_Wilayah").Skor_AMPI
    cuts, palette, labels = classes(values)
    active = set(scope.group.ID_Wilayah)
    focus = None if scope.focus is None else scope.focus.ID_Wilayah

    x0, y0, x1, y1 = MAP_BOX
    legend_h = 34
    area_w, area_h = width - 28, height - 46 - legend_h - 6
    scale = min(area_w / (x1 - x0), area_h / (y1 - y0))
    ox = 14 + (area_w - (x1 - x0) * scale) / 2
    oy = legend_h + 6 + (area_h - (y1 - y0) * scale) / 2

    def project(x, y):
        return ox + (x - x0) * scale, oy + (y1 - y) * scale  # sumbu y SVG menghadap ke bawah

    def region_shape(ident, fill, stroke, stroke_w):
        shape = Path(fillColor=hexc(fill), strokeColor=hexc(stroke), strokeWidth=stroke_w, strokeLineJoin=1)
        drawn = False
        for ring in parse_rings(paths[ident]):
            cx = sum(p[0] for p in ring) / len(ring)
            cy = sum(p[1] for p in ring) / len(ring)
            if not (x0 - 12 <= cx <= x1 + 12 and y0 - 12 <= cy <= y1 + 12):
                continue  # pulau kecil di luar kotak peta awal
            pts = [project(x, y) for x, y in thin(ring)]
            shape.moveTo(*pts[0])
            for p in pts[1:]:
                shape.lineTo(*p)
            shape.closePath()
            drawn = True
        return shape if drawn else None

    order = sorted(scope.all.itertuples(), key=lambda r: (r.ID_Wilayah == focus, r.ID_Wilayah in active))
    for r in order:
        if r.ID_Wilayah not in paths:
            continue
        value = values.at[r.ID_Wilayah]
        fill = palette[class_index(value, cuts)] if r.ID_Wilayah in active and value == value else INACTIVE
        shape = region_shape(r.ID_Wilayah, fill, "#FFFFFF", 0.35)
        if shape is not None:
            d.add(shape)
    if focus in paths:
        outline = region_shape(focus, "#FFFFFF", INK, 1.5)
        if outline is not None:
            outline.fillOpacity = 0.0
            d.add(outline)

    # legenda kelas, dua baris
    per_row = 3
    col_w = (width - 28) / per_row
    for i, (color, label) in enumerate(zip(palette, labels)):
        cx = 14 + (i % per_row) * col_w
        cy = legend_h - 12 - (i // per_row) * 13 + 6
        d.add(Circle(cx + 4, cy + 2.5, 3.6, fillColor=hexc(color), strokeColor=None, strokeWidth=0))
        d.add(String(cx + 12, cy, safe(label), fontName="Helvetica", fontSize=7.2, fillColor=hexc(INK)))
    return d


# ---------- indikator ----------


def indicator_card(width, data, scope):
    obs = data["Capaian_Indikator"]
    if scope.focus is None:
        obs = scope.rows(obs)
        sub = f"Rerata kelompok · {len(scope.group)} daerah"
    else:
        obs = obs.loc[obs.ID_Wilayah.eq(scope.focus.ID_Wilayah)]
        sub = area(scope.focus.KabKota)
    if obs.empty:
        return None
    agg = obs.groupby("Kode_Indikator").agg(actual=("Nilai_Analisis", "mean"))
    items = data["Referensi_Indikator"].join(agg, on="Kode_Indikator", validate="one_to_one")
    ceiling = max(100, ceil(items.actual.max() / 25) * 25)
    rows = [(dim, items[items.Dimensi_IKPS.eq(dim)]) for dim in DIMS]
    n_rows = sum(len(frame) for _, frame in rows)
    row_h, dim_h = 17, 16
    h = 60 + n_rows * row_h + len(rows) * dim_h + 14
    d = Drawing(width, h)
    card_bg(d, width, h)
    card_title(d, width, h, "Capaian indikator terhadap target", sub)
    label_w, tx = 130, 14 + 130
    track_w = width - tx - 96
    y = h - 58
    d.add(String(width - 14, y + 2, "TARGET", fontName="Helvetica-Bold", fontSize=6.2, fillColor=hexc(MUTED), textAnchor="end", charSpace=0.4))
    d.add(String(width - 58, y + 2, "CAPAIAN", fontName="Helvetica-Bold", fontSize=6.2, fillColor=hexc(MUTED), textAnchor="end", charSpace=0.4))
    d.add(String(tx, y + 2, f"SKALA 0-{ceiling}%", fontName="Helvetica-Bold", fontSize=6.2, fillColor=hexc(MUTED), charSpace=0.4))
    y -= 8
    for dim, frame in rows:
        y -= dim_h
        d.add(String(14, y + 4, safe(dim), fontName="Helvetica-Bold", fontSize=7.6, fillColor=hexc(TEAL)))
        for r in frame.itertuples():
            y -= row_h
            ratio = 0 if pd.isna(r.actual) else float(r.actual) / ceiling
            d.add(String(14 + 6, y + 3, fit(indicator(r.Indikator), "Helvetica", 8, label_w - 10), fontName="Helvetica", fontSize=8, fillColor=hexc(INK)))
            pill(d, tx, y + 1, track_w, 7.5, TRACK)
            pill(d, tx, y + 1, track_w * max(0.0, min(ratio, 1.0)), 7.5, "#5E9E94")
            mark = tx + track_w * float(r.Target) / ceiling
            d.add(Rect(mark - 0.9, y - 1.5, 1.8, 12.5, rx=0.9, ry=0.9, fillColor=hexc(INK), strokeColor=None, strokeWidth=0))
            d.add(String(width - 58, y + 2.5, "-" if pd.isna(r.actual) else fmt(r.actual) + "%", fontName="Helvetica-Bold", fontSize=8, fillColor=hexc(INK), textAnchor="end"))
            d.add(String(width - 14, y + 2.5, fmt(r.Target, 0) + "%", fontName="Helvetica", fontSize=8, fillColor=hexc(MUTED), textAnchor="end"))
    return d


# ---------- tabel ----------


def mini_bar(width, value, color, text, h=14):
    d = Drawing(width, h)
    bar_w = width - 34
    pill(d, 0, h / 2 - 3, bar_w, 6, TRACK)
    pill(d, 0, h / 2 - 3, bar_w * max(0.0, min(float(value), 100.0)) / 100, 6, color)
    d.add(String(width - 1, h / 2 - 3, safe(text), fontName="Helvetica-Bold", fontSize=8, fillColor=hexc(INK), textAnchor="end"))
    return d


def badge(code, color, w=26, h=13):
    d = Drawing(w, h)
    d.add(Rect(0, 0.5, w, h - 1, rx=(h - 1) / 2, ry=(h - 1) / 2, fillColor=hexc(color), strokeColor=None, strokeWidth=0))
    d.add(String(w / 2, 3.6, safe(code), fontName="Helvetica-Bold", fontSize=7, fillColor=hexc(readable_on(color)), textAnchor="middle"))
    return d


def shift_text(value):
    value = int(value)
    if value > 0:
        return Paragraph(f'<font color="{GOOD}"><b>+{value}</b></font>', CELL)
    if value < 0:
        return Paragraph(f'<font color="{BAD}"><b>-{-value}</b></font>', CELL)
    return Paragraph(f'<font color="{MUTED}">-</font>', CELL)


def ranking_table(scope):
    rows = scope.group.sort_values(["Skor_AMPI", "Rank_AMPI", "KabKota"], ascending=[False, True, True])
    focus = None if scope.focus is None else scope.focus.ID_Wilayah
    widths = [24, 112, 116, 46, 42, W - 24 - 112 - 116 - 46 - 42]
    table = [
        [Paragraph(t, HEAD) for t in ("#", "DAERAH", "SKOR AMPI", "KLASTER", "GESER", "PRIORITAS INTERVENSI")]
    ]
    marks = []
    for i, r in enumerate(rows.itertuples(), start=1):
        color = COLORS[int(r.Klaster_ID) - 1]
        code = r.Klaster.split(" ")[0]
        chips = " · ".join(indicator(x.strip()) for x in r.Prioritas_Intervensi.split(","))
        table.append(
            [
                Paragraph(f"<b>{int(r.Rank_AMPI)}</b>", CELL),
                Paragraph(f"<b>{esc(area(r.KabKota))}</b>", CELL),
                mini_bar(112, r.Skor_AMPI, color, fmt(r.Skor_AMPI)),
                badge(code, color),
                shift_text(r.Geser_Peringkat_AMPI),
                Paragraph(esc(chips), CELL_S),
            ]
        )
        if r.ID_Wilayah == focus:
            marks.append(("BACKGROUND", (0, i), (-1, i), hexc("#E3F0EC")))
    t = Table(table, colWidths=widths, repeatRows=1, rowHeights=[18] + [17.4] * (len(table) - 1))
    t.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BACKGROUND", (0, 0), (-1, 0), hexc("#F0F1EA")),
                ("LINEBELOW", (0, 0), (-1, 0), 0.6, hexc(LINE)),
                ("LINEBELOW", (0, 1), (-1, -1), 0.4, hexc(TRACK)),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 1.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
                ("BOX", (0, 0), (-1, -1), 0.6, hexc(LINE)),
                *marks,
            ]
        )
    )
    return t


def cluster_matrix(data, scope):
    members = scope.group[["ID_Wilayah", "Klaster"]]
    dim = scope.rows(data["Skor_Dimensi"]).merge(members, on="ID_Wilayah", validate="many_to_one")
    scores = dim.pivot_table(index="Klaster", columns="Dimensi_IKPS", values="Skor_Dimensi").reindex(columns=DIMS)
    scores.insert(0, "AMPI", scope.group.groupby("Klaster").Skor_AMPI.median())
    low, high = float(scores.min().min()), float(scores.max().max())
    span = (high - low) or 1.0
    head = [Paragraph("", HEAD)] + [Paragraph(esc(c).upper(), style("mh", parent=HEAD, alignment=1)) for c in scores.columns]
    body = [head]
    styles = [
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (1, 1), (-1, -1), "CENTER"),
        ("FONTNAME", (1, 1), (-1, -1), "Helvetica-Bold"),
        ("FONTSIZE", (1, 1), (-1, -1), 8.5),
        ("GRID", (1, 1), (-1, -1), 2.2, rl.white),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    for r, (name, row) in enumerate(scores.iterrows(), start=1):
        code = str(name).split(" ")[0]
        line = [badge(code, COLORS[int(code[1:]) - 1])]
        for c, value in enumerate(row.values, start=1):
            bg = ramp(SCALE, (float(value) - low) / span)
            styles += [("BACKGROUND", (c, r), (c, r), hexc(bg)), ("TEXTCOLOR", (c, r), (c, r), hexc(readable_on(bg)))]
            line.append(fmt(value, 1))
        body.append(line)
    first = 40
    t = Table(body, colWidths=[first] + [(W - first) / len(scores.columns)] * len(scores.columns))
    t.setStyle(TableStyle(styles))
    return t, low, high


def roadmap_table(data, scope):
    phases = data["MasterPlan_Klaster"].sort_values("Klaster")
    visible = set(scope.group.Klaster)
    cells = []
    for phase, frame in phases.groupby("Fase_Intervensi", sort=True):
        name, _, period = phase.partition(" (")
        parts = [
            Paragraph(f'<font color="{TEAL}"><b>{esc(name.upper())}</b></font>', style("ph", fontSize=6.6, leading=8)),
            Paragraph(esc(period.rstrip(")")), style("pp", fontName="Times-Roman", fontSize=14, leading=17, spaceAfter=3)),
        ]
        current = frame[frame.Klaster.isin(visible)]
        if current.empty:
            parts.append(Paragraph("0 daerah dalam filter", SMALL))
        for r in current.itertuples():
            code = r.Klaster.split(" ")[0]
            priorities = " · ".join(indicator(i.strip()) for i in r.Indikator_Prioritas.split(","))
            parts.append(
                Paragraph(
                    f'<font color="{COLORS[int(code[1:]) - 1]}"><b>{esc(code)}</b></font> '
                    f'<font color="{MUTED}">Target AMPI {esc(fmt(r.Target_Skor_AMPI))}</font><br/>{esc(priorities)}',
                    style("pc", fontSize=7.8, leading=10.2, spaceAfter=5),
                )
            )
        cells.append(parts)
    gap = 10
    cw = (W - 2 * gap) / 3
    t = Table([[cells[0], "", cells[1], "", cells[2]]], colWidths=[cw, gap, cw, gap, cw])
    boxes = [
        item
        for col in (0, 2, 4)
        for item in (
            ("BOX", (col, 0), (col, 0), 0.8, hexc(LINE)),
            ("BACKGROUND", (col, 0), (col, 0), hexc(SOFT)),
        )
    ]
    t.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                *boxes,
            ]
        )
    )
    return t


def row_of(*parts, gap=GAP, widths=None):
    widths = widths or [(W - gap * (len(parts) - 1)) / len(parts)] * len(parts)
    cols, ws = [], []
    for i, part in enumerate(parts):
        if i:
            cols.append("")
            ws.append(gap)
        cols.append(part)
        ws.append(widths[i])
    t = Table([cols], colWidths=ws)
    t.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    return t


# ---------- halaman ----------


def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(hexc(LINE))
    canvas.setLineWidth(0.6)
    canvas.line(MARGIN, 30, PAGE_W - MARGIN, 30)
    canvas.setFont("Helvetica", 6.8)
    canvas.setFillColor(hexc(MUTED))
    canvas.drawString(MARGIN, 19, safe("IKPS eksperimental Jawa Timur · Baseline 2024 · Rekonstruksi penelitian, bukan publikasi resmi BPS"))
    canvas.drawRightString(PAGE_W - MARGIN, 19, f"Halaman {doc.page}")
    canvas.restoreState()


def build_pdf(data, scope, paths=None, user_note=""):
    """Bangun laporan PDF dan kembalikan bytes-nya."""
    buffer = io.BytesIO()
    doc = BaseDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=MARGIN,
        bottomMargin=42,
        title=safe(TITLE),
        author="Dashboard IKPS Jawa Timur",
        subject=safe(f"Ringkasan dashboard · {scope.label}"),
    )
    doc.addPageTemplates(
        [PageTemplate(id="laporan", frames=[Frame(MARGIN, 42, W, PAGE_H - MARGIN - 42, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)], onPage=footer)]
    )
    story = [hero(W, scope, user_note), Spacer(1, 8)]
    g = scope.group
    if g.empty:
        story.append(Paragraph("Tidak ada daerah yang cocok dengan filter saat ini, sehingga tidak ada data untuk dilaporkan.", BODY))
        doc.build(story)
        return buffer.getvalue()

    if scope.focus is not None:
        f = scope.focus
        outside = " (di luar kelompok pembanding)" if f.ID_Wilayah not in set(g.ID_Wilayah) else ""
        story.append(
            Paragraph(
                f"<b>Fokus daerah:</b> {esc(area(f.KabKota))}{esc(outside)} · AMPI {esc(fmt(f.Skor_AMPI))} · "
                f"peringkat {int(f.Rank_AMPI)} dari {len(scope.all)} · {esc(f.Klaster)}<br/>"
                f"<font color=\"{MUTED}\">Median kelompok {esc(fmt(g.Skor_AMPI.median()))} · Median {len(scope.all)} daerah {esc(fmt(scope.all.Skor_AMPI.median()))}</font>",
                style("focus", leading=12),
            )
        )
        story.append(Spacer(1, 8))

    changed = int(g.Geser_Peringkat_AMPI.ne(0).sum())
    lowest = int(g.Klaster_ID.eq(5).sum())
    story.append(
        kpi_row(
            W,
            [
                ("Median AMPI", fmt(g.Skor_AMPI.median()), "poin · antarwilayah", g.Skor_AMPI.median()),
                ("Rerata penalti", fmt(g.Penalti_AMPI.mean()), "poin · lima dimensi", None),
                ("Peringkat berubah", str(changed), f"dari {len(g)} daerah", 100 * changed / len(g)),
                ("Klaster terendah", str(lowest), "daerah di K5", 100 * lowest / len(g)),
            ],
        )
    )
    story.append(Spacer(1, 10))

    dims = scope.rows(data["Skor_Dimensi"]).groupby("Dimensi_IKPS").Skor_Dimensi.mean().sort_values()
    dim_items = [(name, v, OCHRE if i == 0 else TEAL, fmt(v, 1)) for i, (name, v) in enumerate(dims.items())]
    left_w = W * 0.56
    right_w = W - left_w - GAP
    clusters = sorted(scope.all.Klaster.unique())
    dim_card = bar_card(left_w, "Capaian lima dimensi", "Rerata kelompok · poin", dim_items, note="Skala 0-100")
    cl_card = cluster_card(right_w, g, clusters, height=dim_card.height)
    story.append(row_of(dim_card, cl_card, widths=[left_w, right_w]))
    story.append(Spacer(1, 10))

    top = g.sort_values(["Skor_AMPI", "KabKota"], ascending=[False, True]).head(5)
    bottom = g.sort_values(["Skor_AMPI", "KabKota"], ascending=[True, True]).head(5)
    side_w = W * 0.42
    map_w = W - side_w - GAP
    top_card = bar_card(side_w, "Lima skor tertinggi", "Skor AMPI kelompok", [(area(r.KabKota), r.Skor_AMPI, TEAL, fmt(r.Skor_AMPI)) for r in top.itertuples()], label_w=86, row=17)
    low_card = bar_card(side_w, "Lima skor terendah", "Skor AMPI kelompok", [(area(r.KabKota), r.Skor_AMPI, OCHRE, fmt(r.Skor_AMPI)) for r in bottom.itertuples()], label_w=86, row=17)
    stack_h = top_card.height + low_card.height + 8
    if paths:
        left = map_card(map_w, stack_h, paths, scope)
    else:
        left = Paragraph("Peta tidak tersedia karena berkas batas wilayah belum dapat dibaca.", SMALL)
    right = Table([[top_card], [Spacer(1, 8)], [low_card]], colWidths=[side_w])
    right.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    story.append(row_of(left, right, widths=[map_w, side_w]))

    story.append(PageBreak())
    story += heading("Peringkat AMPI", f"{len(g)} daerah pada kelompok pembanding, urut dari skor tertinggi. Geser = selisih peringkat setelah penalti antardimensi (positif berarti membaik).")
    story.append(ranking_table(scope))

    story.append(PageBreak())
    indicators = indicator_card(W, data, scope)
    if indicators is not None:
        story.append(indicators)
        story.append(Spacer(1, 12))
    matrix, low, high = cluster_matrix(data, scope)
    story.append(
        KeepTogether(
            heading("Profil klaster", f"Median AMPI dan rerata lima dimensi · warna menurut rentang {fmt(low, 1)} sampai {fmt(high, 1)} pada tabel ini")
            + [matrix]
        )
    )
    story.append(Spacer(1, 8))
    story.append(
        KeepTogether(
            heading("Master plan intervensi", "Target skor dan indikator prioritas klaster · baseline 2024")
            + [roadmap_table(data, scope)]
        )
    )
    story.append(Spacer(1, 10))
    story.append(
        Paragraph(
            "Catatan: Skor utama memakai normalisasi terhadap target pada skala 0-100. AMPI adalah rerata lima dimensi "
            "berbobot setara dikurangi penalti sebesar varians antardimensi dibagi rerata tersebut. Roadmap merupakan "
            "usulan penelaahan intervensi, bukan keputusan program. Isi laporan ini mengikuti filter yang aktif saat dibuat.",
            SMALL,
        )
    )
    doc.build(story)
    return buffer.getvalue()


def file_name(scope):
    slug = re.sub(r"[^a-z0-9]+", "-", safe(scope.label).lower()).strip("-") or "jawa-timur"
    return f"laporan-ikps-{slug[:40]}-{datetime.now(WIB):%Y%m%d}.pdf"
