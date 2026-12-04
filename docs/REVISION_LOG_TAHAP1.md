# Catatan Revisi Tahap 1 menuju Aplikasi General-Purpose (Prasyarat Tahap 2)

## 1. Sumber Masukan & Evaluasi
1. **Catatan Global Dosen**: Aplikasi desktop tidak boleh hanya berfungsi menjawab soal spesifik buku FBPM pada BPIC17, melainkan harus bersifat *general-purpose* seperti referensi Disco—misalnya menyediakan menu penyaringan (*filtering*) yang fleksibel sesuai kebutuhan pengguna terhadap berkas event log XES apa pun.
2. **Evaluasi Internal Tim (UX, Keterbacaan, & Interaktivitas)**:
   - Antarmuka Tahap 1 masih berpusat pada preset latihan Bab 11 di sidebar dan `Case Explorer`.
   - Pada grafik Petri net yang besar, teks dan perpindahan token perlu mudah dibaca, diikuti kamera, serta aman terhadap model yang *unbounded*.

## 2. Daftar Perubahan yang Dilakukan
| Area | Kondisi Tahap 1 | Perubahan pada Tahap 2 | Dampak Fungsional |
| :--- | :--- | :--- | :--- |
| Identitas & Navigasi | Berjudul `BPIC17 Event Log Analyzer` dengan seluruh menu berpusat pada soal Bab 11. | Diubah menjadi **Process Mining Studio** (`v2.0.0`, tetap mempertahankan paket internal `src/bpic17_analyzer/`) dengan sidebar bersih `WORKSPACE` (`Overview`, `Filter Studio`, `Case Explorer`, `Process Discovery`) dan menu `Presets (FBPM Ch.11)` di bagian bawah sidebar. | Pengalaman penggunaan menyerupai mini-Disco yang bersih untuk XES apa pun sambil menjaga 100% akses latihan Tahap 1. |
| Impor & Pemetaan Skema (`F08`) | Peringatan kolom opsional muncul sebagai pop-up pemblokir dan pemetaan kolom kunci tidak ditampilkan eksplisit. | Pop-up pemblokir untuk kolom opsional dihapus (ditampilkan sebagai lencana status non-pemblokir di `Overview`), dan dialog `Attributes` menampilkan **Key Attribute Mapping** (`case:concept:name`, `concept:name`, `time:timestamp`, `lifecycle:transition`, `org:resource`) beserta seluruh kolom terdeteksi. | Impor Sepsis (tanpa `org:resource`) berjalan mulus dan pemetaan atribut kunci dapat diverifikasi langsung dari GUI. |
| Penyaringan Fleksibel (`Filter Studio` & `Case Explorer`) | Filter hanya tersedia sebagai preset terikat pada Exercise 11.7, 11.15, 11.18, 11.22; `Case Explorer` menampilkan opsi BPIC17 secara tetap. | Menambahkan **Filter Studio** (`core/filters.py`, `ui/views/filter_studio_view.py`) dengan 6 tipe aturan dinamis berbasis data aktif, serta memperbarui **Case Explorer** (`ui/views/case_explorer_view.py`) agar menyaring secara dinamis berdasarkan aktivitas log aktif (`Filter by Activity`) dan menyembunyikan subset preset jika belum dijalankan. | Pengguna dapat menyaring event log XES apa pun (BPIC17, Sepsis, dll.) tanpa hard-code sambil mempertahankan durasi asli trace utuh. |
| Manajemen State | Satu `LogContext` statis per file impor. | Pemisahan `raw_log_context` (utuh) dan `active_log_context` (hasil filter) di `services/controller.py` dengan indikator `Full Log` / `Filtered: X / Y cases`, tombol cepat `Reset Filter`, serta kebijakan *anti-stale reset* otomatis saat log/filter/model berubah. | Filter dapat diterapkan dan dikembalikan ke log penuh secara instan tanpa impor ulang file XES, dan hasil model lama tidak pernah tertinggal. |
| Process Discovery, Visualisasi Petri Net, & Evaluasi (`F09`-`F12`) | Hanya tabel data statis tanpa process discovery. | Menambahkan `core/discovery.py` (Alpha Miner default & Inductive Miner `noise_threshold=0.0`), `core/evaluation.py` (`check_soundness` dengan pembongkaran tuple defensif & timeout aman + 4 dimensi kualitas terisolasi berstatus `OK`/`N/A`), `core/petri_layout.py` (Graphviz `dot -Tjson` + fallback BFS), `core/simulator.py` (`ClassicSemantics`), `ui/widgets/petri_canvas.py` (kanvas `QGraphicsScene` terbaca dengan zoom/fit, legenda, PNG/SVG export, Live Token-Game Simulator dengan *Follow* kamera dan batas aman Auto-Play `100` langkah), dan `ui/views/discovery_view.py` (menampilkan waktu discovery eksklusif serta *Initial/Final Marking* eksplisit). | Memenuhi seluruh cakupan Exercise 11.10 sekaligus meningkatkan kejelasan visualisasi model dan marking saat demonstrasi. |

## 3. Bukti Uji Ulang Fitur Tahap 1 (Regresi BPIC17 Pasca-Integrasi Tahap 2)
Diverifikasi ulang setelah seluruh modul Tahap 2 terintegrasi penuh menggunakan `.venv` Python `3.12.5` dan `PM4Py 2.7.23.13`:

- [x] **Seluruh unit test Tahap 1 + Tahap 2** (`test_loader.py`, `test_durations_and_11_7.py`, `test_11_15_and_11_18.py`, `test_11_22.py`, `test_explorer_and_exporter.py`, `test_filters.py`, `test_discovery_and_evaluation.py`, `test_simulator_and_layout.py`, `test_services_and_ui.py`): **40 passed (0 regresi)**.
- [x] **Uji integrasi ulang BPIC17 (`tests/test_bpic17_integration.py` pada `BPI Challenge 2017.xes.gz`)**: **4 passed (0 regresi)**:
  * **Overview**: `31,509` cases, `1,202,267` events, mean cycle time `21.8996` days (median `19.0877` days).
  * **11.7 A**: `31,509` cases.
  * **11.7 B**: `21.8996` days.
  * **11.7 C (`contains O_Accepted`)**: `17,228` cases, mean `18.1343` days.
  * **11.7 D (`contains O_Refused`)**: `3,720` cases, mean `16.8775` days.
  * **11.7 E (`endpoint O_Cancelled`)**: `4,436` cases, mean `23.5104` days (jumlah case cocok eksak dengan `pm4py.filter_end_activities`; selisih tampilan `"23 days"` pada PDF referensi didokumentasikan secara transparan tanpa manipulasi).
  * **11.15 (`W_Assess Potential Fraud` complete >= 2)**: `13` cases.
  * **11.18 (same-resource complete >= 2)**: `3` unique cases (`3` pairs, `0` excluded missing resources).
  * **11.22 (`O_Cancelled` eventually followed by `O_Accepted`)**: `902` / `31,509` cases (`2.8627%`, `0` ties, cocok eksak dengan cross-check PM4Py).
  * **Case Explorer (`EVIDENCE`) & Ekspor CSV (`utf-8-sig`)**: **Berfungsi normal**.
