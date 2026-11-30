"""Halaman akun: ganti kata sandi, termasuk penggantian wajib pada masuk pertama."""

import streamlit as st

from . import auth
from .accounts import AccountError, wib
from .components import card, h, section, title


def _password_form(user, key, forced):
    with st.form(key, border=False, clear_on_submit=True):
        current = st.text_input("Kata sandi saat ini", type="password")
        new = st.text_input("Kata sandi baru", type="password", help="Minimal 8 karakter, memuat huruf dan angka.")
        again = st.text_input("Ulangi kata sandi baru", type="password")
        go = st.form_submit_button(
            "Simpan kata sandi baru", type="primary", width="stretch"
        )
    if not go:
        return
    if not current or not new:
        st.error("Lengkapi semua kolom.")
    elif new != again:
        st.error("Kata sandi baru dan pengulangannya tidak sama.")
    else:
        try:
            auth.store().change_password(user["email"], current, new)
        except AccountError as exc:
            st.error(str(exc))
        else:
            st.toast("Kata sandi diperbarui.", icon=":material/check_circle:")
            if forced:
                st.rerun()
            st.success("Kata sandi berhasil diperbarui.")


def force_change(user):
    """Layar penuh yang menahan pengguna sampai kata sandi sementara diganti."""
    st.html(
        "<style>[data-testid='stSidebar'],[data-testid='stSidebarCollapsedControl'],"
        "[data-testid='collapsedControl']{display:none!important}"
        ".block-container{max-width:560px!important;padding-top:3.2rem!important}</style>"
    )
    with st.container(key="login_card"):
        st.html(
            '<div class="login-head"><div class="overline">Keamanan akun</div>'
            "<h2>Ganti kata sandi</h2>"
            f"<p>Halo, {h(user['nama'])}. Kata sandi Anda masih sementara. "
            "Buat kata sandi baru sebelum melanjutkan.</p></div>"
        )
        _password_form(user, "form_ganti_wajib", forced=True)
        st.button("Keluar", on_click=auth.logout, width="stretch")


def render(user):
    title("Akun saya", "Informasi akun dan pengaturan keamanan.", overline="Akun")
    left, right = st.columns([1, 1], gap="small")
    with left:
        with card("akun_info"):
            section("Informasi akun")
            rows = [
                ("Nama lengkap", user["nama"]),
                ("Email", user["email"]),
                ("Peran", auth.role_label(user)),
            ]
            if user["role"] == "user":
                rows += [
                    ("Jenis kelamin", user["jenis_kelamin"] or "—"),
                    ("Usia", f"{user['usia']} tahun" if user["usia"] else "—"),
                    ("Tempat tinggal", user["tempat_tinggal"] or "—"),
                    ("Nomor telepon", user["no_telepon"] or "—"),
                    ("Terdaftar", wib(user["created_at"])),
                ]
            rows.append(("Terakhir masuk", wib(user["last_login"])))
            st.html(
                '<dl class="kv">'
                + "".join(f"<div><dt>{h(k)}</dt><dd>{h(v)}</dd></div>" for k, v in rows)
                + "</dl>"
            )
    with right:
        with card("akun_sandi"):
            section("Ganti kata sandi", "Gunakan kata sandi yang tidak dipakai di layanan lain.")
            _password_form(user, "form_ganti", forced=False)
