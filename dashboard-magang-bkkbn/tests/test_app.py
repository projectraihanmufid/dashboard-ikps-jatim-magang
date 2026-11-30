from pathlib import Path
import pandas as pd


def test_project_files_and_modules_exist():
    required_paths = [
        "streamlit_app.py",
        "requirements.txt",
        "data/ikps_jatim_2024.xlsx",
        "assets/geometri/jatim.shp",
        "assets/geometri/jatim.dbf",
        "assets/geometri/jatim.shx",
        "src/config.py",
        "src/data_loader.py",
        "src/geo.py",
        "src/filters.py",
        "src/charts.py",
        "src/map_view.py",
        "src/overview.py",
        "src/plans.py",
        "src/profiles.py",
        "src/ranks.py",
        "src/components.py",
        "src/accounts.py",
        "src/auth.py",
        "src/brand.py",
        "src/login_view.py",
        "src/account_view.py",
        "src/admin_view.py",
        "src/report.py",
        "src/report_view.py",
        "src/scales.py",
        "assets/style.css",
        "assets/map.html",
        "assets/map.css",
        "assets/map.js",
    ]
    for file_path in required_paths:
        assert Path(file_path).exists(), f"File {file_path} tidak ditemukan"


def test_dataset_ikps_readable():
    df = pd.read_excel("data/ikps_jatim_2024.xlsx")
    assert not df.empty, "Dataset ikps_jatim_2024.xlsx kosong"
    assert len(df.columns) > 1, "Kolom dataset tidak valid"


def test_gitignore_protects_database_and_secrets():
    lines = {line.strip() for line in Path(".gitignore").read_text(encoding="utf-8").splitlines()}
    assert "app.db" in lines, "app.db harus diabaikan Git"
    assert ".streamlit/secrets.toml" in lines, "secrets.toml harus diabaikan Git"
    assert "storage/" in lines, "folder storage/ harus diabaikan Git"
    assert Path(".streamlit/secrets.toml.example").exists()
    assert "ADMIN_PASSWORD" in Path(".streamlit/secrets.toml.example").read_text(encoding="utf-8")
