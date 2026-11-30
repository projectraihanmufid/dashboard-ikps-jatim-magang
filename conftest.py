# Berkas ini membuat pytest menambahkan folder proyek ke sys.path sehingga paket `src` dapat diimpor.
import pytest

from src import accounts


@pytest.fixture(autouse=True)
def fast_hashing(monkeypatch):
    """Iterasi PBKDF2 diturunkan selama pengujian supaya tes cepat; kekuatan produksi diatur di accounts.ITERATIONS."""
    monkeypatch.setattr(accounts, "ITERATIONS", 1_000)
