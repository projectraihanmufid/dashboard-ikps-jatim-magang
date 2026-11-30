"""Logo dan identitas visual yang dipakai bilah samping dan halaman masuk."""

import base64
from pathlib import Path

import streamlit as st

from .config import ROOT

LOGOS = [
    (("jatim",), "Provinsi Jawa Timur"),
    (("bkkbn",), "BKKBN"),
    (("upnvjt", "upnvj", "upn"), "UPN Veteran Jawa Timur"),
]
LOGO_EXT = {".png", ".svg", ".jpg", ".jpeg", ".webp"}


def find_logo(stems):
    folder = ROOT / "assets" / "logo"
    if not folder.exists():
        return None
    for p in sorted(folder.iterdir()):
        if p.stem.lower() in stems and p.suffix.lower() in LOGO_EXT:
            return p
    return None


@st.cache_resource
def encode_logo(path, mtime):
    p = Path(path)
    ext = p.suffix.lower().lstrip(".")
    mime = {"svg": "image/svg+xml", "jpg": "image/jpeg"}.get(ext, f"image/{ext}")
    return f"data:{mime};base64,{base64.b64encode(p.read_bytes()).decode()}"


def logo_images():
    imgs = ""
    for stems, alt in LOGOS:
        p = find_logo(stems)
        if p:
            uri = encode_logo(str(p), p.stat().st_mtime)
            imgs += f'<img src="{uri}" alt="Logo {alt}">'
    return imgs


def brand_html():
    return (
        '<div class="brand-lock">'
        f'<div class="logo-row">{logo_images()}</div>'
        "<div><strong>IKPS Jatim</strong><small>Pemantauan wilayah</small></div>"
        "</div>"
    )
