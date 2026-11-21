# System Architecture & Algorithm Specification

## 1. Stack Teknologi Terkunci
* **Runtime**: Python 3.11 atau 3.12 (Windows 64-bit, `venv`).
* **Process Mining & Data**: `pm4py` (parsing XES dan filter bawaan level case), `pandas`, `numpy`.
* **Desktop GUI**: `PySide6` (Qt 6 Widgets, `QAbstractTableModel`, `QSortFilterProxyModel`, `QThreadPool`/`QRunnable`).
* **Testing**: `pytest`.

## 2. Arsitektur 3-Lapisan (Modular Desktop Architecture)

```text
+-------------------------------------------------------------------------+
|                  PRESENTATION LAYER (PySide6 - ui/)                     |
|  MainWindow (Sidebar + TopBar + QStackedWidget + StatusBar + About)     |
|   |-- OverviewView        |-- Exercise117View     |-- Exercise1115View  |
|   |-- Exercise1118View    |-- Exercise1122View    |-- CaseExplorerView  |
|   |-- Qt Models (DataFrameTableModel + QSortFilterProxyModel)           |
+------------------------------------+------------------------------------+
                                     | Signals / Slots & Commands
                                     v
+-------------------------------------------------------------------------+
|          APPLICATION & CONCURRENCY LAYER (services/)                    |
|  AppStateController   |   BackgroundWorker (QRunnable + WorkerSignals)  |
|  - Menyimpan satu LogContext aktif & cache AnalysisResult per latihan   |
|  - Mengatur Reset/Re-run & mencegah eksekusi ganda saat worker sibuk    |
+------------------------------------+------------------------------------+
                                     | Pure Python Function Calls
                                     v
+-------------------------------------------------------------------------+
|               CORE DOMAIN & ENGINE LAYER (core/)                        |
|        *** ZERO PySide6 DEPENDENCY (100% pytest-ready) ***              |
|                                                                         |
|  [constants.py]      [models.py]         [loader.py]                    |
|  [durations.py]      [overview.py]       [explorer.py]   [exporter.py]  |
|  [analyzers/] -> ex11_7.py, ex11_15.py, ex11_18.py, ex11_22.py          |
+-------------------------------------------------------------------------+
```

## 3. Kontrak Data Inti (`core/models.py`)

Seluruh komunikasi antara `core/`, `services/`, dan `ui/` menggunakan `dataclass` eksplisit:

1. **`LogValidationReport`**:
   * `file_path: Path`
   * `is_valid: bool`
   * `has_lifecycle: bool`
   * `has_resource: bool`
   * `available_columns: list[str]`
   * `warnings: list[str]`
   * `errors: list[str]`
2. **`LogContext`** *(Read-only setelah impor)*:
   * `file_path: Path`
   * `events_df: pd.DataFrame` — seluruh event terurut kanonik dengan kolom internal `_original_order: int64`
   * `case_summary_df: pd.DataFrame` — 1 baris per case: `case_id`, `event_count`, `start_time`, `end_time`, `duration_seconds`, `duration_days`, `end_activity`, `end_event_order`
   * `case_row_slices: dict[str, tuple[int, int]]` — indeks baris kontigu `[start, end)` per `case_id` pada `events_df` untuk lookup trace `O(1)`
   * `validation: LogValidationReport`
3. **`OverviewResult`**:
   * `total_cases: int`
   * `total_events: int`
   * `min_timestamp: pd.Timestamp`
   * `max_timestamp: pd.Timestamp`
   * `mean_cycle_time_days: float`
   * `median_cycle_time_days: float`
   * `activity_frequency_df: pd.DataFrame` (`activity`, `event_count`, `percentage_of_events`)
4. **`AnalysisResult`** *(Kontrak seragam untuk F03–F06, Case Explorer, dan CSV Export)*:
   * `exercise_code: str` (`"11.7_A"` s.d. `"11.7_E"`, `"11.15"`, `"11.18"`, `"11.22"`)
   * `title: str`
   * `rule_description: str` (penjelasan aturan filter eksplisit yang tampil di UI dan CSV)
   * `total_cases: int` (denominator eksplisit)
   * `matched_case_count: int`
   * `metrics: dict[str, Any]` (contoh: `mean_cycle_time_days`, `percentage`, `denominator`)
   * `matched_cases_df: pd.DataFrame` (daftar case terpilih + metrik/ringkasan bukti per case)
   * `evidence_map: dict[str, list[int]]` (pemetaan `case_id -> list[_original_order]` event bukti)
   * `warnings: list[str]`

## 4. Fondasi Pra-Pemrosesan Kanonik & Cycle Time (`core/loader.py`, `core/durations.py`)

### 4.1 Validasi & Pengurutan Kanonik
1. Baca berkas `.xes` atau `.xes.gz` menggunakan `pm4py.read_xes(str(file_path))` (menghasilkan `pandas.DataFrame`).
2. Validasi kolom wajib: `case:concept:name`, `concept:name`, `time:timestamp`. Tolak dengan exception terstruktur jika berkas rusak, DataFrame kosong, atau ada kolom wajib hilang.
3. Deteksi ketersediaan `lifecycle:transition` dan `org:resource`; simpan flag boolean dan catat peringatan jika salah satunya tidak ada.
4. Normalisasi tipe:
   * `case:concept:name` dan `concept:name` dikonversi ke `str` (trimmed).
   * `time:timestamp` dikonversi via `pd.to_datetime(..., utc=True, format="mixed")` agar aman terhadap peralihan *Daylight Saving Time* (DST) zona waktu Eropa (`+01:00`/`+02:00`).
5. Tambahkan kolom internal `_original_order = np.arange(len(df), dtype=np.int64)` untuk menyimpan urutan fisik kemunculan event pada file XES.
6. Urutkan secara deterministik (pandas tidak menerapkan `kind="stable"` pada multi-column sort, sehingga `_original_order` wajib menjadi kunci urutan ketiga):
   ```python
   events_df = raw_df.sort_values(
       by=["case:concept:name", "time:timestamp", "_original_order"],
       kind="mergesort",
   ).reset_index(drop=True)
   ```
7. Bangun `case_row_slices`: karena baris per `case_id` sudah kontigu pasca-sorting, simpan batas `(start_idx, end_idx)` untuk setiap `case_id`.

### 4.2 Pre-Computed Case Summary & Cycle Time
Hitung `case_summary_df` **satu kali dari `events_df` utuh sebelum filter apa pun diterapkan** agar filter case tidak pernah dapat memotong event dan mendistorsi durasi case:
* `start_time` = timestamp baris pertama pada case (= min timestamp).
* `end_time` = timestamp baris terakhir pada case (= max timestamp).
* `duration_seconds` = `(end_time - start_time).total_seconds()`.
* `duration_days` = `duration_seconds / 86400.0`.
* `event_count` = jumlah baris event dalam case.
* `end_activity` = `concept:name` baris terakhir pada case.
* `end_event_order` = `_original_order` baris terakhir pada case.

### 4.3 Aturan Pencocokan Nama Aktivitas
Pencocokan nama aktivitas target menggunakan **case-insensitive exact match dengan trim whitespace** (`val.strip().lower() == target.strip().lower()`), bukan substring match. Hal ini mencegah bug nol-hasil akibat perbedaan kapitalisasi antara teks soal (`W_Assess Potential Fraud`) dan data aktual (`W_Assess potential fraud`).

## 5. Spesifikasi Algoritma 8 Output Analisis

### 5.1 Exercise 11.7 A & B (`core/analyzers/ex11_7.py`)
* **11.7 A (Total Unique Cases)**: `total_cases = len(log_ctx.case_summary_df)` (diverifikasi sama dengan `events_df["case:concept:name"].nunique()`).
* **11.7 B (Mean Cycle Time All Cases)**: `mean_days = log_ctx.case_summary_df["duration_days"].mean()` (`None` jika 0 case). Case berdurasi 0,0 hari (1 event atau timestamp identik) tetap masuk denominator.

### 5.2 Exercise 11.7 C & D (`contains O_Accepted` / `contains O_Refused`)
1. Resolusi himpunan label aktual `matched_labels` dari nilai unik `concept:name` yang cocok secara case-insensitive exact match terhadap target (`O_Accepted` untuk C, `O_Refused` untuk D).
2. Jika `matched_labels` kosong, kembalikan `matched_case_count = 0`, `mean_cycle_time_days = None`.
3. Panggil filter bawaan PM4Py pada **level case**:
   ```python
   filtered_df = pm4py.filter_event_attribute_values(
       log_ctx.events_df,
       attribute_key="concept:name",
       values=matched_labels,
       level="case",
       retain=True,
   )
   ```
4. Ambil `matched_case_ids` unik dari `filtered_df["case:concept:name"]` (menjamin satu case dihitung tepat 1x meski event target muncul berkali-kali).
5. Jangan saling mengeksklusikan hasil C dan D; case yang memuat keduanya wajib lolos keduanya.
6. Ambil durasi **asli** dari `log_ctx.case_summary_df[case_id.isin(matched_case_ids)]` dan hitung mean `duration_days`.
7. Bangun `evidence_map` dari seluruh `_original_order` baris event target pada `filtered_df`.

### 5.3 Exercise 11.7 E (`endpoint O_Cancelled`)
1. Resolusi `matched_labels` untuk `O_Cancelled` (case-insensitive exact match).
2. Panggil `pm4py.filter_end_activities(log_ctx.events_df, matched_labels, retain=True)` untuk mendapatkan kandidat `pm4py_case_ids`.
3. Bandingkan terhadap `canonical_case_ids` dari `case_summary_df[end_activity.isin(matched_labels)]`. Jika ada perbedaan akibat perilaku pengurutan internal PM4Py pada timestamp terakhir yang identik, gunakan `canonical_case_ids` sebagai otoritas tie-breaker deterministik (`_original_order`) dan catat peringatan audit.
4. Hitung `matched_case_count` dan mean `duration_days` dari `case_summary_df`.
5. Bangun `evidence_map = {row.case_id: [row.end_event_order]}`.

### 5.4 Exercise 11.15 (`W_Assess Potential Fraud` >= 2 Complete) (`core/analyzers/ex11_15.py`)
1. Jika `not log_ctx.validation.has_lifecycle`: kembalikan `matched_case_count = 0` dengan pesan peringatan eksplisit bahwa analisis *complete-only* tidak dapat diverifikasi tanpa atribut `lifecycle:transition`.
2. Seleksi baris pemicu (tanpa memodifikasi `log_ctx.events_df`):
   * `act_mask = df["concept:name"].str.strip().str.lower() == "w_assess potential fraud"`
   * `lc_mask = df["lifecycle:transition"].fillna("").astype(str).str.strip().str.lower() == "complete"`
   * `completed = df[act_mask & lc_mask]`
3. Hitung jumlah occurrence per `case:concept:name`; pilih case dengan `complete_count >= 2`.
4. Bangun `matched_cases_df` (`case_id`, `complete_count`, `duration_days`, `completed_timestamps_summary`) dan `evidence_map` berisi daftar `_original_order` seluruh event complete terhitung.

### 5.5 Exercise 11.18 (`W_Assess Potential Fraud` >= 2 Complete oleh Resource Sama) (`core/analyzers/ex11_18.py`)
1. Jika `not has_lifecycle` atau `not has_resource`: kembalikan `matched_case_count = 0` dengan pesan peringatan eksplisit.
2. Mulai dari `completed` hasil langkah 2 pada Exercise 11.15.
3. Eksklusi eksplisit resource kosong atau tidak teridentifikasi:
   * Nilai dianggap **tidak valid** jika `NaN`, `None`, string kosong/whitespace, atau `"unknown"` (case-insensitive, merujuk default `DATA.xml`).
   * Catat jumlah baris complete yang dibuang ke `metrics["excluded_missing_resource_events"]`.
4. Bersihkan resource valid (`clean_resource = str.strip()`), lalu hitung frekuensi per pasangan `(case:concept:name, clean_resource)`.
5. Pilih pasangan dengan `complete_count >= 2` (`qualifying_pairs`).
6. Hitung `matched_case_count = qualifying_pairs["case:concept:name"].nunique()` (**jumlah unique case**, bukan jumlah baris pasangan, untuk menangani case yang memiliki >= 2 resource berbeda yang masing-masing melakukan rework).
7. Simpan `matched_cases_df` (`case_id`, `resource_id`, `complete_count`, `duration_days`, `completed_timestamps_summary`) dan `evidence_map` hanya untuk event milik `(case_id, resource_id)` yang lolos.

### 5.6 Exercise 11.22 (`O_Cancelled` Eventually Followed By `O_Accepted`) (`core/analyzers/ex11_22.py`)
1. Pada `events_df` terurut kanonik, posisi indeks global `_pos` meningkat monoton di dalam setiap case.
2. Teorema penyederhanaan eksak `O(N)`: dalam trace terurut, terdapat `(i, j)` dengan `i < j`, `e_i == O_Cancelled`, dan `e_j == O_Accepted` jika dan hanya jika:
   `min_pos(O_Cancelled) < max_pos(O_Accepted)`
3. Hitung `min_first_pos` (posisi paling awal `O_Cancelled`) dan `max_second_pos` (posisi paling akhir `O_Accepted`) per case; lakukan inner join dan saring `min_first_pos < max_second_pos`.
4. Ekstrak pasangan bukti deterministik per case yang lolos:
   * `i* = min_first_pos` (`O_Cancelled` paling awal).
   * `j* = min { j > i* | event[j] == O_Accepted }` (`O_Accepted` pertama yang mengikuti `i*`).
   * Catat `cancel_timestamp`, `accept_timestamp`, `events_between = j* - i* - 1`, dan flag audit `same_timestamp_tie = (ts[i*] == ts[j*])`.
   * Simpan `evidence_map[case_id] = [order[i*], order[j*]]`.
5. Hitung metrik:
   * `matched_count = len(matched_cases)`
   * `denominator = len(log_ctx.case_summary_df)`
   * `percentage = (matched_count / denominator * 100.0) if denominator > 0 else 0.0`.
6. Lakukan *cross-check* internal terhadap `pm4py.filter_eventually_follows_relation(events_df, [(first_lbl, second_lbl)])`; jika ada selisih akibat perlakuan tie-timestamp PM4Py, catat di `warnings` tanpa mengubah aturan kanonik `i < j`.

## 6. Case Explorer & CSV Exporter (`core/explorer.py`, `core/exporter.py`)
* **Trace Lookup `O(1)`**: `get_case_trace(log_ctx, case_id, evidence_orders=None)` mengambil slice `events_df.iloc[start:end].copy()` dari `case_row_slices[case_id]`, menambahkan kolom `event_index` (mulai dari 1) dan `is_evidence: bool` berdasarkan keanggotaan `_original_order` dalam `evidence_orders`.
* **CSV Export**: Menggunakan encoding `utf-8-sig` (UTF-8 dengan BOM) agar langsung terbaca rapi di Microsoft Excel Windows. Menyediakan dua fungsi:
  1. `export_summary_csv(results: list[AnalysisResult], output_path: Path)` — mengekspor tabel ringkasan jawaban seluruh/satu latihan lengkap dengan `exercise_code`, `title`, `rule_description`, `matched_case_count`, `total_cases_denominator`, `mean_cycle_time_days`, dan `percentage`.
  2. `export_cases_csv(result: AnalysisResult, output_path: Path)` — mengekspor `matched_cases_df` untuk latihan aktif.