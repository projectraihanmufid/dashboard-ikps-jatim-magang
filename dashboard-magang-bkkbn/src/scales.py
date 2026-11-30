"""Kelas warna berbasis kuantil, dipakai bersama oleh peta di layar dan laporan PDF."""

from bisect import bisect_right

from .config import MAP_SCALE, fmt

BINS = 6


def classes(values):
    """Batas kelas berdasarkan sebaran nilai (kuantil), warna, dan label legenda."""
    v = values.dropna()
    cuts = sorted({round(float(v.quantile(i / BINS)), 1) for i in range(1, BINS)})
    n = len(cuts) + 1
    if n == 1:
        colors = [MAP_SCALE[-1]]
    else:
        colors = [
            MAP_SCALE[round(i * (len(MAP_SCALE) - 1) / (n - 1))] for i in range(n)
        ]
    labels = [f"<{fmt(cuts[0], 1)}"] if cuts else ["Semua nilai"]
    labels += [f"{fmt(a, 1)}–<{fmt(b, 1)}" for a, b in zip(cuts, cuts[1:])]
    if cuts:
        labels.append(f"≥{fmt(cuts[-1], 1)}")
    return cuts, colors, labels


def class_index(value, cuts):
    """Indeks kelas untuk `value`; sama dengan aturan v >= batas pada peta interaktif."""
    return bisect_right(cuts, value)
