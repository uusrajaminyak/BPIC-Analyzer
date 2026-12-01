# Antigravity IDE Execution & Verification Plan — Tahap 2

## 1. Guardrails Wajib Tahap 2
1. **ZERO Regression pada Tahap 1**: Seluruh fitur F01–F07 dan seluruh unit test Tahap 1 pada `tests/` wajib tetap lulus 100%. Jangan mengubah nama paket `src/bpic17_analyzer/`.
2. **ZERO Hardcoded Values**: Dilarang menanamkan angka hasil, nama berkas, atau nama aktivitas khusus (BPIC17/Sepsis) pada modul general (`loader.py`, `filters.py`, `discovery.py`, `evaluation.py`, `petri_layout.py`, `simulator.py`).
3. **ZERO Emoji**: Dilarang menggunakan karakter emoji di seluruh UI, tooltip, dialog, log, dan ekspor.
4. **ZERO PySide6 in `core/`**: Seluruh modul baru di `src/bpic17_analyzer/core/` harus 100% dapat diuji headless dengan `pytest`.
5. **ZERO Fake Zero & ZERO Stale Results**: Jika soundness atau metrik kualitas gagal dihitung, tampilkan `N/A` + alasan teknis—jangan ganti dengan `0`, dan jangan biarkan hasil model sebelumnya tersisa di layar.
6. **PM4Py Default Functions Only**: Gunakan fungsi resmi PM4Py (`discover_petri_net_alpha`, `discover_petri_net_inductive(..., noise_threshold=0.0)`, `check_soundness`, `fitness_token_based_replay`, `precision_token_based_replay`, `generalization_tbr`, `simplicity_petri_net`) tanpa menulis ulang rumus evaluasi.
7. **Manual Git Control**: Dilarang menjalankan `git commit`, `git push`, atau mengubah branch Git secara otomatis; seluruh operasi Git dikendalikan manual oleh developer.

## 2. Tahapan Eksekusi Bertahap (Step 0 – Step 6)

### Step 0 — Preflight Check: Environment, Graphviz, & Sepsis Log Inspection
1. Verifikasi virtual environment `.venv` di `E:\Semester 5\Datmin`, cek versi `pm4py`, `PySide6` (termasuk `PySide6.QtSvg`), dan pastikan `dot -V` (Graphviz) tersedia di PATH.
2. Implementasikan dan jalankan `scripts/inspect_sepsis_and_pm4py.py` pada berkas lokal Sepsis Log untuk mencetak:
   * Jumlah case, jumlah event, jumlah aktivitas unik, atribut tersedia, dan tipe `time:timestamp`.
   * Uji panggil singkat `discover_petri_net_alpha` dan `discover_petri_net_inductive(..., noise_threshold=0.0)` + durasi eksekusi masing-masing.
   * Bentuk tipe kembalian eksak `pm4py.check_soundness(net, im, fm)` (apakah tuple `(bool, dict)` atau `bool`) dan keempat fungsi evaluasi pada versi PM4Py lokal.
3. Tampilkan output terminal penuh dan **STOP** menunggu persetujuan sebelum lanjut ke Step 1.

### Step 1 — General-Purpose Filter Engine (`core/filters.py`) & Unit Tests
1. Implementasikan `core/filters.py` (5 tipe filter level case ala Disco + `apply_filter_pipeline` yang mempertahankan durasi asli case pada `case_summary_df`).
2. Tulis `tests/test_filters.py` yang menguji tiap tipe filter, kombinasi multi-filter, preservasi durasi trace utuh, dan skenario 0 case cocok.
3. Jalankan `pytest` (pastikan test Tahap 1 + `test_filters.py` 100% PASS) lalu tunggu konfirmasi.

### Step 2 — Discovery, Evaluation, Layout, & Simulator Core (`core/`)
1. Implementasikan:
   * `core/discovery.py` (Alpha Miner default & Inductive Miner `noise_threshold=0.0` + pengukuran `discovery_time_seconds` eksklusif).
   * `core/evaluation.py` (pembongkaran tuple `check_soundness` yang aman + 4 metrik terisolasi dengan penanganan `N/A`).
   * `core/petri_layout.py` (generator DOT deterministik + `dot -Tjson` parser + fallback layout jika `dot` tidak ada).
   * `core/simulator.py` (`ClassicSemantics` token-game simulator tanpa memutasi model).
2. Tulis `tests/test_discovery_and_evaluation.py` dan `tests/test_simulator_and_layout.py` (termasuk mock/simulasi kegagalan satu metrik untuk memverifikasi keluaran `N/A` bukan `0`, serta uji pembongkaran tuple `(False, {...})` pada `check_soundness`).
3. Jalankan `pytest` hingga 100% PASS, lalu tunggu konfirmasi.

### Step 3 — Integrasi Validasi Headless pada Sepsis Log Asli
1. Implementasikan `tests/test_sepsis_integration.py` (membaca path dari environment variable `SEPSIS_XES_PATH`, otomatis *skip* bila tidak diset).
2. Jalankan pengujian pada Sepsis Log lokal untuk Alpha Miner dan Inductive Miner (`noise_threshold=0.0`).
3. Cetak seluruh hasil aktual (case/event, waktu discovery, jumlah place/transition/arc, status soundness + diagnostik, fitness `log_fitness`, precision, generalization, simplicity) dan catat apabila ada metrik yang lambat atau menghasilkan `N/A`. Tunggu konfirmasi sebelum masuk UI.

### Step 4 — Controller Update & Filter Studio UI
1. Perbarui `services/controller.py` untuk memisahkan `raw_log_ctx` vs `active_log_ctx`, menyimpan `active_filter_rules`, `active_discovery`, dan `active_evaluation` dengan kebijakan anti-stale reset otomatis.
2. Implementasikan `ui/views/filter_studio_view.py` dan perbarui `ui/main_window.py` (rebranding general-purpose **Process Mining Studio**, pemisahan grup sidebar *General Workspace* vs *FBPM Ch.11 Presets*, indikator `Full Log` / `Filtered Subset` + tombol `Reset Filter` di Top Bar).
3. Verifikasi manual bahwa seluruh fitur Tahap 1 pada BPIC17 dan Filter Studio berjalan mulus tanpa error.

### Step 5 — Interactive Petri Net Canvas, Token Simulator, & Evaluation UI (F09–F12)
1. Implementasikan `ui/widgets/petri_canvas.py` (`QGraphicsScene`/`QGraphicsView` interaktif: place, transition berlabel, silent transition `tau`, arc berpanah dinamis saat node di-drag, visualisasi token & double-ring final marking, zoom/pan/fit, klik transisi *enabled* untuk *fire token*, kontrol `Step`/`Auto-Play`/`Reset`, serta ekspor `PNG` dan `SVG`).
2. Implementasikan `ui/views/discovery_view.py` (pemilih Alpha vs Inductive, eksekusi worker `QThreadPool`, strip metadata eksperimen, panel Soundness F11 + 4 Kartu Dimensi Kualitas F12 dengan penanganan `N/A`, serta ekspor laporan metrik CSV).
3. Sambungkan ke `ui/main_window.py` dan uji langsung pada Sepsis Log dan BPIC17.

### Step 6 — Final Documentation, Revision Log, & Demo Readiness
1. Lengkapi `docs/REVISION_LOG_TAHAP1.md` dengan perubahan aktual dan hasil uji ulang BPIC17.
2. Perbarui `README.md` dan `requirements.txt` (mencantumkan prasyarat Graphviz `dot`, cara menjalankan aplikasi untuk BPIC17 maupun Sepsis Log, cara menjalankan `pytest`, dan konfigurasi eksperimen Exercise 11.10).
3. Jalankan seluruh suite `pytest` terakhir kali dan verifikasi seluruh urutan demonstrasi video Tahap 2.