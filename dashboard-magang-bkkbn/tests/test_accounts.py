"""Uji akun: pendaftaran, masuk dua jalur, penguncian, pengelolaan admin, dan keamanan dasar."""

import sqlite3
from datetime import timedelta

import pytest

from src import accounts, admin_view
from src.accounts import AccountError, Store

GOOD = dict(
    nama="Budi Santoso",
    jenis_kelamin="Laki-laki",
    usia=30,
    tempat_tinggal="Kab. Malang",
    email="Budi@Example.com",
    no_telepon="0812-3456-7890",
    password="sandi-aman-1",
    konfirmasi="sandi-aman-1",
)


@pytest.fixture()
def store(tmp_path):
    return Store(tmp_path / "app.db").init()


@pytest.fixture()
def seeded(store):
    store.seed_admin("admin@contoh.id", "RahasiaAdmin1")
    store.register(**GOOD)
    return store


def register(store, **changes):
    return store.register(**{**GOOD, **changes})


# ---------- kata sandi ----------


def test_hash_is_salted_and_verifiable():
    a, b = accounts.hash_password("Rahasia123"), accounts.hash_password("Rahasia123")
    assert a != b
    assert accounts.verify_password("Rahasia123", a)
    assert not accounts.verify_password("rahasia123", a)
    assert not accounts.verify_password("x", "bukan-hash")


@pytest.mark.parametrize("pw, ok", [("pendek", False), ("12345678", True), ("x" * 129, False), ("", False)])
def test_password_policy(pw, ok):
    assert (accounts.password_problem(pw) == "") is ok


# ---------- pendaftaran ----------


def test_register_creates_active_user_without_admin_approval(store):
    user = register(store)
    assert user["role"] == "user" and user["active"] == 1 and user["must_change"] == 0
    assert user["email"] == "budi@example.com"  # disimpan dalam huruf kecil
    assert user["nama"] == "Budi Santoso" and user["usia"] == 30


def test_registration_has_no_way_to_choose_a_role(store):
    with pytest.raises(TypeError):
        store.register(**GOOD, role="admin")


def test_register_validates_every_field_and_reports_all_problems():
    _, problems = accounts.validate_registration("", None, 0, "", "bukan-email", "abc", "pendek", "beda")
    assert len(problems) == 7
    text = " ".join(problems)
    for word in ("Nama", "jenis kelamin", "Usia", "Tempat tinggal", "email", "telepon", "Kata sandi"):
        assert word.lower() in text.lower(), word


@pytest.mark.parametrize("usia, ok", [(1, True), (120, True), (0, False), (121, False), ("abc", False), (None, False), (30.5, False)])
def test_age_must_be_a_whole_number_between_1_and_120(usia, ok):
    _, problems = accounts.validate_registration(**{**GOOD, "usia": usia})
    assert (not any("Usia" in p for p in problems)) is ok


@pytest.mark.parametrize("email", ["a@b", "a b@c.id", "@c.id", "a@.id", "a@c..", "x" * 300 + "@c.id"])
def test_invalid_email_formats_are_rejected(email):
    _, problems = accounts.validate_registration(**{**GOOD, "email": email})
    assert any("email" in p.lower() for p in problems)


def test_password_confirmation_must_match():
    _, problems = accounts.validate_registration(**{**GOOD, "konfirmasi": "lain-lain-1"})
    assert problems == ["Kata sandi dan konfirmasinya tidak sama."]


def test_email_must_be_unique_ignoring_case(seeded):
    with pytest.raises(AccountError, match="sudah terdaftar"):
        register(seeded, email="BUDI@example.COM")


def test_registration_is_rate_limited(store, monkeypatch):
    monkeypatch.setattr(accounts, "MAX_REGISTRATIONS_PER_HOUR", 2)
    register(store, email="a@contoh.id")
    register(store, email="b@contoh.id")
    with pytest.raises(AccountError, match="Terlalu banyak"):
        register(store, email="c@contoh.id")


def test_password_is_stored_only_as_hash(seeded):
    with sqlite3.connect(seeded.path) as con:
        hashes = [r[0] for r in con.execute("SELECT password_hash FROM users")]
    assert hashes and all(x.startswith("pbkdf2_sha256$") for x in hashes)
    assert not any("sandi-aman-1" in x or "RahasiaAdmin1" in x for x in hashes)


# ---------- admin awal ----------


def test_admin_is_seeded_only_when_missing(store):
    first = store.seed_admin("Admin@Contoh.id", "RahasiaAdmin1", must_change=True)
    assert first["role"] == "admin" and first["must_change"] == 1
    assert store.seed_admin("lain@contoh.id", "x") is None
    assert store.count_users("admin") == 1
    assert store.pending_default_admin() == "admin@contoh.id"


def test_pending_default_admin_disappears_after_password_change(store):
    store.seed_admin("admin@ikps.demo", "Admin@IKPS2024", must_change=True)
    store.change_password("admin@ikps.demo", "Admin@IKPS2024", "SandiBaru-2026")
    assert store.pending_default_admin() is None


def test_init_is_idempotent_and_enables_wal(tmp_path):
    db = Store(tmp_path / "x" / "app.db").init()
    db.seed_admin("admin@contoh.id", "RahasiaAdmin1")
    db.init()
    assert db.count_users() == 1
    with db.db() as con:
        assert con.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert con.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_default_db_path(tmp_path, monkeypatch):
    monkeypatch.delenv("IKPS_DB_PATH", raising=False)
    assert accounts.default_db_path(tmp_path) == tmp_path / "storage" / "app.db"
    monkeypatch.setenv("IKPS_DB_PATH", str(tmp_path / "lain.db"))
    assert accounts.default_db_path(tmp_path) == tmp_path / "lain.db"


# ---------- masuk ----------


def test_user_path_accepts_only_users_and_admin_path_only_admins(seeded):
    user, code = seeded.authenticate("budi@example.com", "sandi-aman-1", "user")
    assert code == "ok" and user["last_login"]
    assert seeded.authenticate("budi@example.com", "sandi-aman-1", "admin") == (None, "invalid")
    assert seeded.authenticate("admin@contoh.id", "RahasiaAdmin1", "user") == (None, "invalid")
    assert seeded.authenticate("admin@contoh.id", "RahasiaAdmin1", "admin")[1] == "ok"


def test_email_login_ignores_case_and_surrounding_spaces(seeded):
    assert seeded.authenticate("  BUDI@example.com ", "sandi-aman-1", "user")[1] == "ok"


def test_failures_are_indistinguishable(seeded):
    wrong_pw = seeded.authenticate("budi@example.com", "salah-salah", "user")
    unknown = seeded.authenticate("tidak@ada.id", "salah-salah", "user")
    wrong_path = seeded.authenticate("budi@example.com", "sandi-aman-1", "admin")
    assert wrong_pw == unknown == wrong_path == (None, "invalid")


def test_lockout_after_repeated_failures_even_for_unknown_email(seeded):
    for email in ("budi@example.com", "hantu@contoh.id"):
        for _ in range(accounts.MAX_FAILS - 1):
            assert seeded.authenticate(email, "salah-salah", "user")[1] == "invalid"
        assert seeded.authenticate(email, "salah-salah", "user")[1] == "locked"
        assert seeded.authenticate(email, "sandi-aman-1", "user")[1] == "locked"
        assert seeded.lock_minutes_left(email) >= 1
    assert seeded.locked_emails() == {"budi@example.com", "hantu@contoh.id"}


def test_success_clears_failure_counter(seeded):
    for _ in range(accounts.MAX_FAILS - 1):
        seeded.authenticate("budi@example.com", "salah-salah", "user")
    assert seeded.authenticate("budi@example.com", "sandi-aman-1", "user")[1] == "ok"
    for _ in range(accounts.MAX_FAILS - 1):
        assert seeded.authenticate("budi@example.com", "salah-salah", "user")[1] == "invalid"


def test_lock_expires(seeded):
    for _ in range(accounts.MAX_FAILS):
        seeded.authenticate("budi@example.com", "salah-salah", "user")
    expired = accounts.stamp(accounts.utcnow() - timedelta(minutes=1))
    with seeded.db() as con:
        con.execute("UPDATE login_attempts SET locked_until = ?", (expired,))
    assert seeded.authenticate("budi@example.com", "sandi-aman-1", "user")[1] == "ok"


def test_sql_injection_attempts_are_harmless(seeded):
    assert seeded.authenticate("' OR 1=1 --", "' OR 1=1 --", "user") == (None, "invalid")
    assert seeded.authenticate("budi@example.com' --", "x", "admin") == (None, "invalid")
    user = register(seeded, email="o.brien@example.com", nama="Robert'); DROP TABLE users;--")
    assert user["nama"].startswith("Robert") and seeded.count_users() == 3


# ---------- pengelolaan ----------


def test_manage_active_state_and_inactive_login(seeded):
    seeded.set_active("budi@example.com", False, "admin@contoh.id")
    assert seeded.authenticate("budi@example.com", "sandi-aman-1", "user")[1] == "inactive"
    seeded.set_active("budi@example.com", True, "admin@contoh.id")
    assert seeded.authenticate("budi@example.com", "sandi-aman-1", "user")[1] == "ok"


def test_reset_password_forces_change_and_clears_lock(seeded):
    for _ in range(accounts.MAX_FAILS):
        seeded.authenticate("budi@example.com", "salah-salah", "user")
    seeded.reset_password("budi@example.com", "sementara-99", "admin@contoh.id")
    user, code = seeded.authenticate("budi@example.com", "sementara-99", "user")
    assert code == "ok" and user["must_change"] == 1
    with pytest.raises(AccountError):
        seeded.reset_password("budi@example.com", "pendek", "admin@contoh.id")


def test_unlock_and_delete(seeded):
    for _ in range(accounts.MAX_FAILS):
        seeded.authenticate("budi@example.com", "salah-salah", "user")
    seeded.unlock("budi@example.com", "admin@contoh.id")
    assert seeded.locked_emails() == set()
    seeded.delete_user("budi@example.com", "admin@contoh.id")
    assert seeded.get_user("budi@example.com") is None
    with pytest.raises(AccountError, match="tidak ditemukan"):
        seeded.delete_user("budi@example.com", "admin@contoh.id")


@pytest.mark.parametrize("action", ["set_active", "reset_password", "unlock", "delete_user"])
def test_admin_accounts_cannot_be_managed_from_the_panel(seeded, action):
    args = {
        "set_active": (False, "x"),
        "reset_password": ("sandi-baru-123", "x"),
        "unlock": ("x",),
        "delete_user": ("x",),
    }[action]
    with pytest.raises(AccountError, match="admin"):
        getattr(seeded, action)("admin@contoh.id", *args)
    assert seeded.count_users("admin") == 1


def test_change_password_rules(seeded):
    with pytest.raises(AccountError, match="tidak cocok"):
        seeded.change_password("budi@example.com", "salah", "baru-baru-1")
    with pytest.raises(AccountError, match="berbeda"):
        seeded.change_password("budi@example.com", "sandi-aman-1", "sandi-aman-1")
    with pytest.raises(AccountError, match="minimal"):
        seeded.change_password("budi@example.com", "sandi-aman-1", "pendek")
    seeded.change_password("budi@example.com", "sandi-aman-1", "baru-baru-1")
    assert seeded.authenticate("budi@example.com", "baru-baru-1", "user")[1] == "ok"


# ---------- log, pengaturan, waktu ----------


def test_audit_log_and_settings(seeded):
    seeded.authenticate("budi@example.com", "salah-salah", "user")
    assert "masuk_gagal" in seeded.log_actions()
    assert seeded.count_log("masuk_gagal", 1) == 1
    assert seeded.recent_log(5, action="masuk_gagal")[0]["actor"] == "budi@example.com"
    assert seeded.get_setting("pengumuman", "kosong") == "kosong"
    seeded.set_setting("pengumuman", "A")
    seeded.set_setting("pengumuman", "B")
    assert seeded.get_setting("pengumuman") == "B"


def test_wib_formatting_handles_naive_sqlite_timestamps():
    assert accounts.wib("2026-11-29 17:00:00") == "30/11/2026 00:00 WIB"
    assert accounts.wib("2026-11-29T17:00:00+00:00") == "30/11/2026 00:00 WIB"
    assert accounts.wib(None) == "—"


# ---------- tampilan admin ----------


def test_registrant_table_never_includes_password_hash(seeded):
    frame = admin_view.registrants(seeded.list_users("user"))
    assert list(frame.columns) == admin_view.COLUMNS
    assert not any("hash" in c.lower() or "sandi" in c.lower() for c in frame.columns)
    assert "pbkdf2" not in frame.to_csv()


def test_search_matches_any_column(seeded):
    register(seeded, email="siti@example.com", nama="Siti", tempat_tinggal="Kota Surabaya")
    frame = admin_view.registrants(seeded.list_users("user"))
    assert len(admin_view.search(frame, "surabaya")) == 1
    assert len(admin_view.search(frame, "EXAMPLE.com")) == 2
    assert len(admin_view.search(frame, "")) == 2
    assert admin_view.search(frame, "tidak-ada").empty


def test_csv_export_neutralises_spreadsheet_formulas(seeded):
    register(seeded, email="x@example.com", nama="=HYPERLINK(\"http://jahat\")", tempat_tinggal="+62 abc")
    text = admin_view.to_csv(admin_view.registrants(seeded.list_users("user"))).decode("utf-8-sig")
    assert "'=HYPERLINK" in text and "'+62 abc" in text
    assert admin_view.csv_safe(None) == "" and admin_view.csv_safe("aman") == "aman"


@pytest.mark.parametrize("who", [None, {"role": "user", "email": "budi@example.com"}])
def test_admin_page_refuses_non_admin_before_rendering_anything(monkeypatch, who):
    """Pemeriksaan peran ada di baris pertama render(): sebelum ada elemen halaman yang digambar."""

    class Halt(Exception):
        pass

    class FakeStreamlit:
        def __init__(self):
            self.errors = []

        def error(self, message):
            self.errors.append(message)

        def stop(self):
            raise Halt

        def __getattr__(self, name):
            raise AssertionError(f"st.{name} dipanggil sebelum pemeriksaan peran")

    fake = FakeStreamlit()
    monkeypatch.setattr(admin_view, "st", fake)
    with pytest.raises(Halt):
        admin_view.render(who)
    assert fake.errors == ["Halaman ini hanya untuk admin."]


# ---------- admin demo vs admin dari secrets ----------


def test_retire_demo_admin_only_removes_untouched_demo_account(store):
    store.seed_admin("admin@ikps.demo", "Admin@IKPS2024", must_change=True)
    assert store.retire_demo_admin("admin@ikps.demo") is True
    assert store.count_users("admin") == 0
    assert store.retire_demo_admin("admin@ikps.demo") is False  # tidak ada lagi: tidak galat

    store.seed_admin("admin@ikps.demo", "Admin@IKPS2024", must_change=True)
    store.change_password("admin@ikps.demo", "Admin@IKPS2024", "SandiBaru-2026")
    assert store.retire_demo_admin("admin@ikps.demo") is False  # sudah diganti: tidak disentuh
    assert store.count_users("admin") == 1


def test_secrets_admin_replaces_leftover_demo_admin(tmp_path, monkeypatch):
    """Aplikasi sempat jalan tanpa secrets, lalu secrets diisi: kata sandi demo tidak boleh tetap berlaku."""
    from src import auth

    def fresh_store():
        clear = getattr(auth.store, "clear", None)
        if clear:
            clear()
        return auth.store()

    monkeypatch.setenv("IKPS_DB_PATH", str(tmp_path / "app.db"))
    monkeypatch.setattr(auth, "configured_admin", lambda: None)
    demo = fresh_store()
    assert demo.pending_default_admin() == "admin@ikps.demo"
    assert demo.authenticate("admin@ikps.demo", "Admin@IKPS2024", "admin")[0] is not None

    monkeypatch.setattr(auth, "configured_admin", lambda: ("kepala@instansi.go.id", "RahasiaKuat-2026"))
    real = fresh_store()
    assert real.pending_default_admin() is None
    assert real.get_user("admin@ikps.demo") is None
    assert real.count_users("admin") == 1
    assert real.get_user("kepala@instansi.go.id")["role"] == "admin"
