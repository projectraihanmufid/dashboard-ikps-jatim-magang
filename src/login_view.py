"""Halaman masuk. Jalur Pengguna (masuk atau daftar) tampil biasa; jalur Admin tersembunyi di balik logo."""

import streamlit as st

from . import auth
from .accounts import GENDERS, AccountError, validate_registration
from .brand import logo_images
from .components import h

HIDE_SIDEBAR = (
    "<style>[data-testid='stSidebar'],[data-testid='stSidebarCollapsedControl'],"
    "[data-testid='collapsedControl']{display:none!important}"
    ".block-container{max-width:1120px!important;padding-top:2.4rem!important}</style>"
)
MODES = ["Masuk", "Daftar"]
FLASH = "login_flash"
REGISTER_ERRORS = "reg_errors"
REGISTER_FIELDS = {
    "reg_nama": "",
    "reg_gender": None,
    "reg_usia": None,
    "reg_tempat": "",
    "reg_email": "",
    "reg_telepon": "",
    "reg_sandi": "",
    "reg_konfirmasi": "",
    "reg_setuju": False,
}


def art_panel():
    stats = "".join(
        f"<li><b>{h(number)}</b><span>{h(label)}</span></li>"
        for number, label in (("38", "kabupaten dan kota"), ("5", "dimensi IKPS"), ("9", "indikator"))
    )
    return (
        '<aside class="login-art"><div class="login-logos">'
        + logo_images()
        + '</div><div class="login-copy"><div class="hero-tag">IKPS Jawa Timur &nbsp;/&nbsp; 2024</div>'
        "<h1>Dashboard pemantauan stunting</h1>"
        "<p>Capaian lima dimensi dan prioritas intervensi di 38 kabupaten dan kota, "
        "dalam satu tempat yang mudah dibaca.</p></div>"
        f'<ul class="login-stats">{stats}</ul></aside>'
    )


def head(overline, heading, text):
    return (
        f'<div class="login-head"><div class="overline">{h(overline)}</div>'
        f"<h2>{h(heading)}</h2><p>{h(text)}</p></div>"
    )


def submit_registration():
    """Dipanggil tombol Daftar sebelum halaman dijalankan ulang, sehingga isian bisa dikosongkan."""
    s = st.session_state
    fields = (
        s.get("reg_nama"), s.get("reg_gender"), s.get("reg_usia"), s.get("reg_tempat"),
        s.get("reg_email"), s.get("reg_telepon"), s.get("reg_sandi"), s.get("reg_konfirmasi"),
    )  # fmt: skip
    _, problems = validate_registration(*fields)
    if not s.get("reg_setuju"):
        problems.append("Centang persetujuan penggunaan data untuk melanjutkan.")
    if problems:
        s[REGISTER_ERRORS] = problems
        return
    try:
        user = auth.store().register(*fields)
    except AccountError as exc:  # mis. email sudah terdaftar atau batas pendaftaran per jam
        s[REGISTER_ERRORS] = exc.problems
        return
    s.pop(REGISTER_ERRORS, None)
    s[FLASH] = ("success", "Akun berhasil dibuat. Silakan masuk dengan email dan kata sandi Anda.")
    for key, empty in REGISTER_FIELDS.items():
        s[key] = empty
    s["login_mode"] = "Masuk"
    s["login_email"] = user["email"]


def register_form():
    with st.form("register_form", border=False):
        st.text_input("Nama lengkap", key="reg_nama", max_chars=80)
        c1, c2 = st.columns([1.5, 1])
        with c1:
            st.segmented_control("Jenis kelamin", list(GENDERS), key="reg_gender")
        with c2:
            st.number_input("Usia", min_value=1, max_value=120, step=1, value=None, key="reg_usia")
        st.text_input("Tempat tinggal", key="reg_tempat", max_chars=120, placeholder="Kabupaten atau kota")
        c3, c4 = st.columns(2)
        with c3:
            st.text_input("Email", key="reg_email", max_chars=254)
        with c4:
            st.text_input("Nomor telepon", key="reg_telepon", max_chars=25)
        c5, c6 = st.columns(2)
        with c5:
            st.text_input("Kata sandi", type="password", key="reg_sandi", help="Minimal 8 karakter.")
        with c6:
            st.text_input("Ulangi kata sandi", type="password", key="reg_konfirmasi")
        st.checkbox(
            "Saya setuju data ini dipakai untuk mengelola akun dashboard.",
            key="reg_setuju",
        )
        errors = st.session_state.pop(REGISTER_ERRORS, None)
        if errors:
            for message in errors:
                st.error(message)
        st.form_submit_button("Daftar", type="primary", width="stretch", on_click=submit_registration)


def login_form(role):
    email_label = "Email admin" if role == "admin" else "Email"
    with st.form(f"login_form_{role}", border=False):
        email = st.text_input(email_label, key=f"login_email_{role}" if role == "admin" else "login_email")
        password = st.text_input("Kata sandi", type="password", key=f"login_pass_{role}")
        submitted = st.form_submit_button(
            "Masuk sebagai admin" if role == "admin" else "Masuk", type="primary", width="stretch"
        )
    if submitted:
        if not email.strip() or not password:
            st.error("Isi email dan kata sandi.")
        else:
            ok, message = auth.login(email, password, role)
            if ok:
                st.rerun()
            st.error(message)


def user_panel():
    mode = st.segmented_control(
        "Pilihan", MODES, default="Masuk", required=True, key="login_mode", label_visibility="collapsed"
    )
    if mode == "Daftar":
        st.html(head("Daftar", "Buat akun pengguna", "Isi data berikut. Akun langsung aktif tanpa persetujuan admin."))
    else:
        st.html(head("Masuk", "Selamat datang", "Masuk dengan akun Anda. Belum punya akun? Pilih Daftar."))
    flash = st.session_state.pop(FLASH, None)
    if flash:
        st.success(flash[1])
    notice = st.session_state.get(auth.NOTICE_KEY)
    if notice:
        st.info(notice)
    if mode == "Daftar":
        register_form()
    else:
        login_form("user")


def admin_panel():
    st.html(head("Admin", "Masuk admin", "Khusus pengelola dashboard. Akun admin tidak dibuat lewat form daftar."))
    hint = auth.demo_hint()
    if hint:
        st.html(
            '<div class="demo-hint"><b>Mode demo</b>'
            f"<span>Email <code>{h(hint[0])}</code></span>"
            f"<span>Kata sandi <code>{h(hint[1])}</code></span>"
            "<small>Anda diminta mengganti kata sandi setelah masuk. Keterangan ini tidak tampil lagi setelah itu.</small></div>"
        )
    login_form("admin")
    st.button("Kembali ke halaman pengguna", on_click=auth.toggle_admin, key="login_back", width="stretch")


def render():
    st.html(HIDE_SIDEBAR)
    admin_mode = bool(st.session_state.get(auth.ADMIN_FLAG))
    with st.container(key="login_shell"):
        left, right = st.columns([1.05, 1], gap="small")
        with left:
            st.html(art_panel())
            with st.container(key="logo_hit"):  # tombol tak terlihat di atas logo: klik untuk jalur Admin
                st.button("Masuk admin", on_click=auth.toggle_admin, key="logo_admin")
        with right:
            with st.container(key="login_card"):
                if admin_mode:
                    admin_panel()
                else:
                    user_panel()
                st.html('<p class="login-foot">Butuh bantuan? Hubungi admin BKKBN Jawa Timur.</p>')
