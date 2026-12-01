# Arsitektur, Spesifikasi Teknis & Desain UI Tahap 2

## 1. Prinsip Integrasi pada Codebase `E:\Semester 5\Datmin`
* **Pertahankan nama paket Python `src/bpic17_analyzer/`** agar seluruh import, unit test Tahap 1, dan entry point tetap stabil tanpa refactor destruktif.
* **Perluas di level aplikasi & UI**: Judul jendela, sidebar, dan branding diubah menjadi **Process Mining Studio** (general-purpose).
* **Pemisahan `raw_log_ctx` vs `active_log_ctx` di `AppStateController`**:
  * `raw_log_ctx: Optional[LogContext]` — log utuh hasil impor berkas XES (tidak pernah dimutasi).
  * `active_log_ctx: Optional[LogContext]` — log kerja aktif (default menunjuk ke `raw_log_ctx`; berubah ketika pengguna menerapkan filter di **Filter Studio**).
  * `active_filter_rules: list[FilterRule]` — daftar aturan filter aktif yang ditampilkan sebagai konteks di Top Bar dan metadata eksperimen.
  * `active_discovery: Optional[DiscoveryResult]` — menyimpan model Petri net aktif (hanya satu model pada satu waktu).
  * `active_evaluation: Optional[EvaluationResult]` — menyimpan hasil soundness dan 4 metrik untuk `active_discovery`.
  * Setiap kali `raw_log_ctx`, `active_log_ctx`, atau `active_discovery` berubah, state turunan di bawahnya (`active_discovery`, `active_evaluation`, cache hasil) **wajib langsung di-reset ke `None`**.

## 2. Modul Core Baru (`src/bpic17_analyzer/core/` — ZERO `PySide6`)

### 2.1 `core/filters.py` — General-Purpose Filter Engine (ala Disco)
Menerapkan pipeline filter level case pada `raw_log_ctx` secara berurutan (AND logic antar filter aktif) tanpa pernah memotong event trace (durasi asli case pada `case_summary_df` selalu terjaga):
* **`FilterRule` (dataclass)**: `rule_id: str`, `rule_type: Literal["activity_contains", "activity_exclude", "endpoints", "follower", "rework", "duration"]`, `enabled: bool`, `params: dict[str, Any]`, `summary: str`.
* **5 Tipe Filter Dinamis**:
  1. `activity_contains` / `activity_exclude`: Memilih atau mengecualikan case yang memuat aktivitas tertentu (atau resource tertentu).
  2. `endpoints`: Memilih case berdasarkan himpunan `start_activity` dan/atau `end_activity` pada urutan kanonik.
  3. `follower`: Memilih case berdasarkan relasi `eventually_follows` (`i < j`) atau `directly_follows` (`j == i + 1`) antara aktivitas A dan B.
  4. `rework`: Memilih case di mana aktivitas target muncul minimal `min_count` kali, dengan opsi filter `lifecycle_value` (misalnya `complete` atau semua) serta opsi `same_resource: bool` (tetap mengecualikan `NaN`/`""`/`"UNKNOWN"`).
  5. `duration`: Memilih case dengan `duration_days` dalam rentang `[min_days, max_days]`.
* **`apply_filter_pipeline(raw_ctx: LogContext, rules: list[FilterRule]) -> tuple[LogContext, FilterExecutionSummary]`**:
  * Mengembalikan `LogContext` baru yang membangun ulang `events_df` (hanya berisi trace lengkap dari `case_id` terpilih), `case_summary_df` (diambil langsung dari `raw_ctx.case_summary_df` untuk menjaga durasi utuh), dan `case_row_slices` yang valid untuk Case Explorer.
  * Menangani hasil 0 case secara aman tanpa crash (menampilkan peringatan eksplisit di UI).

### 2.2 `core/discovery.py` — Process Discovery Engine (F09)
* **`DiscoveryResult` (dataclass)**:
  * `algorithm: Literal["alpha", "inductive"]`
  * `algorithm_label: str` (`"Alpha Miner (Default)"` / `"Inductive Miner (noise_threshold=0.0)"`)
  * `parameters: dict[str, Any]` (`{}` untuk Alpha; `{"noise_threshold": 0.0}` untuk Inductive)
  * `net: Any` (`pm4py.objects.petri_net.obj.PetriNet`)
  * `initial_marking: Any` (`Marking`)
  * `final_marking: Any` (`Marking`)
  * `discovery_time_seconds: float` — diukur ketat dengan `time.perf_counter()` **hanya** membungkus panggilan fungsi discovery PM4Py (tidak termasuk impor maupun render).
  * `evaluated_case_count: int`, `evaluated_event_count: int`, `is_filtered_subset: bool`, `filter_description: str`
  * `pm4py_version: str`
  * `place_count: int`, `transition_count: int`, `silent_transition_count: int`, `arc_count: int`
  * `activity_frequencies: dict[str, int]` (frekuensi aktivitas dari log aktif untuk tooltip inspeksi node di graf)
* **Fungsi Inti**:
  * `discover_alpha(log_ctx: LogContext, is_filtered: bool, filter_desc: str) -> DiscoveryResult`: memanggil `pm4py.discover_petri_net_alpha(log_ctx.events_df)`.
  * `discover_inductive(log_ctx: LogContext, is_filtered: bool, filter_desc: str, noise_threshold: float = 0.0) -> DiscoveryResult`: memanggil `pm4py.discover_petri_net_inductive(log_ctx.events_df, noise_threshold=noise_threshold)`.

### 2.3 `core/evaluation.py` — Soundness & 4 Quality Metrics Engine (F11 & F12)
* **`MetricValue` (dataclass)**: `name: str`, `value: Optional[float]`, `status: Literal["OK", "N/A"]`, `detail: str`, `error_message: Optional[str]`.
* **`SoundnessResult` (dataclass)**: `status: Literal["Sound", "Not Sound", "N/A"]`, `diagnostics_summary: str`, `raw_diagnostics: Any`, `error_message: Optional[str]`.
* **`EvaluationResult` (dataclass)**:
  * `algorithm_label: str`, `pm4py_version: str`, `evaluated_case_count: int`, `evaluated_event_count: int`
  * `soundness: SoundnessResult`
  * `fitness: MetricValue`
  * `precision: MetricValue`
  * `generalization: MetricValue`
  * `simplicity: MetricValue`
  * `evaluation_time_seconds: float`
* **Aturan Implementasi Wajib**:
  1. **Pembongkaran `pm4py.check_soundness(net, im, fm)` secara defensif**:
     ```python
     raw_res = pm4py.check_soundness(net, im, fm)
     if isinstance(raw_res, tuple):
         is_sound = bool(raw_res[0])
         diag = raw_res[1] if len(raw_res) > 1 else None
     else:
         is_sound = bool(raw_res)
         diag = None
     ```
     Dilarang keras menulis `if pm4py.check_soundness(...):` karena tuple non-kosong `(False, {...})` di Python bernilai truthy (`True`)!
  2. **Isolasi Error per Metrik**: Setiap pemanggilan (`check_soundness`, `fitness_token_based_replay`, `precision_token_based_replay`, `generalization_tbr`, `simplicity_petri_net`) dibungkus blok `try/except Exception` terpisah:
     * `fitness`: ambil `float(res["log_fitness"])` dari dict kembalian `pm4py.fitness_token_based_replay(log_df, net, im, fm)`.
     * `precision`: `float(pm4py.precision_token_based_replay(log_df, net, im, fm))`.
     * `generalization`: `float(pm4py.generalization_tbr(log_df, net, im, fm))`.
     * `simplicity`: `float(pm4py.simplicity_petri_net(net, im, fm))`.
     * Jika salah satu gagal atau mengembalikan `NaN`/`None`, set `status="N/A"`, `value=None`, dan isi `error_message` secara jujur (**jangan pernah diganti angka `0`**).

### 2.4 `core/petri_layout.py` — Graphviz Coordinate Extractor untuk Kanvas Interaktif
* Membangun string DOT deterministik langsung dari `net.places`, `net.transitions`, dan `net.arcs` dengan ID terpetakan 1-ke-1 (`p_0`, `t_0`, dst.) dan arah kiri-ke-kanan (`rankdir=LR`).
* Menjalankan `dot -Tjson` melalui `subprocess.run(..., input=dot_str, capture_output=True, text=True)` untuk mendapatkan koordinat posisi `(x, y)` yang rapi dan bebas tumpang tindih (mengonversi sumbu Y Graphviz dari bottom-up ke top-down Qt).
* Menghasilkan struktur data murni Python `PetriGraphLayout` (`nodes: list[LayoutNode]`, `edges: list[LayoutEdge]`, `used_graphviz: bool`, `warning: Optional[str]`).
* **Fallback Aman**: Jika binary `dot` belum ditemukan di PATH Windows, jatuh ke tata letak grid berlapis sederhana (berdasarkan BFS jarak dari initial marking) sambil menampilkan banner peringatan bahwa Graphviz belum terpasang di PATH.

### 2.5 `core/simulator.py` — Token-Game Simulator Engine (PM4Py `ClassicSemantics`)
* Menggunakan `pm4py.objects.petri_net.semantics.ClassicSemantics` tanpa memutasi `net`, `initial_marking`, maupun `final_marking`.
* **`PetriNetSimulator`**:
  * `__init__(net, initial_marking, final_marking)` — menyimpan salinan `current_marking = copy(initial_marking)` dan `firing_history: list[SimulationStep]`.
  * `get_enabled_transition_names() -> set[str]` — memanggil `semantics.enabled_transitions(net, current_marking)`.
  * `fire_transition(transition_name: str) -> SimulationStep` — memvalidasi transisi *enabled*, memanggil `semantics.execute(t, net, current_marking)`, memperbarui `current_marking`, mencatat langkah ke `firing_history`.
  * `step_auto() -> Optional[SimulationStep]` — memilih satu transisi *enabled* secara deterministik/berimbang (memprioritaskan transisi belum sering ditembak agar tidak terjebak loop pendek) dan menembakkannya.
  * `is_final_marking_reached() -> bool` — mengecek `current_marking == final_marking`.
  * `is_deadlock() -> bool` — `len(enabled) == 0 and not is_final_marking_reached()`.
  * `reset()` — mengembalikan `current_marking` ke salinan `initial_marking` dan mengosongkan `firing_history`.

---

## 3. Desain UI Tahap 2 (Tetap Clean, Minimalis, Zero-Emoji)

### 3.1 Pembaruan Struktur Sidebar (`ui/main_window.py`)
```text
PROCESS MINING STUDIO
Desktop Analytics & Discovery

GENERAL WORKSPACE
  | Overview
  | Filter Studio
  | Case Explorer
  | Process Discovery

FBPM CH.11 (BPIC17)
  | Exercise 11.7 (A-E)
  | Exercise 11.15
  | Exercise 11.18
  | Exercise 11.22
```
* **Top Context Bar** diperluas menampilkan:
  * Nama file aktif + jumlah case/event aktif.
  * Badge status filter: `Full Log` (hijau lembut) atau `Filtered: X / Y cases` (kuning lembut) + tombol cepat `Reset Filter` bila filter sedang aktif.
  * Tombol `Import XES`, `Export Summary`, dan `About`.

### 3.2 Halaman Baru 1: `ui/views/filter_studio_view.py` (Ala Disco)
* **Tata Letak 2 Kolom (Splitter)**:
  * **Panel Kiri (~360px) — Filter Pipeline**:
    * Dropdown `Add Filter Rule` (5 tipe: *Activity Contains/Exclude*, *Endpoints*, *Follower*, *Rework & Resource*, *Case Duration*).
    * Form konfigurasi dinamis yang dropdown-nya langsung diisi nilai unik dari `raw_log_ctx`.
    * Daftar aturan aktif (checkbox enable/disable, tombol hapus aturan).
    * Tombol utama `Apply Filters` dan tombol sekunder `Clear All Filters`.
  * **Panel Kanan — Live Filter Impact Preview**:
    * KPI perbandingan sebelum vs sesudah filter: `Retained Cases (X / Y, Z%)`, `Retained Events`, `Filtered Mean Duration (days)`.
    * Ringkasan deskriptif setiap aturan aktif dan tabel preview daftar case yang lolos filter (dengan aksi `Inspect in Case Explorer`).

### 3.3 Halaman Baru 2: `ui/views/discovery_view.py` (F09–F12 + Opsi B)
* **Control Bar Atas**:
  * Pemilih Algoritma: `Alpha Miner (Default)` | `Inductive Miner (noise_threshold=0.0)` (tampilkan info parameter secara eksplisit dan read-only untuk menjaga baseline Exercise 11.10).
  * Tombol aksi: `Run Discovery` (Primary `#2563EB`), `Evaluate Model` (aktif setelah model ditemukan), `Export PNG`, `Export SVG`, `Export Metrics CSV`.
* **Metadata & Experiment Strip**:
  * Menampilkan `Algorithm`, `Dataset Scope (Full Log / Filtered Subset)`, `Cases / Events`, `Discovery Time (s)`, `PM4Py Version`, dan jumlah struktur (`Places`, `Transitions`, `Silent tau`, `Arcs`).
* **Workspace Utama (Horizontal Splitter 68% / 32%)**:
  * **Kiri — Interactive Petri Net Canvas (`ui/widgets/petri_canvas.py`)**:
    * **Toolbar Kanvas**: `Zoom In`, `Zoom Out`, `Fit View`, `Reset Layout` | pemisah | **Simulator Controls**: `Toggle Simulator`, `Step`, `Auto-Play / Pause`, `Reset Marking`, serta status badge (`Marking Active` / `Final Marking Reached` / `Deadlock`).
    * **Representasi Visual Node (`QGraphicsItem`)**:
      * **Place**: Lingkaran putih tepi `#334155`; *Initial Marking* bertanda border aksen biru + token dot hitam (`#0F172A`) atau angka jumlah token; *Final Marking* bertanda lingkaran ganda (*double ring*) tepi hijau `#059669`.
      * **Transition (Berlabel)**: Persegi panjang membulat putih tepi `#334155` dengan teks nama aktivitas rapi.
      * **Silent Transition (`tau`)**: Persegi panjang sempit gelap (`#334155`) agar mudah dibedakan dari aktivitas nyata.
      * **State Simulator (*Enabled Transition*)**: Border hijau terang `#16A34A` + fill `#ECFDF5` + kursor *pointing hand* saat hover; diklik langsung menembakkan token!
      * **Arc**: Garis berpanah halus yang otomatis memperbarui koordinat ujungnya saat node di-drag pengguna.
    * **Footer Kanvas**: Panel kecil *Node Inspector* (menampilkan tipe node, nama/label, jumlah token saat ini, frekuensi aktivitas pada log, dan riwayat singkat *firing* saat mode simulator aktif).
    * **Ekspor Gambar**: `Export PNG` merender bounding rect seluruh scene ke `QImage` beresolusi tinggi (2x scale, latar putih bersih); `Export SVG` merender scene via `QSvgGenerator` (`PySide6.QtSvg`).
  * **Kanan — Evaluation Panel (F11 & F12)**:
    * **Kartu Soundness (F11)**: Badge status besar (`Sound` hijau / `Not Sound` merah / `N/A` kuning) + area teks *Diagnostics / Reason* (collapsible/scrollable).
    * **4 Kartu Dimensi Kualitas (F12)**:
      1. `Fitness (Token-Based Replay)` — nilai `log_fitness` (4 desimal) atau `N/A` + penyebab.
      2. `Precision (Token-Based Replay)` — nilai `precision` (4 desimal) atau `N/A` + penyebab.
      3. `Generalization (TBR)` — nilai `generalization` (4 desimal) atau `N/A` + penyebab.
      4. `Simplicity (Petri Net)` — nilai `simplicity` (4 desimal) atau `N/A` + penyebab.
    * Setiap kartu memiliki baris keterangan 1 kalimat singkat tentang makna dimensi tersebut (membantu audiens dan tim saat menjelaskan interpretasi di video demo).