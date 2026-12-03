# PRD & SRS Tahap 2 — General-Purpose Process Mining Desktop (Process Discovery & Evaluation)

## 1. Tujuan Pengembangan Tahap 2
* **Lanjutan Aplikasi Tahap 1**: Memperluas aplikasi desktop Python + PM4Py + PySide6 yang sudah berjalan pada root `E:\Semester 5\Datmin` menjadi perangkat lunak *general-purpose process mining* (terinspirasi alur kerja Disco), bukan membuat aplikasi terpisah.
* **Prasyarat Revisi Tahap 1 (10% Rubrik)**:
  1. Mempertahankan seluruh fungsionalitas Tahap 1 pada BPIC17 (F01–F07: Exercise 11.7 A–E, 11.15, 11.18, 11.22, Case Explorer, CSV Export) tanpa regresi.
  2. Mengubah identitas UI dan alur kerja menjadi *general-purpose* (dapat memproses berkas `.xes` / `.xes.gz` apa pun tanpa hard-code nama berkas maupun nama aktivitas).
  3. Menambahkan **Filter Studio (General-Purpose Filter ala Disco)** yang dinamis dan meningkatkan interaktivitas antarmuka.
* **Target Inti Tahap 2 — Exercise 11.10 (FBPM, Dumas dkk.)**:
  * Melakukan *process discovery* pada **Sepsis Cases - Event Log** menggunakan **Alpha Miner** (default) dan **Inductive Miner** (`noise_threshold=0.0`) via PM4Py.
  * Menampilkan **Petri Net interaktif** (place, transition, arc, initial & final marking) dengan **Live Token-Game Simulator**, kontrol zoom/fit, dan ekspor PNG/SVG.
  * Mengevaluasi **Correctness (Soundness)** dan **4 Dimensi Kualitas Model** (*fitness, precision, generalization, simplicity*) menggunakan fungsi bawaan PM4Py parameter default.

## 2. Dataset & Protokol Eksperimen Wajib
* **Dataset Pengujian Utama**: Sepsis Cases - Event Log (4TU.ResearchData: `https://data.4tu.nl/articles/dataset/Sepsis_Cases_-_Event_Log/12707639`, alias `http://tinyurl.com/SepsisLog`).
* **Protokol Konsistensi Eksperimen**:
  1. Memuat Sepsis Log melalui pemilih berkas XES di GUI (`.xes` / `.xes.gz`), menampilkan jumlah case, event, aktivitas unik, dan atribut utama, serta memvalidasi pemetaan `case:concept:name`, `concept:name`, dan `time:timestamp`.
  2. Menggunakan event log aktif, urutan kanonik event, dan preprocessing yang **identik** untuk Alpha Miner maupun Inductive Miner.
  3. Baseline parameter: **Alpha Miner** dengan pengaturan default dan **Inductive Miner** dengan `noise_threshold = 0.0`.
  4. Mengutamakan seluruh Sepsis Log; bila satu eksperimen tidak dapat diselesaikan, subset berbasis case (melalui Filter Studio) boleh dipakai sebagai eksperimen pengganti dengan label subset eksplisit dan harus identik pada kedua algoritma.
  5. Mencatat metadata eksperimen untuk setiap eksekusi: jumlah case/event dievaluasi, status filter (Full Log vs Filtered Subset), parameter algoritma, versi PM4Py, dan **waktu discovery** (dalam detik, **tidak termasuk** waktu impor dan waktu render visualisasi).

## 3. Kebutuhan Fungsional Tambahan (`FR-13` s.d. `FR-20`)

| ID | Fitur | Deskripsi Kebutuhan | Kriteria Penerimaan |
| :--- | :---: | :--- | :--- |
| `FR-13` | Revisi T1 / General | **Filter Studio (ala Disco)**: Menyediakan penyusun filter level case dinamis berbasis atribut log aktif (*Contains/Exclude Activity*, *Endpoints Start/End*, *Follower Eventually/Directly Follows*, *Rework & Optional Same-Resource*, dan *Case Duration Range*). Filter menghasilkan `Active Working Log` yang dipakai bersama oleh Overview, Case Explorer, dan Process Discovery, dengan tombol *Reset to Full Log*. | Dropdown aktivitas/lifecycle/resource terisi dinamis dari file XES apa pun (BPIC17, Sepsis, sintetis); status `Full Log` vs `Filtered Subset` tampil jelas di Top Bar. |
| `FR-14` | F08 | **Impor & Status Log General-Purpose**: Menggunakan ulang F01–F02 untuk membuka `.xes` / `.xes.gz` apa pun, menampilkan ringkasan case, event, jumlah aktivitas unik, atribut kunci, dan pesan error informatif saat file tidak valid. | Sepsis Log dan BPIC17 terbaca mulus lewat GUI tanpa modifikasi kode; file rusak ditolak aman. |
| `FR-15` | F09 | **Process Discovery (PM4Py)**: Menjalankan **Alpha Miner** (default) atau **Inductive Miner** (`noise_threshold=0.0`) satu model pada satu waktu melalui GUI pada `Active Working Log` yang sama, menghasilkan `(net, im, fm)`, statistik struktur (`places`, `transitions`, `silent_transitions`, `arcs`), dan durasi discovery eksklusif. | Kedua algoritma berjalan di background thread via PM4Py; mengganti algoritma/menjalankan ulang langsung mengosongkan hasil model sebelumnya agar tidak terjadi data basi. |
| `FR-16` | F10 | **Visualisasi Petri Net Interaktif (Opsi B)**: Merender `net`, `im`, dan `fm` sebagai graf interaktif berbasis `QGraphicsScene` dengan tata letak Graphviz (`dot -Tjson`): place, transition berlabel, silent transition (`tau`), arc berpanah, dan indikator initial/final marking terbaca jelas; mendukung *zoom*, *pan*, *fit-to-view*, *drag node*, klik inspeksi detail node, serta ekspor gambar **PNG dan SVG**. | Node dapat digeser dengan arc mengikuti otomatis; hasil ekspor PNG dan SVG valid dan terbaca jelas. |
| `FR-17` | F10+ | **Live Token-Game Simulator**: Menyediakan simulasi eksekusi Petri net interaktif langsung di kanvas menggunakan `ClassicSemantics` resmi PM4Py (`enabled_transitions` & `execute`): menyorot transisi *enabled*, memungkinkan klik transisi untuk *fire token*, kontrol `Step`, `Auto-Play`, `Pause`, `Reset to Initial Marking`, log riwayat *firing*, dan indikator tercapainya *final marking*. | Simulasi hanya mengubah salinan `current_marking` (tidak memutasi `net`/`im`/`fm`); aman untuk transisi berlabel maupun silent (`tau`). |
| `FR-18` | F11 | **Pemeriksaan Correctness (Soundness)**: Memanggil `pm4py.check_soundness(net, im, fm)` melalui GUI. Membongkar tipe kembalian (baik boolean maupun tuple `(bool, diagnostics)`) secara aman; menampilkan status `Sound`, `Not Sound`, atau `N/A` beserta diagnostik/penyebab bila tersedia. | Tuple hasil PM4Py tidak pernah keliru dievaluasi sebagai `True`; jika gagal, tampil `N/A` + alasan teknis, bukan crash. |
| `FR-19` | F12 | **Evaluasi 4 Dimensi Kualitas Model**: Memanggil fungsi bawaan PM4Py parameter default pada log aktif dan model aktif: `pm4py.fitness_token_based_replay` (tampilkan `log_fitness`), `pm4py.precision_token_based_replay`, `pm4py.generalization_tbr`, dan `pm4py.simplicity_petri_net`. | Setiap metrik dievaluasi terisolasi (gagalnya satu metrik tidak menggagalkan metrik lain); kegagalan tampil sebagai `N/A` + penyebab, **dilarang** diganti angka `0`. |
| `FR-20` | F11–F12 | **Ekspor Laporan Eksperimen**: Menyediakan ekspor ringkasan hasil discovery, metadata eksperimen (jumlah case/event, status subset, parameter, versi PM4Py, waktu discovery), status soundness, dan keempat metrik kualitas ke format CSV/JSON untuk bahan dokumentasi dan video demo. | File ekspor mencatat versi PM4Py dan seluruh angka/status (`N/A` bila gagal) secara akurat. |

## 4. Kebutuhan Non-Fungsional & Batasan Kritis Tahap 2
* **Satu Model pada Satu Waktu**: Aplikasi tidak diwajibkan membuat tabel/fitur perbandingan antarmodel di dalam GUI.
* **Anti-Stale Result Policy**: Saat pengguna memuat log baru, mengubah filter di Filter Studio, atau menjalankan discovery model baru, seluruh hasil visualisasi, soundness, dan 4 metrik sebelumnya **wajib langsung dibersihkan** (tidak boleh menampilkan sisa angka model lama apabila eksekusi baru gagal).
* **No Custom Formula / No Parameter Tuning**: Dilarang menulis ulang algoritma discovery atau rumus evaluasi kualitas secara manual; seluruh kalkulasi wajib memanggil fungsi resmi PM4Py parameter default (kecuali `noise_threshold=0.0` pada Inductive Miner).
* **Zero-Emoji & Clean Enterprise UI**: Tetap mempertahankan aturan bebas emoji total dari Tahap 1.
* **Strict Core Isolation**: Seluruh modul baru di `src/bpic17_analyzer/core/` (`filters.py`, `discovery.py`, `evaluation.py`, `petri_layout.py`, `simulator.py`) dilarang mengimpor `PySide6`.
* **Non-Blocking Concurrency**: Discovery, ekstraksi layout Graphviz, pemeriksaan soundness, dan perhitungan 4 metrik wajib berjalan di `QThreadPool`/`QRunnable` dengan indikator status/progres dan tombol pembatalan/perlindungan eksekusi ganda.

## 5. Pemetaan Rubrik Penilaian Tahap 2

| Komponen Penilaian | Bobot | Pemenuhan di Aplikasi |
| :--- | :---: | :--- |
| Revisi Tahap 1 & integrasi aplikasi general-purpose | 10% | Filter Studio ala Disco, rebranding general-purpose, `docs/REVISION_LOG_TAHAP1.md`, regresi BPIC17 100% lulus. |
| Implementasi Alpha Miner & Inductive Miner | 25% | Modul `core/discovery.py` + panel F09 dengan baseline konsisten dan pencatatan waktu discovery eksklusif. |
| Visualisasi Petri net dan marking | 15% | Kanvas interaktif `QGraphicsScene` + Graphviz layout + Token-Game Simulator + ekspor PNG/SVG. |
| Pemeriksaan soundness | 10% | `pm4py.check_soundness` dengan pembongkaran tuple aman + diagnostik + penanganan `N/A`. |
| Empat dimensi kualitas model & interpretasi | 20% | 4 fungsi resmi PM4Py terisolasi + `N/A` jujur + tooltip/ringkasan definisi metrik untuk membantu interpretasi. |
| Demonstrasi Exercise 11.10, pengujian & dokumentasi | 20% | Unit test sintetis + uji integrasi Sepsis + dokumentasi lengkap untuk video demo YouTube on-camera. |
| **TOTAL** | **100%** | |