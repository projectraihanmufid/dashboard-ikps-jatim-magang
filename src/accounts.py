"""Akun, pendaftaran, kata sandi, dan log aktivitas. Hanya pustaka standar, tanpa Streamlit.

Data disimpan di SQLite (app.db). Kata sandi disimpan sebagai PBKDF2-HMAC-SHA256 dengan garam
acak. Semua query memakai parameter (?). Percobaan masuk yang gagal dikunci sementara per email,
termasuk email yang tidak terdaftar, supaya tidak dapat dipakai untuk menebak akun.
"""

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

ITERATIONS = 600_000
ROLES = ("admin", "user")
ROLE_LABEL = {"admin": "Admin", "user": "Pengguna"}
GENDERS = ("Laki-laki", "Perempuan")
MAX_FAILS = 5
LOCK_MINUTES = 10
MIN_PASSWORD = 8
MAX_PASSWORD = 128
MAX_REGISTRATIONS_PER_HOUR = 30
MAX_ATTEMPT_ROWS = 5_000
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s.]{2,}$")
PHONE_RE = re.compile(r"^\+?[0-9][0-9\s().-]{6,24}$")
WIB = timezone(timedelta(hours=7), "WIB")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  nama TEXT NOT NULL,
  jenis_kelamin TEXT CHECK(jenis_kelamin IN ('Laki-laki','Perempuan')),
  usia INTEGER CHECK(usia BETWEEN 1 AND 120),
  tempat_tinggal TEXT,
  email TEXT NOT NULL UNIQUE COLLATE NOCASE,
  no_telepon TEXT,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('user','admin')),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  active INTEGER NOT NULL DEFAULT 1,
  must_change INTEGER NOT NULL DEFAULT 0,
  last_login TEXT
);
CREATE TABLE IF NOT EXISTS login_attempts(
  email TEXT PRIMARY KEY COLLATE NOCASE,
  failed INTEGER NOT NULL DEFAULT 0,
  locked_until TEXT
);
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  actor TEXT NOT NULL,
  action TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS settings(
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
"""


class AccountError(ValueError):
    """Kesalahan yang aman ditampilkan kepada admin atau pengguna."""

    def __init__(self, message, problems=None):
        super().__init__(message)
        self.problems = list(problems) if problems else [message]


def utcnow():
    return datetime.now(timezone.utc)


def stamp(dt=None):
    return (dt or utcnow()).isoformat(timespec="seconds")


def wib(text):
    """Teks waktu UTC -> 'dd/mm/yyyy HH:MM WIB'. Tanda hubung bila kosong."""
    if not text:
        return "—"
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return str(text)
    if moment.tzinfo is None:  # nilai bawaan SQLite datetime('now') berupa UTC tanpa zona
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(WIB).strftime("%d/%m/%Y %H:%M WIB")


# ---------- kata sandi ----------


def hash_password(password, iterations=None):
    iterations = iterations or ITERATIONS
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password, stored):
    try:
        scheme, iterations, salt, digest = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        probe = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iterations)
        )
        return hmac.compare_digest(probe, bytes.fromhex(digest))
    except (ValueError, TypeError):
        return False


def password_problem(password):
    """Pesan masalah kata sandi, atau string kosong bila memenuhi syarat."""
    if len(password or "") < MIN_PASSWORD:
        return f"Kata sandi minimal {MIN_PASSWORD} karakter."
    if len(password) > MAX_PASSWORD:
        return f"Kata sandi maksimal {MAX_PASSWORD} karakter."
    return ""


# ---------- validasi pendaftaran ----------


def clean_email(email):
    value = (email or "").strip().lower()
    if len(value) > 254 or not EMAIL_RE.match(value):
        raise AccountError("Format email tidak valid.")
    return value


def validate_registration(nama, jenis_kelamin, usia, tempat_tinggal, email, no_telepon, password, konfirmasi):
    """Kembalikan (data bersih, daftar masalah). Semua masalah dikumpulkan sekaligus."""
    problems = []
    nama = " ".join((nama or "").split())
    if not 2 <= len(nama) <= 80:
        problems.append("Nama lengkap wajib diisi (2–80 karakter).")
    if jenis_kelamin not in GENDERS:
        problems.append("Pilih jenis kelamin.")
    try:
        age = int(usia)
        if isinstance(usia, float) and usia != age:
            raise ValueError
    except (TypeError, ValueError):
        age = None
    if age is None or not 1 <= age <= 120:
        problems.append("Usia harus berupa angka 1–120.")
    place = " ".join((tempat_tinggal or "").split())
    if not 2 <= len(place) <= 120:
        problems.append("Tempat tinggal wajib diisi.")
    try:
        mail = clean_email(email)
    except AccountError as exc:
        mail = ""
        problems.append(str(exc))
    phone = " ".join((no_telepon or "").split())
    digits = re.sub(r"\D", "", phone)
    if not PHONE_RE.match(phone) or not 8 <= len(digits) <= 15:
        problems.append("Nomor telepon tidak valid (8–15 digit).")
    problem = password_problem(password)
    if problem:
        problems.append(problem)
    elif password != konfirmasi:
        problems.append("Kata sandi dan konfirmasinya tidak sama.")
    clean = dict(
        nama=nama, jenis_kelamin=jenis_kelamin, usia=age, tempat_tinggal=place,
        email=mail, no_telepon=phone,
    )  # fmt: skip
    return clean, problems


# ---------- penyimpanan ----------


class Store:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def db(self):
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def init(self):
        """Buat folder, tabel, dan mode WAL. Aman dipanggil setiap aplikasi mulai."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as con:
            con.execute("PRAGMA journal_mode=WAL")
            con.executescript(SCHEMA)
        return self

    # --- log ---
    def log(self, actor, action, detail=""):
        with self.db() as con:
            con.execute(
                "INSERT INTO audit(ts, actor, action, detail) VALUES (?,?,?,?)",
                (stamp(), actor or "-", action, detail),
            )

    def recent_log(self, limit=300, action=None, actor=None):
        sql, args, where = "SELECT ts, actor, action, detail FROM audit", [], []
        if action:
            where.append("action = ?")
            args.append(action)
        if actor:
            where.append("actor = ?")
            args.append(actor)
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY id DESC LIMIT ?"
        args.append(int(limit))
        with self.db() as con:
            return [dict(r) for r in con.execute(sql, args)]

    def log_actions(self):
        with self.db() as con:
            return [r[0] for r in con.execute("SELECT DISTINCT action FROM audit ORDER BY 1")]

    def count_log(self, action, since_hours):
        cutoff = stamp(utcnow() - timedelta(hours=since_hours))
        with self.db() as con:
            return con.execute(
                "SELECT COUNT(*) FROM audit WHERE action = ? AND ts >= ?", (action, cutoff)
            ).fetchone()[0]

    # --- pengaturan ---
    def get_setting(self, key, default=""):
        with self.db() as con:
            row = con.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key, value):
        with self.db() as con:
            con.execute(
                "INSERT INTO settings(key, value) VALUES (?,?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    # --- pengguna ---
    def get_user(self, email):
        with self.db() as con:
            row = con.execute(
                "SELECT * FROM users WHERE email = ?", ((email or "").strip().lower(),)
            ).fetchone()
        return dict(row) if row else None

    def list_users(self, role=None):
        sql, args = "SELECT * FROM users", []
        if role:
            sql += " WHERE role = ?"
            args.append(role)
        with self.db() as con:
            return [dict(r) for r in con.execute(sql + " ORDER BY id DESC", args)]

    def count_users(self, role=None):
        sql, args = "SELECT COUNT(*) FROM users", []
        if role:
            sql += " WHERE role = ?"
            args.append(role)
        with self.db() as con:
            return con.execute(sql, args).fetchone()[0]

    def register(self, nama, jenis_kelamin, usia, tempat_tinggal, email, no_telepon, password, konfirmasi):
        """Daftar akun publik. Peran SELALU 'user' dan langsung aktif, tanpa persetujuan admin."""
        clean, problems = validate_registration(
            nama, jenis_kelamin, usia, tempat_tinggal, email, no_telepon, password, konfirmasi
        )
        if problems:
            raise AccountError(problems[0], problems)
        if self.count_log("akun_dibuat", 1) >= MAX_REGISTRATIONS_PER_HOUR:
            raise AccountError("Terlalu banyak pendaftaran dalam satu jam terakhir. Coba lagi nanti.")
        try:
            with self.db() as con:
                con.execute(
                    "INSERT INTO users(nama, jenis_kelamin, usia, tempat_tinggal, email, no_telepon, "
                    "password_hash, role, created_at) VALUES (?,?,?,?,?,?,?,'user',?)",
                    (
                        clean["nama"], clean["jenis_kelamin"], clean["usia"], clean["tempat_tinggal"],
                        clean["email"], clean["no_telepon"], hash_password(password), stamp(),
                    ),
                )  # fmt: skip
        except sqlite3.IntegrityError:
            raise AccountError("Email ini sudah terdaftar. Silakan masuk.") from None
        self.log(clean["email"], "akun_dibuat", "pendaftaran")
        return self.get_user(clean["email"])

    def seed_admin(self, email, password, must_change=False, nama="Administrator"):
        """Buat admin awal hanya bila belum ada admin. Admin tidak dibuat lewat form daftar."""
        if self.count_users("admin"):
            return None
        mail = clean_email(email)
        if not password:
            raise AccountError("Kata sandi admin kosong.")
        with self.db() as con:
            con.execute(
                "INSERT INTO users(nama, email, password_hash, role, created_at, must_change) "
                "VALUES (?,?,?,'admin',?,?)",
                (nama, mail, hash_password(password), stamp(), int(must_change)),
            )
        self.log("sistem", "admin_dibuat", mail)
        return self.get_user(mail)

    def retire_demo_admin(self, email):
        """Hapus admin demo yang kata sandinya belum pernah diganti (must_change = 1).

        Dipakai saat admin sungguhan sudah diatur lewat secrets: kata sandi demo tertulis di README,
        jadi akun itu tidak boleh tersisa di basis data yang sama. Admin yang kata sandinya sudah
        diganti tidak pernah disentuh.
        """
        mail = clean_email(email)
        with self.db() as con:
            cur = con.execute(
                "DELETE FROM users WHERE email = ? AND role = 'admin' AND must_change = 1", (mail,)
            )
        if cur.rowcount:
            self.log("sistem", "admin_demo_dihapus", mail)
        return bool(cur.rowcount)

    def pending_default_admin(self):
        """Email admin yang masih memakai kata sandi sementara (belum diganti), atau None."""
        with self.db() as con:
            row = con.execute(
                "SELECT email FROM users WHERE role = 'admin' AND must_change = 1 LIMIT 1"
            ).fetchone()
        return row["email"] if row else None

    def _managed(self, email):
        """Akun pengguna biasa. Admin tidak dapat diubah, dinonaktifkan, atau dihapus dari panel."""
        user = self.get_user(email)
        if not user:
            raise AccountError("Akun tidak ditemukan.")
        if user["role"] != "user":
            raise AccountError("Akun admin tidak dapat diubah dari panel ini.")
        return user

    def set_active(self, email, active, actor):
        user = self._managed(email)
        with self.db() as con:
            con.execute("UPDATE users SET active = ? WHERE email = ?", (int(active), user["email"]))
        self.log(actor, "akun_diaktifkan" if active else "akun_dinonaktifkan", user["email"])

    def reset_password(self, email, new_password, actor):
        user = self._managed(email)
        problem = password_problem(new_password)
        if problem:
            raise AccountError(problem)
        with self.db() as con:
            con.execute(
                "UPDATE users SET password_hash = ?, must_change = 1 WHERE email = ?",
                (hash_password(new_password), user["email"]),
            )
            con.execute("DELETE FROM login_attempts WHERE email = ?", (user["email"],))
        self.log(actor, "kata_sandi_diatur_ulang", user["email"])

    def unlock(self, email, actor):
        user = self._managed(email)
        with self.db() as con:
            con.execute("DELETE FROM login_attempts WHERE email = ?", (user["email"],))
        self.log(actor, "akun_dibuka_kuncinya", user["email"])

    def delete_user(self, email, actor):
        user = self._managed(email)
        with self.db() as con:
            con.execute("DELETE FROM users WHERE email = ?", (user["email"],))
            con.execute("DELETE FROM login_attempts WHERE email = ?", (user["email"],))
        self.log(actor, "akun_dihapus", user["email"])

    def change_password(self, email, current, new_password):
        user = self.get_user(email)
        if not user:
            raise AccountError("Akun tidak ditemukan.")
        if not verify_password(current, user["password_hash"]):
            raise AccountError("Kata sandi saat ini tidak cocok.")
        if verify_password(new_password, user["password_hash"]):
            raise AccountError("Kata sandi baru harus berbeda dari yang lama.")
        problem = password_problem(new_password)
        if problem:
            raise AccountError(problem)
        with self.db() as con:
            con.execute(
                "UPDATE users SET password_hash = ?, must_change = 0 WHERE email = ?",
                (hash_password(new_password), user["email"]),
            )
        self.log(user["email"], "kata_sandi_diubah", "")

    # --- autentikasi ---
    def locked_emails(self):
        with self.db() as con:
            rows = con.execute(
                "SELECT email FROM login_attempts WHERE locked_until IS NOT NULL AND locked_until > ?",
                (stamp(),),
            )
            return {r["email"].lower() for r in rows}

    def lock_minutes_left(self, email):
        with self.db() as con:
            row = con.execute(
                "SELECT locked_until FROM login_attempts WHERE email = ?", ((email or "").strip().lower(),)
            ).fetchone()
        if not row or not row["locked_until"]:
            return 0
        left = datetime.fromisoformat(row["locked_until"]) - utcnow()
        return max(1, int(left.total_seconds() // 60) + 1)

    def _record_failure(self, email):
        """Catat kegagalan; kembalikan True bila email kini terkunci."""
        with self.db() as con:
            row = con.execute("SELECT failed FROM login_attempts WHERE email = ?", (email,)).fetchone()
            failed = (row["failed"] if row else 0) + 1
            locked = None
            if failed >= MAX_FAILS:
                locked, failed = stamp(utcnow() + timedelta(minutes=LOCK_MINUTES)), 0
            con.execute(
                "INSERT INTO login_attempts(email, failed, locked_until) VALUES (?,?,?) "
                "ON CONFLICT(email) DO UPDATE SET failed = excluded.failed, locked_until = excluded.locked_until",
                (email, failed, locked),
            )
            if con.execute("SELECT COUNT(*) FROM login_attempts").fetchone()[0] > MAX_ATTEMPT_ROWS:
                con.execute(  # buang catatan lama yang tidak sedang terkunci agar tabel tidak membengkak
                    "DELETE FROM login_attempts WHERE locked_until IS NULL OR locked_until < ?", (stamp(),)
                )
        return locked is not None

    def authenticate(self, email, password, role):
        """Kembalikan (pengguna, kode). Kode: ok, invalid, locked, inactive.

        Hanya akun dengan peran yang sama dengan jalur masuk yang diterima. Email tidak dikenal,
        kata sandi salah, dan peran tidak cocok menghasilkan kode yang sama (invalid).
        """
        mail = (email or "").strip().lower()[:254]
        if mail in self.locked_emails():
            return None, "locked"
        user = self.get_user(mail)
        if user is None:
            verify_password(password or "", _DUMMY)  # samakan waktu respons
            locked = self._record_failure(mail)
            self.log(mail or "-", "masuk_gagal", "email tidak dikenal")
            return None, "locked" if locked else "invalid"
        if not verify_password(password or "", user["password_hash"]):
            locked = self._record_failure(mail)
            self.log(mail, "masuk_gagal", "kata sandi salah")
            if locked:
                self.log(mail, "akun_terkunci", f"{LOCK_MINUTES} menit")
            return None, "locked" if locked else "invalid"
        if user["role"] != role:
            self.log(mail, "masuk_ditolak", f"jalur {role} tidak sesuai peran")
            return None, "invalid"
        if not user["active"]:
            self.log(mail, "masuk_ditolak", "akun nonaktif")
            return user, "inactive"
        with self.db() as con:
            con.execute("DELETE FROM login_attempts WHERE email = ?", (mail,))
            con.execute("UPDATE users SET last_login = ? WHERE email = ?", (stamp(), mail))
        self.log(mail, "masuk", ROLE_LABEL[user["role"]])
        return self.get_user(mail), "ok"


_DUMMY = hash_password("tidak-dipakai", 1_000)


def default_db_path(root):
    return Path(os.environ.get("IKPS_DB_PATH") or Path(root) / "storage" / "app.db")
