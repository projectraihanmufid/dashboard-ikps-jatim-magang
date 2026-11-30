# Dashboard Pemantauan IKPS & Prioritas Intervensi Stunting Provinsi Jawa Timur 2024

Aplikasi penelitian untuk membandingkan capaian penanganan stunting pada 29 kabupaten dan 9 kota di Jawa Timur. Indeks eksperimental ini menggunakan sembilan indikator padanan lokal dalam lima dimensi. IKPS resmi diterbitkan oleh BPS.

| Halaman | Yang dapat ditelaah |
| --- | --- |
| Ringkasan eksekutif | Median AMPI, rerata penalti, perubahan peringkat, jumlah daerah di K5, capaian lima dimensi, kedua ujung peringkat, dan frekuensi prioritas. |
| Peta sebaran & profil daerah | Sebaran skor AMPI, lima dimensi, atau sembilan indikator, dengan slicer metrik dan rentang skor. Tampilan 2D dapat diputar ke 3D (prisma ketinggian menurut skor) dan diwarnai sebagai Kelas, Gradasi, atau Heatmap. Pilih daerah di peta untuk membandingkan capaian indikator (%) dengan targetnya. |
| Peringkat, klaster & master plan | Peringkat AMPI, anggota dan profil lima klaster, target skor, serta indikator prioritas pada tiga fase intervensi. |
| Panel admin *(khusus admin)* | Tabel pendaftar (pencarian, unduh CSV), kelola akun, perbarui workbook data, atur pengumuman, dan tinjau log aktivitas. |
| Akun saya | Ganti kata sandi dan lihat data akun sendiri. |

Filter tipe wilayah, Bakorwil, dan klaster menentukan kelompok pembanding. Fokus kabupaten/kota menyorot satu daerah. Median 38 wilayah tetap tersedia saat fokus dipilih.

## Menjalankan aplikasi

Gunakan Python **3.12**. Buka terminal di folder yang memuat `streamlit_app.py`. Buat dan aktifkan lingkungan sesuai sistem operasi.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Linux atau macOS**

```sh
python3.12 -m venv .venv
. .venv/bin/activate
```

Kemudian pasang dependensi dan jalankan server dari folder yang sama.

```sh
python -m pip install -r requirements.txt
streamlit run streamlit_app.py
```

Buka alamat lokal yang ditampilkan di terminal. Aplikasi memakai Streamlit untuk antarmuka, Pandas dan OpenPyXL untuk Excel, PyShp, Shapely, dan pyproj untuk geometri, serta ReportLab untuk laporan PDF. Grafik dan peta digambar dengan HTML, CSS, dan canvas sendiri sehingga sudut membulat, efek sorot, dan tooltip dapat diatur penuh. Data dan geometri dibaca dari repositori. Peta dapat digunakan tanpa layanan peta eksternal atau kunci API.

Untuk Streamlit Community Cloud setelah persetujuan publikasi, pilih repositori dan cabang rilis, isi **Main file path** dengan `streamlit_app.py`, lalu pilih **Python 3.12** di *Advanced settings*. Tema ada di `.streamlit/config.toml`. [Panduan deployment Streamlit](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)

## Masuk, pendaftaran, dan peran

Halaman pertama adalah halaman masuk. Ada dua jalur dan dua peran:

| Peran | Cara mendapatkan akun | Hak akses |
| --- | --- | --- |
| Pengguna | Mendaftar sendiri lewat tab **Daftar**. Akun langsung aktif tanpa persetujuan admin. | Melihat Ringkasan, Peta, dan Peringkat, mengunduh laporan PDF, dan mengganti kata sandi sendiri. Tidak dapat mengubah data. |
| Admin | Tidak dibuat lewat formulir dan tidak bisa ditambah dari aplikasi. Hanya satu admin, dibuat otomatis dari `ADMIN_EMAIL` dan `ADMIN_PASSWORD`. | Semua yang dapat dilihat pengguna, ditambah Panel admin. |

**Jalur Admin tersembunyi.** Pengguna biasa hanya melihat formulir Masuk dan Daftar. Admin mengklik logo di panel kiri halaman masuk (tombol tak terlihat di atas logo) untuk membuka formulir masuk admin; tombol *Kembali ke halaman pengguna* menutupnya lagi.

**Data pendaftaran:** nama lengkap, jenis kelamin (Laki-laki/Perempuan), usia (1–120), tempat tinggal (teks bebas), email (valid dan unik, tanpa membedakan huruf besar/kecil), nomor telepon, serta kata sandi minimal 8 karakter beserta konfirmasinya. Setiap pendaftar menjadi satu baris di tabel `users`, jadi tiga pendaftar berarti tiga akun.

**Panel admin** menampilkan tabel pendaftar (tanpa kolom kata sandi), kotak pencarian, tombol **Unduh CSV**, ringkasan jenis kelamin dan kelompok usia, serta menu kelola akun: nonaktifkan atau aktifkan, buka kunci, atur ulang kata sandi sementara, dan hapus akun pengguna. Pemeriksaan peran dilakukan di sisi server pada setiap halaman, bukan hanya dengan menyembunyikan menu.

### Admin dan kata sandi

Atur admin lewat `.streamlit/secrets.toml` (berkas ini diabaikan Git; contoh ada di `.streamlit/secrets.toml.example`) atau, pada Streamlit Community Cloud, lewat **Settings → Secrets**:

```toml
ADMIN_EMAIL = "admin@instansi.go.id"
ADMIN_PASSWORD = "kata-sandi-yang-kuat"
```

Akun admin dibuat hanya bila belum ada di basis data, sehingga kata sandi yang sudah diganti tidak tertimpa saat aplikasi dimulai ulang. Variabel lingkungan `IKPS_ADMIN_EMAIL` dan `IKPS_ADMIN_PASSWORD` juga dikenali. Bila aplikasi sempat berjalan dalam mode demo lalu secrets diisi, admin demo yang kata sandinya belum diganti dihapus otomatis saat aplikasi dimulai ulang; admin yang sudah mengganti kata sandinya tidak disentuh (untuk memulai dari nol, hapus `storage/app.db`).

**Mode demo.** Bila `ADMIN_EMAIL` dan `ADMIN_PASSWORD` belum diisi, aplikasi membuat admin sementara `admin@ikps.demo` / `Admin@IKPS2024` dan menampilkannya di halaman masuk admin supaya mudah dicoba. Petunjuk itu hanya muncul di mode demo dan hilang setelah kata sandi diganti; admin demo wajib menggantinya saat pertama masuk. Untuk publikasi, **isi secrets sebelum aplikasi dibuka ke publik**.

### Penyimpanan dan keamanan

Akun disimpan di SQLite `storage/app.db` (tabel dibuat otomatis bila belum ada, mode WAL, `foreign_keys` aktif). Lokasi dapat diubah dengan `IKPS_DB_PATH`. Untuk mengulang dari awal, hapus berkas itu.

- Kata sandi disimpan sebagai hash PBKDF2-HMAC-SHA256 (600.000 iterasi) dengan *salt* acak; kata sandi asli tidak pernah disimpan atau ditampilkan.
- Semua kueri SQL berparameter. Pesan gagal masuk selalu sama (*Email atau kata sandi salah*), baik untuk email tidak dikenal maupun kata sandi keliru.
- Akun terkunci 10 menit setelah 5 kali gagal masuk, pendaftaran dibatasi per jam, dan sesi berakhir setelah satu jam tanpa aktivitas.
- Masuk, keluar, pendaftaran, dan perubahan akun atau data tercatat di log aktivitas. Ekspor CSV meniadakan awalan rumus (`=`, `+`, `-`, `@`) agar aman dibuka di Excel.
- `app.db`, `storage/`, dan `.streamlit/secrets.toml` ada di `.gitignore`, jadi data pendaftar dan kredensial tidak ikut terunggah ke GitHub.

> Catatan penyimpanan: `storage/` dan `data/backup/` berada di server aplikasi. Pada Streamlit Community Cloud berkas lokal dapat kembali ke kondisi awal saat aplikasi dimulai ulang atau tidur lama, sehingga akun pendaftar dan data unggahan bisa hilang (admin tetap dibuat ulang dari secrets). SQLite cocok untuk uji coba dan skala kecil; bila pendaftar harus bertahan lama, pindahkan `IKPS_DB_PATH` ke penyimpanan persisten atau gunakan basis data eksternal (mis. Postgres terkelola).

## Laporan PDF

Tombol **Unduh laporan PDF** ada di bilah samping, tepat di bawah filter wilayah, dan tersedia bagi pengguna maupun admin. Isinya mengikuti filter yang sedang aktif: ringkasan angka, capaian dimensi, sebaran klaster, peta skor statis, lima skor tertinggi dan terendah, tabel peringkat lengkap, capaian indikator terhadap target (untuk daerah fokus bila dipilih), profil klaster, dan master plan. PDF dibuat di server dengan ReportLab, tanpa layanan eksternal.

## Mengganti data lewat Panel admin

Admin dapat mengunggah workbook `.xlsx` dengan tujuh sheet dan kolom yang sama persis seperti workbook aktif (tombol **Unduh workbook aktif** dapat dipakai sebagai templat). Dashboard menampilkan nilai yang tertulis di workbook, jadi kolom turunan harus ikut dihitung ulang:

| Kolom | Rumus yang diperiksa |
| --- | --- |
| `Skor_Normalisasi` | nilai analisis ÷ target × 100, maksimum 100 |
| `Skor_Dimensi` | rerata skor normalisasi indikator pada dimensi itu |
| `Penalti_AMPI` | varians antardimensi ÷ rerata dimensi |
| `Skor_AMPI` | rerata dimensi dikurangi penalti |
| `Rank_AMPI` | urutan `Skor_AMPI` dari tertinggi |

Ketidaksesuaian ditampilkan sebagai peringatan (tidak memblokir). Format yang salah (sheet atau kolom hilang, jumlah baris bukan 38 daerah × 9 indikator, wilayah tidak cocok dengan peta) ditolak dengan alasan yang jelas. Saat ini workbook harus berisi tahun 2024, 38 daerah, dan sembilan indikator; menambah tahun atau indikator baru memerlukan perubahan aturan pemeriksaan di `src/data_loader.py`. Klaster K1 sampai K5, `Gap_Prioritas`, dan master plan berasal dari analisis K-Means/PCA di luar aplikasi, sehingga harus sudah ada di workbook yang diunggah.

## Peta 2D/3D

Slicer **Metrik** memilih AMPI, salah satu dari lima dimensi, atau salah satu indikator. **Rentang skor** meredupkan daerah di luar rentang. Bilah alat pada peta mengatur tampilan **2D / 3D** (transisi beranimasi), gaya warna **Kelas / Gradasi / Heatmap**, serta zoom. Seret untuk memutar saat 3D, arahkan kursor untuk melihat tooltip, dan klik daerah untuk memfokuskan profilnya. Daftar tombol daerah di bawah peta tersedia untuk pengguna keyboard. Animasi dihentikan bila sistem meminta *reduced motion*.

## Data dan interpretasi

| Berkas | Isi dan kegunaan |
| --- | --- |
| `data/ikps_jatim_2024.xlsx` | Ekstrak tujuh tabel dari workbook penelitian 2024. Mencakup wilayah, referensi dan capaian indikator, skor dimensi, indeks wilayah, prioritas gap, serta master plan klaster. |
| `assets/geometri/jatim.*` | Batas 38 kabupaten/kota dari lampiran proyek. Kelima komponen SHP, SHX, DBF, PRJ, dan CPG dipasangkan. Geometri dicocokkan ke workbook melalui tipe dan nama wilayah. |

Skor utama memakai normalisasi terhadap target pada skala 0–100. Rerata lima dimensi berbobot setara menjadi skor aritmetik. AMPI menguranginya dengan penalti sebesar varians populasi antardimensi dibagi rerata tersebut. PCA digunakan untuk bobot prioritas gap. Aplikasi membaca hasil analisis yang tersimpan dan hanya menghitung ringkasan kelompok untuk tampilan. Winsorization digunakan pada analisis sensitivitas penelitian.

Data indikator berasal dari `Data_Kesehatan_Jatim_2024.xlsx`. Capaian Persalinan merupakan estimasi. Satu nilai mentah Persalinan Kabupaten Pasuruan kosong dan nilai analisisnya memakai median 78%. Observasi Imunisasi yang diestimasi belum teridentifikasi. Median wilayah memakai bobot setara per daerah. Pengelompokan Bakorwil mengikuti notebook dan masih memerlukan verifikasi resmi. Roadmap merupakan usulan penelaahan intervensi.

Cakupan indikator menggunakan definisi lokal dan belum mencakup MP-ASI maupun dimensi pangan resmi. Analisis hanya mencakup tahun 2024. **Status publikasi** masih menunggu konfirmasi hak redistribusi data penelitian dan batas wilayah, termasuk ketentuan atribusinya. Metadata asal belum mencantumkan lisensi yang dapat digunakan sebagai dasar publikasi.
