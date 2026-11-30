from functools import partial
from html import escape
from zipfile import BadZipFile

import streamlit as st

from src import (
    account_view,
    admin_view,
    auth,
    login_view,
    map_view,
    overview,
    plans,
    report_view,
)
from src.brand import brand_html
from src.config import ROOT, TITLE
from src.data_loader import load
from src.filters import filters
from src.geo import GEO_ERRORS, read_map

st.set_page_config(
    page_title=TITLE,
    page_icon=":material/monitoring:",
    layout="wide",
    initial_sidebar_state="auto",
)
st.html((ROOT / "assets" / "style.css").read_text(encoding="utf-8"))

# ---------- gerbang masuk ----------
user = auth.current_user()
if user is None:
    login_view.render()
    st.stop()
if user["must_change"]:
    account_view.force_change(user)
    st.stop()
is_admin = auth.is_admin(user)

# ---------- data ----------
data, load_error = None, ""
try:
    data = load()
except (OSError, ValueError, TypeError, KeyError, BadZipFile) as exc:
    load_error = str(exc)
    if not is_admin:
        st.error(
            f"Workbook belum dapat digunakan. Hubungi admin untuk memeriksa berkas data. {exc}"
        )
        st.stop()

paths, geo_error = None, ""
if data is not None:
    try:
        paths = read_map(data["Wilayah"])
    except GEO_ERRORS as exc:
        geo_error = (
            f"Periksa SHP, SHX, DBF, PRJ WGS 84 dan CPG dalam assets/geometri. {exc}"
        )

db = auth.store()
announcement = (
    db.get_setting(admin_view.ANNOUNCE, "")
    if db.get_setting(admin_view.ANNOUNCE_ON, "0") == "1"
    else ""
)

DASHBOARD = [
    ("Ringkasan eksekutif", "space_dashboard", "ringkasan", overview.render),
    ("Peta sebaran & profil daerah", "map", "peta", map_view.render),
    ("Peringkat, klaster & master plan", "leaderboard", "peringkat", plans.render),
]
DASHBOARD_TITLES = {label for label, *_ in DASHBOARD}


def show(func):
    args = [data, scope]
    if func in (overview.render, map_view.render):
        args.append(paths)
    if func is map_view.render:
        args.append(geo_error)
    if func is overview.render:
        args.append(announcement)
    func(*args)


def show_admin():
    admin_view.render(user, data, load_error)


def show_account():
    account_view.render(user)


specs = []
if data is not None:
    specs += [
        (partial(show, func), label, f":material/{icon}:", url)
        for label, icon, url, func in DASHBOARD
    ]
if is_admin:
    specs.append((show_admin, "Panel admin", ":material/admin_panel_settings:", "admin"))
specs.append((show_account, "Akun saya", ":material/account_circle:", "akun"))
# Entri pertama menjadi halaman awal: dashboard bagi pengguna, panel admin bila data bermasalah.
pages = [
    st.Page(func, title=label, icon=icon, url_path=url, default=i == 0)
    for i, (func, label, icon, url) in enumerate(specs)
]

# Urutan bilah samping: merek, menu, filter wilayah, laporan PDF, lalu akun.
account_page, main_pages = pages[-1], pages[:-1]
with st.sidebar:
    with st.container(key="brand"):
        st.html(brand_html())

current = st.navigation(pages, position="hidden")
with st.sidebar:
    for page in main_pages:
        st.page_link(page, width="stretch")
scope = (
    filters(data["Indeks_Wilayah"])
    if data is not None and current.title in DASHBOARD_TITLES
    else None
)
with st.sidebar:
    if scope is not None:
        report_view.render(data, scope, paths)
    with st.container(key="account_chip"):
        initial = escape((user["nama"] or user["email"])[:1].upper())
        st.html(
            '<div class="acct"><span class="avatar" aria-hidden="true">'
            + initial
            + "</span><div><strong>"
            + escape(user["nama"])
            + "</strong><small>"
            + escape(auth.role_label(user))
            + " · "
            + escape(user["email"])
            + "</small></div></div>"
        )
        st.page_link(account_page, width="stretch")
        st.button(
            "Keluar",
            on_click=auth.logout,
            icon=":material/logout:",
            width="stretch",
            key="btn_logout",
        )
current.run()
st.divider()
st.caption(
    "IKPS eksperimental Jawa Timur · Baseline 2024 · Rekonstruksi penelitian dengan sembilan indikator padanan lokal."
)
