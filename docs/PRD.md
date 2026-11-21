# Product Requirements Document (PRD) — BPIC17 Event Log Analyzer

## 1. Ringkasan Produk
* **Nama Aplikasi**: BPIC17 Event Log Analyzer
* **Tipe Produk**: Aplikasi GUI Desktop mandiri (Windows 64-bit) berbasis Python, PM4Py, dan PySide6.
* **Konteks Proyek**: Proyek Kelompok Tahap 1 (4 mahasiswa) — Analisis Event Log BPI Challenge 2017 untuk menjawab Latihan Bab 11 *Fundamentals of Business Process Management* (FBPM).
* **Tujuan Utama**: Membangun perangkat lunak desktop berstandar *production-grade* yang memuat berkas XES secara dinamis, menghitung delapan jawaban latihan wajib pada level case tanpa *hardcoded answers*, menampilkan bukti kasus (*case evidence*) beserta penjelasan aturan filter, serta mengekspor ringkasan jawaban dan daftar kasus terpilih ke format CSV.

## 2. Target Pengguna & Konteks Evaluasi
* **Pengguna Utama**: Tim pengembang (4 mahasiswa) dan dosen penguji pada demonstrasi serta evaluasi proyek.
* **Kebutuhan Kritis Saat Demonstrasi**:
  * Aplikasi dibuka dan dijalankan langsung tanpa memodifikasi source code maupun menjalankan sel notebook.
  * Mampu memuat dataset resmi BPI Challenge 2017 (`.xes` maupun `.xes.gz`) berukuran ratusan megabyte (31.509 traces, 1.202.267 events) secara responsif tanpa membekukan antarmuka.
  * Mampu memuat log sintetis `.xes` untuk membuktikan penanganan *edge cases* secara langsung saat presentasi.
  * Setiap angka hasil dapat ditelusuri sampai ke daftar Case ID dan urutan event pemicunya di Case Explorer.

## 3. Ruang Lingkup Produk

### 3.1 Cakupan Wajib (In-Scope — 100% Bobot Rubrik)
1. **F01 — Impor & Validasi Event Log XES**: Pemilihan berkas `.xes` / `.xes.gz` melalui dialog file native Windows, pembacaan melalui PM4Py, validasi kolom inti, deteksi atribut opsional, dan penanganan error informatif.
2. **F02 — Event Log Overview & Statistika Dasar**: Total unique cases, total events, rentang waktu log, frekuensi aktivitas, rata-rata cycle time (dalam hari beserta ketelitian), dan tabel daftar seluruh case beserta durasinya yang dapat dicari.
3. **F03 — Analisis Exercise 11.7 (A–E)**:
   * **11.7 A**: Jumlah keseluruhan unique cases.
   * **11.7 B**: Rata-rata cycle time seluruh cases (dalam hari).
   * **11.7 C**: Successful cases (aturan `contains`: memuat >= 1 event `O_Accepted`) dan rata-rata cycle time-nya.
   * **11.7 D**: Unsuccessful cases (aturan `contains`: memuat >= 1 event `O_Refused`) dan rata-rata cycle time-nya.
   * **11.7 E**: Canceled cases (aturan `endpoint`: event **terakhir** pada trace adalah `O_Cancelled`) dan rata-rata cycle time-nya.
4. **F04 — Analisis Exercise 11.15**: Jumlah dan daftar case di mana `W_Assess Potential Fraud` memiliki minimal 2 kejadian berstatus `complete` berdasarkan `lifecycle:transition`.
5. **F05 — Analisis Exercise 11.18**: Jumlah dan daftar case di mana `W_Assess Potential Fraud` memiliki minimal 2 kejadian berstatus `complete` oleh `org:resource` yang identik dan teridentifikasi (nilai kosong/`UNKNOWN` dikecualikan secara eksplisit).
6. **F06 — Analisis Exercise 11.22**: Jumlah dan persentase case (level trace) di mana `O_Cancelled` terjadi sebelum `O_Accepted` pada posisi lebih akhir (`eventually follows`, tidak harus bersebelahan), dengan denominator ditampilkan eksplisit beserta pasangan event bukti.
7. **F07 — Case Explorer, Jejak Analisis, & Ekspor CSV**: Pencarian dan inspeksi trace lengkap dengan penyorotan event bukti, kotak metadata aturan filter pada setiap hasil, tombol Reset/Re-run tanpa membuka file ulang, dialog About (versi environment), dan ekspor CSV (ringkasan jawaban dan daftar case terpilih).
8. **Pengujian & Dokumentasi**: Unit test berbasis log sintetis untuk seluruh skenario *edge cases* wajib, validasi pada BPIC17, README, panduan instalasi, dan `requirements.txt`.

### 3.2 Pengecualian Eksplisit (Out-of-Scope)
* **Dilarang keras**: Implementasi algoritma process discovery seperti Alpha Miner, Heuristics Miner, Inductive Miner, dan Petri net discovery.
* **Dilarang keras**: Angka jawaban *hardcoded*, arsitektur web (HTTP server/browser frontend), atau database eksternal.
* **Ditunda (Opsional Bagian 12)**: Analisis fast/slow cases (< 45 hari vs >= 45 hari), grafik distribusi, generic filter builder, laporan PDF otomatis, dan visualisasi DFG sederhana tidak dimasukkan sebelum seluruh cakupan wajib lulus pengujian 100%.

## 4. Kriteria Keberhasilan & Pemetaan Rubrik Penilaian

| Komponen Penilaian | Bobot | Indikator Keberhasilan Produk |
| :--- | :---: | :--- |
| Import & Overview (`F01`, `F02`) | 10% | Impor BPIC17 via PM4Py sukses, atribut terdeteksi, ringkasan tampil akurat, UI tetap responsif. |
| Exercise 11.7 (`F03`) | 30% | Kelima sub-soal (A–E) dan mean cycle time (hari) dihitung benar dengan pemisahan tegas `contains` vs `endpoint`. |
| Exercise 11.15 (`F04`) | 15% | Repeated complete sesuai `lifecycle:transition`; bukti kasus dan event pemicu tampil. |
| Exercise 11.18 (`F05`) | 15% | Same-resource complete sesuai definisi; resource kosong/`UNKNOWN` dikecualikan; bukti tampil. |
| Exercise 11.22 (`F06`) | 10% | Eventual ordering level case, count, persentase + denominator eksplisit, dan pasangan bukti tampil. |
| Case Explorer & Ekspor (`F07`) | 10% | Keterlacakan seluruh hasil ke trace kasus serta ekspor CSV ringkasan dan daftar case berfungsi. |
| Pengujian & Dokumentasi | 10% | Seluruh skenario *edge case* lulus uji unit, hasil reproduktif saat muat ulang, dokumentasi lengkap. |
| **TOTAL** | **100%** | |

## 5. Pembagian Peran Tim (4 Mahasiswa)
* **Anggota 1**: Parsing XES (`core/loader.py`), validasi skema, kontrak data (`core/models.py`), dan Overview (`core/overview.py`).
* **Anggota 2**: Perhitungan durasi case (`core/durations.py`) dan analisis Exercise 11.7 A–E (`core/analyzers/ex11_7.py`).
* **Anggota 3**: Analisis Exercise 11.15, 11.18, dan 11.22 (`core/analyzers/ex11_15.py`, `ex11_18.py`, `ex11_22.py`).
* **Anggota 4**: Concurrency/controller (`services/`), Case Explorer (`core/explorer.py`), ekspor CSV (`core/exporter.py`), dan integrasi seluruh GUI PySide6 (`ui/`).
* Seluruh anggota wajib berkontribusi pada pengujian unit, validasi BPIC17, dokumentasi laporan, dan memahami alur aplikasi secara menyeluruh.