"""Panel admin: kelola akun, perbarui data, atur pengumuman, dan tinjau aktivitas."""

import io
import os
import shutil
from datetime import datetime, timedelta

import pandas as pd
import streamlit as st

from . import auth, data_loader
from .charts import bars
from .accounts import WIB, AccountError, stamp, utcnow, wib
from .components import card, h, notice, ribbon, section, title
from .config import ROOT, WORKBOOK
from .geo import GEO_ERRORS, read_map

FLASH = "admin_flash"
ANNOUNCE = "pengumuman"
ANNOUNCE_ON = "pengumuman_aktif"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

ACTION_LABEL = {
    "masuk": "Masuk",
    "keluar": "Keluar",
    "masuk_gagal": "Gagal masuk",
    "masuk_ditolak": "Masuk ditolak",
    "akun_terkunci": "Akun terkunci",
    "akun_dibuat": "Pendaftaran akun",
    "admin_dibuat": "Admin awal dibuat",
    "akun_diaktifkan": "Akun diaktifkan",
    "akun_dinonaktifkan": "Akun dinonaktifkan",
    "akun_dibuka_kuncinya": "Kunci akun dibuka",
    "akun_dihapus": "Akun dihapus",
    "kata_sandi_diubah": "Kata sandi diubah",
    "kata_sandi_diatur_ulang": "Kata sandi diatur ulang",
    "pendaftar_diunduh": "Data pendaftar diunduh",
    "data_diperbarui": "Data diperbarui",
    "pengumuman_disimpan": "Pengumuman disimpan",
}
MANAGE = [
    "Nonaktifkan akun",
    "Aktifkan akun",
    "Buka kunci akun",
    "Atur ulang kata sandi",
    "Hapus akun",
]
COLUMNS = [
    "Nama", "Jenis kelamin", "Usia", "Tempat tinggal", "Email", "Nomor telepon",
    "Status", "Terdaftar", "Terakhir masuk",
]  # fmt: skip
AGE_BINS = [(1, 19, "Di bawah 20"), (20, 29, "20–29"), (30, 39, "30–39"), (40, 49, "40–49"), (50, 120, "50 ke atas")]


def flash(kind, text):
    st.session_state[FLASH] = (kind, text)


def show_flash():
    item = st.session_state.pop(FLASH, None)
    if item:
        {"success": st.success, "error": st.error}.get(item[0], st.info)(item[1])


def status(user, locked=frozenset()):
    if not user["active"]:
        return "Nonaktif"
    if user["email"].lower() in locked:
        return "Terkunci"
    if user["must_change"]:
        return "Perlu ganti sandi"
    return "Aktif"


def csv_safe(value):
    """Cegah injeksi rumus saat CSV dibuka di Excel: sel yang diawali = + - @ diberi tanda kutip."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def registrants(users, locked=frozenset()):
    """Tabel pendaftar tanpa kolom password_hash."""
    return pd.DataFrame(
        [
            {
                "Nama": u["nama"],
                "Jenis kelamin": u["jenis_kelamin"] or "",
                "Usia": u["usia"],
                "Tempat tinggal": u["tempat_tinggal"] or "",
                "Email": u["email"],
                "Nomor telepon": u["no_telepon"] or "",
                "Status": status(u, locked),
                "Terdaftar": wib(u["created_at"]),
                "Terakhir masuk": wib(u["last_login"]),
            }
            for u in users
        ],
        columns=COLUMNS,
    )


def search(frame, query):
    query = (query or "").strip().lower()
    if not query or frame.empty:
        return frame
    text = frame.astype(str).agg(" ".join, axis=1).str.lower()
    return frame[text.str.contains(query, regex=False)]


def to_csv(frame):
    return frame.astype(object).map(csv_safe).to_csv(index=False).encode("utf-8-sig")


def age_groups(users):
    ages = [u["usia"] for u in users if u["usia"]]
    return [(label, sum(lo <= a <= hi for a in ages)) for lo, hi, label in AGE_BINS]


# ---------- tab pendaftar ----------


def users_tab(me):
    db = auth.store()
    users = db.list_users("user")
    locked = db.locked_emails()
    week = stamp(utcnow() - timedelta(days=7))
    ribbon(
        [
            ("Pendaftar", str(len(users)), "akun pengguna", "users"),
            ("Baru 7 hari", str(sum(u["created_at"] >= week for u in users)), "pendaftaran baru", "check"),
            (
                "Nonaktif / terkunci",
                str(sum((not u["active"]) or u["email"].lower() in locked for u in users)),
                "akun tidak dapat masuk",
                "shield",
            ),
            ("Gagal masuk", str(db.count_log("masuk_gagal", 24)), "percobaan dalam 24 jam", "alert"),
        ]
    )
    if auth.uses_default_accounts():
        notice(
            "Mode demo: admin bawaan dibuat otomatis dan kata sandinya tampil di halaman masuk admin selama belum diganti. "
            "Untuk publikasi, isi ADMIN_EMAIL dan ADMIN_PASSWORD di .streamlit/secrets.toml.",
            "warn",
        )
    with card("admin_daftar"):
        section("Daftar pendaftar", "Semua akun pengguna yang mendaftar sendiri. Kata sandi tidak pernah ditampilkan.")
        query = st.text_input(
            "Cari pendaftar",
            key="admin_cari",
            placeholder="Cari nama, email, tempat tinggal, atau telepon",
            label_visibility="collapsed",
        )
        frame = search(registrants(users, locked), query)
        st.dataframe(frame, hide_index=True, width="stretch", height=min(420, 38 + 35 * max(len(frame), 3)))
        st.download_button(
            "Unduh CSV",
            data=to_csv(frame),
            file_name="pendaftar_ikps.csv",
            mime="text/csv",
            icon=":material/download:",
            key="admin_csv",
            on_click=lambda: db.log(me["email"], "pendaftar_diunduh", f"{len(frame)} baris"),
        )
    left, right = st.columns(2, gap="small")
    with left:
        with card("admin_kelola"):
            section("Kelola akun", "Nonaktifkan, buka kunci, atur ulang kata sandi, atau hapus akun pengguna.")
            if not users:
                st.info("Belum ada pendaftar.")
            else:
                with st.form("form_kelola", border=False):
                    target = st.selectbox(
                        "Akun",
                        [u["email"] for u in users],
                        format_func=lambda e: f"{db.get_user(e)['nama']} · {e}",
                    )
                    action = st.selectbox("Tindakan", MANAGE)
                    temp = st.text_input(
                        "Kata sandi sementara",
                        type="password",
                        help="Hanya dipakai untuk Atur ulang kata sandi. Pemilik akun diminta menggantinya saat masuk.",
                    )
                    sure = st.checkbox("Saya yakin (wajib untuk Hapus akun)")
                    go = st.form_submit_button("Jalankan", type="primary", width="stretch")
                if go:
                    try:
                        if action == "Nonaktifkan akun":
                            db.set_active(target, False, me["email"])
                        elif action == "Aktifkan akun":
                            db.set_active(target, True, me["email"])
                        elif action == "Buka kunci akun":
                            db.unlock(target, me["email"])
                        elif action == "Atur ulang kata sandi":
                            db.reset_password(target, temp, me["email"])
                        elif action == "Hapus akun":
                            if not sure:
                                raise AccountError("Centang konfirmasi untuk menghapus akun.")
                            db.delete_user(target, me["email"])
                    except AccountError as exc:
                        flash("error", str(exc))
                    else:
                        flash("success", f"{action}: {target}.")
                    st.rerun()
    with right:
        with card("admin_profil"):
            section("Profil pendaftar", "Jenis kelamin dan kelompok usia seluruh pendaftar.")
            if not users:
                st.info("Profil muncul setelah ada pendaftar.")
            else:
                genders = [("Laki-laki", sum(u["jenis_kelamin"] == "Laki-laki" for u in users)),
                           ("Perempuan", sum(u["jenis_kelamin"] == "Perempuan" for u in users))]  # fmt: skip
                groups = age_groups(users)
                top = max(1, *(n for _, n in genders + groups))
                bars([g for g, _ in genders], [n for _, n in genders], "Pendaftar", limit=top, precision=0, note="Jenis kelamin")
                bars([g for g, _ in groups], [n for _, n in groups], "Pendaftar", limit=top, precision=0, note="Kelompok usia")


# ---------- tab data ----------


def apply_workbook(raw, actor):
    backup = ROOT / "data" / "backup"
    backup.mkdir(parents=True, exist_ok=True)
    if WORKBOOK.exists():
        label = datetime.now(WIB).strftime("%Y%m%d_%H%M%S")
        shutil.copy2(WORKBOOK, backup / f"{WORKBOOK.stem}_{label}.xlsx")
    tmp = WORKBOOK.with_suffix(".tmp")
    tmp.write_bytes(raw)
    os.replace(tmp, WORKBOOK)
    st.cache_data.clear()
    auth.store().log(actor, "data_diperbarui", f"{WORKBOOK.name} ({len(raw) // 1024} KB)")


def data_tab(me, data, load_error):
    db = auth.store()
    left, right = st.columns([1, 1], gap="small")
    with left:
        with card("admin_data"):
            section("Status data", "Berkas workbook yang sedang dipakai dashboard.")
            if load_error:
                st.error(f"Workbook aktif belum dapat dipakai. {load_error}")
            if WORKBOOK.exists():
                info = WORKBOOK.stat()
                rows = [
                    ("Berkas", WORKBOOK.name),
                    ("Ukuran", f"{info.st_size / 1024:,.0f} KB"),
                    ("Diubah", wib(datetime.fromtimestamp(info.st_mtime, WIB).isoformat())),
                    ("Pemeriksaan", "Lolos" if data is not None else "Gagal"),
                ]
                st.html(
                    '<dl class="kv">'
                    + "".join(f"<div><dt>{h(k)}</dt><dd>{h(v)}</dd></div>" for k, v in rows)
                    + "</dl>"
                )
                if data is not None:
                    st.dataframe(pd.DataFrame(data_loader.summarize(data)), hide_index=True, width="stretch")
                st.download_button(
                    "Unduh workbook aktif (templat format)",
                    data=WORKBOOK.read_bytes(),
                    file_name=WORKBOOK.name,
                    mime=XLSX,
                    width="stretch",
                )
            else:
                st.warning("Berkas workbook belum ada di folder data.")
    with right:
        with card("admin_unggah"):
            section(
                "Perbarui data",
                "Unggah workbook baru. Berkas diperiksa lebih dulu, berkas lama dicadangkan otomatis.",
            )
            upload = st.file_uploader("Workbook IKPS (.xlsx)", type=["xlsx"], key="admin_upload")
            if upload is not None:
                raw = upload.getvalue()
                try:
                    fresh = data_loader.check_workbook(io.BytesIO(raw))
                    try:
                        read_map(fresh["Wilayah"])
                    except GEO_ERRORS as exc:
                        raise ValueError(f"Batas wilayah pada peta tidak cocok dengan data baru. {exc}") from exc
                except ValueError as exc:
                    st.error(f"Berkas ditolak. {exc}")
                else:
                    st.success("Lolos pemeriksaan: tujuh tabel, relasi wilayah, dan peta cocok.")
                    for note in data_loader.consistency_warnings(fresh):
                        st.warning(note)
                    if data is not None:
                        st.dataframe(pd.DataFrame(data_loader.compare(data, fresh)), hide_index=True, width="stretch")
                    with st.expander("Rincian tujuh tabel"):
                        st.dataframe(pd.DataFrame(data_loader.summarize(fresh)), hide_index=True, width="stretch")
                    if st.button("Terapkan ke dashboard", type="primary", width="stretch", key="admin_apply"):
                        apply_workbook(raw, me["email"])
                        flash("success", "Data diperbarui. Berkas lama tersimpan di data/backup.")
                        st.rerun()
                    st.caption(
                        "Dashboard menampilkan nilai yang tertulis di workbook. Pada hosting dengan penyimpanan sementara "
                        "(seperti Streamlit Community Cloud), berkas ini kembali ke versi repositori saat aplikasi dimulai ulang; "
                        "simpan workbook final ke repositori agar permanen."
                    )
        with card("admin_pengumuman"):
            section("Pengumuman", "Catatan singkat yang tampil bagi semua pengguna di Ringkasan eksekutif.")
            with st.form("form_pengumuman", border=False):
                text = st.text_area(
                    "Isi pengumuman",
                    value=db.get_setting(ANNOUNCE, ""),
                    max_chars=280,
                    height=96,
                    placeholder="Contoh: Data baseline 2024 diperbarui pada 29 November 2026.",
                )
                on = st.checkbox("Tampilkan pengumuman", value=db.get_setting(ANNOUNCE_ON, "0") == "1")
                go = st.form_submit_button("Simpan pengumuman", width="stretch")
            if go:
                db.set_setting(ANNOUNCE, text.strip())
                db.set_setting(ANNOUNCE_ON, "1" if on and text.strip() else "0")
                db.log(me["email"], "pengumuman_disimpan", "aktif" if on and text.strip() else "nonaktif")
                flash("success", "Pengumuman disimpan.")
                st.rerun()


# ---------- tab aktivitas ----------


def log_tab():
    db = auth.store()
    all_actions = db.log_actions()
    pretty = {a: ACTION_LABEL.get(a, a) for a in all_actions}
    with card("admin_log"):
        section("Log aktivitas", "Riwayat masuk, perubahan akun, dan pembaruan data.")
        c1, c2, c3 = st.columns(3)
        with c1:
            action = st.selectbox(
                "Jenis aktivitas", ["Semua", *all_actions], format_func=lambda a: pretty.get(a, a)
            )
        with c2:
            actor = st.selectbox("Pengguna", ["Semua", *[u["email"] for u in db.list_users()]])
        with c3:
            limit = st.selectbox("Tampilkan", [100, 300, 1000], index=1)
        rows = db.recent_log(
            limit,
            None if action == "Semua" else action,
            None if actor == "Semua" else actor,
        )
        frame = pd.DataFrame(
            [
                {
                    "Waktu": wib(r["ts"]),
                    "Pengguna": r["actor"],
                    "Aktivitas": ACTION_LABEL.get(r["action"], r["action"]),
                    "Rincian": r["detail"],
                }
                for r in rows
            ],
            columns=["Waktu", "Pengguna", "Aktivitas", "Rincian"],
        )
        st.dataframe(frame, hide_index=True, width="stretch", height=380)
        st.download_button(
            "Unduh log (CSV)",
            data=frame.to_csv(index=False).encode("utf-8-sig"),
            file_name="log_aktivitas_ikps.csv",
            mime="text/csv",
        )


def render(me, data=None, load_error=""):
    if not auth.is_admin(me):  # pemeriksaan peran di sisi server, paling atas; halaman ini juga tidak didaftarkan bagi pengguna
        st.error("Halaman ini hanya untuk admin.")
        st.stop()
    title(
        "Panel admin",
        "Kelola pendaftar, perbarui data, atur pengumuman, dan tinjau aktivitas.",
        overline="Khusus admin",
    )
    show_flash()
    tab_users, tab_data, tab_log = st.tabs(["Pendaftar", "Data & pengumuman", "Aktivitas"])
    with tab_users:
        users_tab(me)
    with tab_data:
        data_tab(me, data, load_error)
    with tab_log:
        log_tab()
