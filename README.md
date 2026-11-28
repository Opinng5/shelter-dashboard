# Dashboard Analisis Karyawan — PT Shelter Indonesia Gemilang

Dashboard Streamlit yang membaca **data bersih** dan **hasil clustering K-Prototypes** dari database
**MySQL (Laragon)**, dan **ikut ter-update otomatis** setiap 60 detik saat isi tabel berubah.
Data bersih dan hasil clustering berasal dari notebook `Praproses_EDA_Clustering_Karyawan.ipynb`.

## Isi folder
| File | Fungsi |
|---|---|
| `app.py` | Aplikasi Streamlit (file yang dijalankan) |
| `core.py` | Membaca dan mengolah data, lalu menyusun tampilan |
| `templates/dashboard.html` | Desain dashboard (layout, warna, grafik) |
| `assets/` | Foto header, logo, dan foto gedung UPN |
| `database/shelter_dashboard.sql` | Struktur dan isi database MySQL (data mentah, data bersih, hasil clustering) |
| `data/DATA_BERSIH_CLUSTERING.xlsx` | Salinan data bersih + hasil clustering, dipakai bila MySQL tidak bisa dihubungi |
| `data/DATABASE_LABOUR_KARYAWAN.xlsx` | Data lama, cadangan terakhir |
| `requirements.txt` | Daftar library |

## 1. Siapkan database MySQL (Laragon)
1. Buka Laragon → **Start All** (MySQL harus menyala).
2. Klik **Database** (HeidiSQL) atau buka phpMyAdmin di `http://localhost/phpmyadmin`.
3. Impor file `database/shelter_dashboard.sql` (±4,3 MB). Mengimpor ulang aman: tabel lama dihapus lalu dibuat lagi. File ini otomatis membuat database
   `shelter_dashboard` dengan isi berikut:

| Tabel / view | Isi |
|---|---|
| `data_karyawan_mentah` | 4.402 baris data asli sebelum praproses (semua kolom teks) |
| `data_karyawan` | 4.402 baris data bersih hasil praproses, sumber utama dashboard |
| `hasil_klaster` | 4.372 baris: klaster tiap karyawan + koordinat PCA (`karyawan_id` → `data_karyawan.id`) |
| `profil_klaster` | 4 baris: nama, profil median, z-score, ciri, dan rekomendasi tiap klaster |
| `evaluasi_k` | Biaya (Elbow) dan silhouette untuk k = 2 sampai 8 |
| `parameter_model` | Pengaturan model (metode, k, gamma, fitur, tanggal acuan, dll.) |
| `validasi_data` | Jumlah baris yang melanggar tiap aturan validasi |
| `kualitas_data` | Tipe nilai, jumlah kosong, dan nilai unik tiap kolom data mentah |
| `v_hasil_klaster` | View gabungan `hasil_klaster` + `data_karyawan` + `profil_klaster` |

4. Kolom `data_karyawan` yang dibaca dashboard: `no`, `nama_lengkap`, `doj`, `site`, `status`, `tipe_kontrak`,
   `end`, `kab_kota`, `posisi`, `tanggal_lahir`, `jenis_kelamin`. Nama kolom ini jangan diubah.

Pengaturan koneksi bawaan: `127.0.0.1:3306`, user `root`, tanpa password, database `shelter_dashboard`.
Bila berbeda, isi `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` di Secrets
(lihat `.streamlit/secrets.toml.example`).

Bila MySQL tidak bisa dihubungi, dashboard otomatis memakai `data/DATA_BERSIH_CLUSTERING.xlsx`
(isinya sama dengan database). Sumber yang sedang dipakai tertulis di bagian bawah dashboard.

## 2. Jalankan di laptop
```bash
pip install -r requirements.txt
streamlit run app.py
```
Browser akan terbuka di `http://localhost:8501`.

## 3. Online-kan gratis (Streamlit Community Cloud)
> Catatan: Streamlit Cloud tidak bisa membaca MySQL Laragon di laptop (`127.0.0.1` di server
> adalah server itu sendiri). Versi online akan memakai `data/DATA_BERSIH_CLUSTERING.xlsx`, kecuali
> `DB_HOST` di Secrets diisi alamat MySQL yang bisa diakses dari internet.

1. Upload seluruh isi folder ini ke repository GitHub baru.
2. Buka https://share.streamlit.io → login dengan GitHub → **Create app**.
3. Pilih repository, branch `main`, file `app.py` → **Deploy**.
4. Dapat link seperti `https://nama-app.streamlit.app` untuk dibagikan ke dosen.

## Cara kerja update otomatis
- Ubah data di tabel `data_karyawan` lewat HeidiSQL / phpMyAdmin (tambah karyawan, ganti status, dll).
- Dalam ±1 menit dashboard mengambil data terbaru tanpa perlu di-refresh.
- Filter yang sedang dipilih (periode, klien, menu) tetap tersimpan saat data diperbarui.
- Waktu refresh bisa diubah lewat Secrets: `REFRESH_SECONDS = 30`.

## Menu
Beranda · Analisis Karyawan · Penempatan Klien (klik baris untuk memfilter dashboard) ·
Perbandingan (dua klien berdampingan) · Data Karyawan (cari dan filter status) ·
**Clustering** (Tahapan · Kualitas Data · EDA Distribusi · EDA Hubungan · Rumus · Penentuan k ·
Profil Klaster · Fitur per Klaster · Status & Rekomendasi) · Rekomendasi.

Halaman Clustering dihitung dari seluruh data, jadi tidak ikut berubah saat filter periode/klien dipilih.
