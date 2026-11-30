"""Tombol unduh laporan PDF di bilah samping (tersedia bagi pengguna maupun admin)."""

import streamlit as st

from .config import WORKBOOK

try:
    from . import report
except ImportError:  # ReportLab belum terpasang: dashboard tetap berjalan tanpa fitur PDF
    report = None


@st.cache_data(show_spinner=False, max_entries=6, ttl=600)
def build(_data, _scope, _paths, key):
    """Bangun PDF sekali per kombinasi filter. `key` menjadi kunci cache (argumen _ tidak di-hash)."""
    return report.build_pdf(_data, _scope, _paths)


def cache_key(scope, has_map):
    stat = WORKBOOK.stat()
    focus = None if scope.focus is None else scope.focus.ID_Wilayah
    return (
        stat.st_mtime_ns,
        stat.st_size,
        tuple(sorted(scope.group.ID_Wilayah)),
        focus,
        scope.label,
        has_map,
    )


def render(data, scope, paths):
    with st.container(key="report_box"):
        st.html(
            '<div class="side-card-title">Laporan PDF</div>'
            '<p class="side-note">Ringkasan dashboard sesuai filter yang sedang aktif.</p>'
        )
        if report is None:
            st.caption("Fitur PDF memerlukan paket reportlab. Jalankan pip install -r requirements.txt.")
            return
        if scope.group.empty:
            st.button("Unduh laporan PDF", disabled=True, width="stretch", key="dl_pdf_off", icon=":material/picture_as_pdf:")
            return
        try:
            pdf = build(data, scope, paths, cache_key(scope, bool(paths)))
        except Exception as exc:  # laporan gagal dibuat tidak boleh menghentikan dashboard
            st.caption(f"Laporan PDF belum dapat dibuat ({type(exc).__name__}).")
            return
        st.download_button(
            "Unduh laporan PDF",
            data=pdf,
            file_name=report.file_name(scope),
            mime="application/pdf",
            icon=":material/picture_as_pdf:",
            width="stretch",
            key="dl_pdf",
        )
