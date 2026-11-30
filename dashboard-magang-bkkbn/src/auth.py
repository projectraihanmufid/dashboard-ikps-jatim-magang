"""Sesi masuk untuk Streamlit: dua jalur (Pengguna dan Admin) di atas src/accounts.py."""

import os
import time

import streamlit as st

from .accounts import ROLE_LABEL, Store, clean_email, default_db_path
from .config import ROOT

SESSION_KEY = "ikps_auth"
NOTICE_KEY = "ikps_login_notice"
ADMIN_FLAG = "login_admin"  # True bila jalur Admin dibuka lewat klik logo
IDLE_SECONDS = 60 * 60  # sesi berakhir bila tidak ada aktivitas selama satu jam
GENERIC_FAIL = "Email atau kata sandi salah."

# Akun admin bawaan hanya dibuat bila tidak ada admin dari rahasia/lingkungan (mode demo).
DEMO_ADMIN = ("admin@ikps.demo", "Admin@IKPS2024")


def _secret(*names):
    """Nilai pertama yang ada dari st.secrets (tingkat atas atau tabel [auth]), tanpa galat bila tidak ada."""
    try:
        for name in names:
            value = st.secrets.get(name) or st.secrets.get("auth", {}).get(name.lower())
            if value:
                return str(value)
    except Exception:  # tidak ada berkas rahasia: hal biasa pada lingkungan lokal
        return None
    return None


def configured_admin():
    """(email, kata sandi) admin dari ADMIN_EMAIL/ADMIN_PASSWORD (st.secrets) atau variabel lingkungan."""
    email = _secret("ADMIN_EMAIL") or os.environ.get("IKPS_ADMIN_EMAIL")
    password = _secret("ADMIN_PASSWORD") or os.environ.get("IKPS_ADMIN_PASSWORD")
    return (email, password) if email and password else None


@st.cache_resource(show_spinner=False)
def store():
    """Siapkan basis data setiap aplikasi mulai: tabel dibuat bila belum ada, admin hanya bila belum ada."""
    db = Store(default_db_path(ROOT)).init()
    admin = configured_admin()
    if admin:
        if clean_email(admin[0]) != DEMO_ADMIN[0]:
            db.retire_demo_admin(DEMO_ADMIN[0])  # sisa mode demo: kata sandinya tertulis di README
        db.seed_admin(admin[0], admin[1], must_change=False)
    else:
        db.seed_admin(DEMO_ADMIN[0], DEMO_ADMIN[1], must_change=True)
    return db


def uses_default_accounts():
    """True pada mode demo (tidak ada admin dari rahasia/lingkungan)."""
    return configured_admin() is None


def demo_hint():
    """(email, kata sandi) bawaan untuk ditampilkan, hanya selama mode demo dan belum diganti."""
    if not uses_default_accounts():
        return None
    pending = store().pending_default_admin()
    return DEMO_ADMIN if pending and pending == DEMO_ADMIN[0] else None


def current_user():
    """Pengguna yang sedang masuk (dict dari tabel users) atau None. Dicek ulang ke basis data."""
    session = st.session_state.get(SESSION_KEY)
    if not session:
        return None
    if time.time() - session["seen"] > IDLE_SECONDS:
        logout("Sesi berakhir karena tidak ada aktivitas. Silakan masuk lagi.")
        return None
    user = store().get_user(session["email"])
    if not user or not user["active"]:
        logout("Akun tidak lagi aktif.")
        return None
    session["seen"] = time.time()
    return user


def login(email, password, role):
    """Coba masuk lewat jalur `role` ('user' atau 'admin'). Kembalikan (berhasil, pesan galat)."""
    db = store()
    user, code = db.authenticate(email, password, role)
    if code == "locked":
        return False, f"Terlalu banyak percobaan gagal. Coba lagi sekitar {db.lock_minutes_left(email)} menit lagi."
    if code == "inactive":
        return False, "Akun ini dinonaktifkan. Hubungi admin untuk mengaktifkan kembali."
    if code != "ok":
        return False, GENERIC_FAIL
    st.session_state[SESSION_KEY] = {"email": user["email"], "seen": time.time()}
    st.session_state.update(logged_in=True, user_id=user["id"], role=user["role"])
    st.session_state.pop(NOTICE_KEY, None)
    st.session_state.pop(ADMIN_FLAG, None)
    return True, ""


def logout(reason=""):
    session = st.session_state.get(SESSION_KEY)
    if session:
        store().log(session["email"], "keluar", reason or "")
    for key in list(st.session_state.keys()):
        if key.startswith(("selection_", "login_", "reg_")) or key in (
            SESSION_KEY,
            "logged_in",
            "user_id",
            "role",
            "fokus",
            "tipe",
            "bakorwil",
            "klaster",
            "admin_flash",
        ):
            del st.session_state[key]
    if reason:
        st.session_state[NOTICE_KEY] = reason


def toggle_admin():
    """Tombol logo tersembunyi: bolak-balik antara jalur Pengguna dan Admin."""
    st.session_state[ADMIN_FLAG] = not st.session_state.get(ADMIN_FLAG, False)
    st.session_state.pop(NOTICE_KEY, None)


def is_admin(user):
    return bool(user) and user["role"] == "admin"


def role_label(user):
    return ROLE_LABEL.get(user["role"], user["role"])
