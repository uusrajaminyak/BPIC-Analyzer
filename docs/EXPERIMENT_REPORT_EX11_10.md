# Laporan Eksperimen Exercise 11.10 — Sepsis Cases Event Log

Dokumen ini merangkum konfigurasi eksperimen, protokol preprocessing, hasil metrik per model dari PM4Py, serta interpretasi kualitas model untuk **Alpha Miner (Default)** dan **Inductive Miner (`noise_threshold=0.0`)** pada **Sepsis Cases — Event Log**.

---

## 1. Lingkungan & Versi Library

| Komponen | Versi / Konfigurasi |
| :--- | :--- |
| Aplikasi | Process Mining Studio v2.0.0 (`src/bpic17_analyzer/`) |
| Python | `3.12.5` (Windows 64-bit) |
| PM4Py | `2.7.23.13` |
| pandas / numpy | `3.1.1` / `2.5.5` |
| PySide6 | `6.12.0` |
| PuLP (LP Solver WOFLAN) | `pulp[cbc]==4.3.1` (`cbcbox==2.929`) |
| Graphviz (`dot`) | `16.1.2` (`dot -Tjson` untuk tata letak Petri net) |

---

## 2. Dataset & Protokol Preprocessing

- **Dataset**: `Sepsis Cases - Event Log.xes.gz` (4TU.ResearchData, Exercise 11.10 FBPM).
- **Cakupan Evaluasi**: **Seluruh Sepsis Log (Full Log)** — `1,050` cases, `15,214` events, `16` unique activities, `32` detected columns.
- **Rentang Waktu (UTC)**: `2013-11-07` s.d. `2015-06-05` (mean cycle time `28.47` days, median `5.34` days).
- **Pemetaan Atribut Utama**:
  - Case ID: `case:concept:name` (wajib, terpetakan)
  - Activity: `concept:name` (wajib, terpetakan)
  - Timestamp: `time:timestamp` (wajib, dinormalisasi ke UTC)
  - Lifecycle: `lifecycle:transition` (terdeteksi)
  - Resource: `org:resource` (tidak tersedia pada Sepsis; dataset menggunakan `org:group`)
- **Konsistensi Urutan Event**: Kedua algoritma menerima DataFrame log kanonis yang identik, diurutkan secara deterministik dengan `["case:concept:name", "time:timestamp", "_original_order"]` (`kind="mergesort"`).
- **Pengukuran Waktu Discovery**: Diukur menggunakan `time.perf_counter()` khusus membungkus pemanggilan `pm4py.discover_petri_net_alpha` / `pm4py.discover_petri_net_inductive` (tidak termasuk waktu impor XES maupun render/layout visual).

---

## 3. Konfigurasi Algoritma & Fungsi Evaluasi PM4Py

| Tahap | Fungsi Resmi PM4Py | Parameter |
| :--- | :--- | :--- |
| Discovery — Alpha Miner | `pm4py.discover_petri_net_alpha(events_df)` | Default (`{}`) |
| Discovery — Inductive Miner | `pm4py.discover_petri_net_inductive(events_df, noise_threshold=0.0)` | `noise_threshold=0.0` |
| Correctness (Soundness) | `pm4py.check_soundness(net, im, fm)` | Default (bounded subprocess timeout `30s`) |
| Fitness | `pm4py.fitness_token_based_replay(events_df, net, im, fm)` | Default -> menampilkan `log_fitness` |
| Precision | `pm4py.precision_token_based_replay(events_df, net, im, fm)` | Default |
| Generalization | `pm4py.generalization_tbr(events_df, net, im, fm)` | Default |
| Simplicity | `pm4py.simplicity_petri_net(net, im, fm)` | Default |

---

## 4. Hasil Pengukuran per Model (Full Sepsis Log: 1,050 cases / 15,214 events)

| Dimensi / Metadata | Alpha Miner (Default) | Inductive Miner (`noise_threshold=0.0`) |
| :--- | :--- | :--- |
| Exclusive Discovery Time | `0.0417 s` | `0.6425 s` |
| Struktur (`Places / Transitions (tau) / Arcs`) | `6 P / 16 T (0 tau) / 34 A` | `39 P / 50 T (34 tau) / 116 A` |
| Initial Marking (`im`) | `{start: 1}` | `{source: 1}` |
| Final Marking (`fm`) | `{end: 1}` | `{sink: 1}` |
| **Correctness · Soundness (F11)** | **`Not Sound`** (`Input is ok. \| Petri Net is a not a worflow net.`) | **`N/A`** (`TimeoutError: pm4py.check_soundness (WOFLAN) exceeded 30s`) |
| **Fitness (`log_fitness`, TBR)** | **`0.2659`** (`0.00%` fitting traces) | **`1.0000`** (`100.00%` fitting traces) |
| **Precision (TBR)** | **`0.4426`** | **`0.2576`** |
| **Generalization (TBR)** | **`0.9132`** | **`0.9025`** |
| **Simplicity (Petri Net)** | **`0.4783`** | **`0.6224`** |

---

## 5. Interpretasi Hasil (Panduan Penjelasan Exercise 11.10)

### A. Alpha Miner (Default)
- **Soundness (`Not Sound`)**: Secara struktural bukan *workflow net* yang valid. Karena data Sepsis memiliki banyak *short loop* (misalnya pemeriksaan lab berulang seperti `Leucocytes`, `CRP`, `LacticAcid`), *skip*, dan variasi jalur pulang (`Release A`–`E`), Alpha Miner menghasilkan beberapa transisi tanpa *input place* (misalnya `Admission IC`, `Admission NC`, `LacticAcid`, `Release C/D/E`). Dalam simulasi token, transisi tanpa *input place* selalu *enabled* dan menghasilkan token tanpa batas (*unbounded*) sehingga *final marking* `{end: 1}` tidak dapat dicapai secara bersih.
- **Fitness (`0.2659`)**: Sangat rendah (`0.00%` *fitting traces*). Mayoritas trace rumah sakit tidak dapat di-*replay* dengan baik tanpa banyak *missing* dan *remaining tokens*.
- **Precision (`0.4426`)**: Lebih tinggi dibanding Inductive Miner, tetapi nilainya tetap moderat/rendah karena transisi tak terikat tetap memungkinkan perilaku di luar log.
- **Generalization (`0.9132`)**: Tinggi karena setiap transisi aktivitas yang ada dikunjungi sangat sering di seluruh 1,050 kasus (hanya 16 aktivitas).
- **Simplicity (`0.4783`)**: Cukup rendah meskipun jumlah node sedikit (`6P / 16T`), karena banyak busur terpusat ke place `start` dan `end` sehingga rata-rata derajat busur (*arc degree*) per node menjadi tinggi.

### B. Inductive Miner (`noise_threshold=0.0`)
- **Soundness (`N/A` karena timeout WOFLAN > 30 detik)**: Secara teori, Inductive Miner mengonstruksi *process tree* yang selalu menjamin Petri net yang *sound* secara konstruksi (dibuktikan juga oleh Token-Game Simulator yang dapat menembak hingga `Final Marking Reached` pada `{sink: 1}`). Namun, pada full Sepsis Log, struktur model memiliki `39` places dan `34` transisi diam (`tau`) dengan banyak percabangan paralel/loop sehingga verifikasi algoritmik `pm4py.check_soundness` (WOFLAN)—baik dengan backend `scipy` maupun `pulp[cbc]`—melebihi batas waktu 30 detik. Sesuai protokol eksperimen, aplikasi melaporkan `N/A` beserta penyebab teknisnya secara jujur tanpa mengganti dengan angka palsu maupun mengunci UI. (Jika diperlukan verifikasi WOFLAN cepat pada subset berbasis case, pengguna dapat menerapkan filter identik di **Filter Studio** untuk kedua algoritma.)
- **Fitness (`1.0000`)**: Sempurna (`100.00%` *fitting traces*). Dengan `noise_threshold=0.0`, Inductive Miner menjamin seluruh 1,050 trace dalam Sepsis Log dapat di-*replay* sepenuhnya oleh model.
- **Precision (`0.2576`)**: Rendah (*underfitting / flower-like behavior*). Untuk mengakomodasi seluruh perilaku variatif dan jarang terjadi di rumah sakit tanpa menyaring noise (`noise_threshold=0.0`), model menambahkan banyak `tau`-skip dan loop paralel yang turut mengizinkan banyak urutan kejadian yang tidak pernah muncul pada log.
- **Generalization (`0.9025`)**: Tinggi, menunjukkan transisi-transisi utama sering digunakan ulang di berbagai kasus sehingga model stabil terhadap trace baru.
- **Simplicity (`0.6224`)**: Lebih tinggi dari Alpha Miner (`0.6224` vs `0.4783`) menurut metrik `simplicity_petri_net` PM4Py (berbasis invers rata-rata derajat busur), karena struktur *block-structured* membagi busur secara merata ke banyak place dan transisi `tau` sehingga derajat busur rata-rata per node lebih rendah—meskipun secara visual jumlah node totalnya jauh lebih besar (`89` node vs `22` node pada Alpha Miner).

### C. Ringkasan Trade-off (Alpha Miner vs Inductive Miner pada Sepsis)
- **Alpha Miner** sangat cepat (`0.04s`) dan memiliki node lebih sedikit, tetapi gagal menangani kompleksitas proses klinis nyata (*Not Sound*, Fitness sangat rendah `0.2659`).
- **Inductive Miner (`noise_threshold=0.0`)** menghasilkan model *block-structured* dengan *Fitness* sempurna (`1.0000`), namun mengorbankan *Precision* (`0.2576`) dan menghasilkan struktur besar penuh transisi `tau` (`34 tau`) yang memperberat verifikasi WOFLAN. Hal ini mendemonstrasikan *trade-off* klasik *Fitness vs Precision* dalam Process Mining (Exercise 11.10).
