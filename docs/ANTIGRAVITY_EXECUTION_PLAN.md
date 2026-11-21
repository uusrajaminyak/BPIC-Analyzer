# Antigravity IDE Execution & Verification Plan

## 1. Guardrails Wajib (Harus Dipatuhi di Setiap Langkah)
1. **ZERO Hardcoded Answers**: Dilarang keras memasukkan angka hasil BPIC17 ke dalam paket `src/`. Seluruh angka wajib dihitung dinamis dari berkas `.xes` / `.xes.gz` yang diimpor pengguna.
2. **ZERO Process Discovery**: Dilarang mengimplementasikan Alpha Miner, Heuristics Miner, Inductive Miner, atau Petri net discovery.
3. **ZERO Emoji**: Dilarang menempatkan karakter emoji di seluruh file UI, pesan log, pesan error, maupun header CSV.
4. **ZERO PySide6 in `core/`**: Seluruh modul di bawah `src/bpic17_analyzer/core/` harus 100% murni Python/PM4Py/pandas agar dapat diuji headless dengan `pytest`.
5. **Non-Blocking UI**: Seluruh operasi `pm4py.read_xes()`, indexing, eksekusi analyzer, dan penulisan CSV besar wajib dijalankan melalui `QThreadPool`/`QRunnable`.
6. **Semantic Integrity**:
   * Pengurutan kanonik wajib memakai kunci `["case:concept:name", "time:timestamp", "_original_order"]` dengan `kind="mergesort"`.
   * Perhitungan cycle time wajib merujuk `case_summary_df` yang dibangun dari trace utuh **sebelum** filter apa pun.
   * Exercise 11.18 wajib mengecualikan resource `NaN`, `None`, string kosong, dan `"UNKNOWN"` (case-insensitive).

## 2. Tahapan Eksekusi Bertahap (Sequential Steps)

### Step 0 — Environment & Preflight Dataset Inspection
1. Pastikan kerangka folder sudah dibuat (lihat `docs/PROJECT_SCAFFOLD.md`).
2. Buat dan aktifkan virtual environment Python 3.11/3.12 (`python -m venv .venv`), lalu install `pm4py`, `pandas`, `numpy`, `PySide6`, `pytest`. Bekukan versi terpasang ke `requirements.txt`.
3. Implementasikan `scripts/inspect_xes.py` untuk membaca file BPIC17 lokal menggunakan `pm4py.read_xes()` dan mencetak:
   * Daftar kolom aktual dan tipe data `time:timestamp`.
   * Seluruh 26 nilai unik `concept:name` beserta kapitalisasi eksaknya.
   * Seluruh 7 nilai unik `lifecycle:transition`.
   * Jumlah nilai kosong / `"UNKNOWN"` pada `org:resource`.
   * Ada tidaknya kasus tie-timestamp di akhir trace maupun pada pasangan `O_Cancelled` dan `O_Accepted`.
4. Verifikasi output inspeksi sebelum menulis modul analyzer.

### Step 1 — Core Foundation (`F01` & `F02`)
1. Implementasikan `core/constants.py`, `core/models.py`, `core/loader.py`, `core/durations.py`, dan `core/overview.py` sesuai `docs/ARCHITECTURE_AND_ALGORITHMS.md`.
2. Implementasikan `tests/conftest.py` (factory DataFrame & berkas `.xes` sintetis) dan `tests/test_loader.py`.
3. Jalankan `pytest tests/test_loader.py` dan pastikan 100% PASS.

### Step 2 — Analysis Engines (`F03`, `F04`, `F05`, `F06`)
1. Implementasikan `core/analyzers/ex11_7.py`, `core/analyzers/ex11_15.py`, `core/analyzers/ex11_18.py`, dan `core/analyzers/ex11_22.py`.
2. Implementasikan `tests/test_durations_and_11_7.py`, `tests/test_11_15_and_11_18.py`, dan `tests/test_11_22.py` yang mencakup seluruh 14 kasus uji sintetis pada Bagian 3 di bawah.
3. Jalankan `pytest` dan pastikan seluruh unit test PASS.

### Step 3 — Case Explorer & CSV Exporter (`F07`)
1. Implementasikan `core/explorer.py` (lookup trace `O(1)` + penandaan `is_evidence`) dan `core/exporter.py` (ekspor CSV `utf-8-sig`).
2. Implementasikan `tests/test_explorer_and_exporter.py` dan pastikan PASS.

### Step 4 — Validasi Headless pada BPIC17 Asli
1. Implementasikan `tests/test_bpic17_integration.py` (membaca path dari environment variable `BPIC17_XES_PATH`, otomatis *skip* jika tidak diset agar unit test cepat tetap hijau).
2. Jalankan pengujian terhadap file BPIC17 lokal dan cocokkan hasilnya terhadap matriks referensi di `docs/SRS.md` Bagian 6 (31.509 cases; 21,90 hari; 17.228 & 18,1 hari; 3.720 & 16,8 hari; 4.436 & 23 hari; 13 cases; 3 cases; serta count & persentase 11.22).
3. Catat hasil aktual beserta penjelasan teknis apabila ada selisih kecil (tanpa memanipulasi hasil).

### Step 5 — Services & PySide6 Desktop GUI
1. Implementasikan `services/worker.py` dan `services/controller.py`.
2. Implementasikan `ui/theme.py`, `ui/models/dataframe_model.py`, `ui/widgets/` (`kpi_card.py`, `audit_panel.py`, `empty_state.py`), seluruh 6 views (`overview_view.py`, `ex11_7_view.py`, `ex11_15_view.py`, `ex11_18_view.py`, `ex11_22_view.py`, `case_explorer_view.py`), `ui/main_window.py`, dan `main.py` sesuai `docs/UI_DESIGN_SPEC.md`.
3. Lakukan uji coba manual lengkap pada Windows dengan berkas BPIC17 asli dan log sintetis.

### Step 6 — Sample Synthetic XES & Final Documentation
1. Bangkitkan satu file contoh `sample_data/synthetic_edge_cases.xes` (melalui PM4Py `write_xes` dari fixture sintetis) agar dapat langsung diimpor saat demo untuk memenuhi butir 9 Checklist Demonstrasi.
2. Lengkapi `README.md` (instalasi Windows, cara menjalankan aplikasi & `pytest`, arsitektur, metodologi filter, sumber/versi dataset 4TU.ResearchData tanpa menyertakan file BPIC17 besar, dan keterbatasan yang diketahui).

## 3. Matriks 14 Unit Test Sintetis Wajib (`pytest`)

| ID | Skenario Uji Sintetis | Modul Target | Ekspektasi Wajib |
| :---: | :--- | :--- | :--- |
| `T01` | 1 case memuat `O_Accepted` 2x | 11.7 C | Dihitung 1 case, bukan 2; durasi = trace utuh. |
| `T02` | Case memuat `O_Cancelled` di tengah lalu event lain sesudahnya | 11.7 E | Tidak lolos 11.7 E. |
| `T03` | Case memuat `O_Refused` sekaligus `O_Accepted` | 11.7 C & D | Lolos keduanya (tidak dipaksa eksklusif). |
| `T04` | `W_Assess Potential Fraud` `schedule` 2x, `complete` hanya 1x | 11.15 | Tidak lolos 11.15. |
| `T05` | 2 `complete` `W_Assess Potential Fraud` oleh resource berbeda | 11.15 & 11.18 | Lolos 11.15, tidak lolos 11.18. |
| `T06` | 2 `complete` `W_Assess Potential Fraud` oleh resource sama | 11.15 & 11.18 | Lolos 11.15 dan 11.18. |
| `T07` | `O_Cancelled` -> aktivitas lain -> `O_Accepted` | 11.22 | Lolos 11.22 meski tidak bertetangga. |
| `T08` | `O_Accepted` mendahului `O_Cancelled` tanpa `O_Accepted` sesudahnya | 11.22 | Tidak lolos 11.22. |
| `T09` | 2 `complete` dengan `org:resource` `NaN`, `""`, atau `"UNKNOWN"` | 11.18 | Tidak lolos 11.18 (resource kosong/tidak teridentifikasi dikecualikan). |
| `T10` | 1 case memiliki 2 resource berbeda yang masing-masing `complete` 2x | 11.18 | Dihitung 1 unique case; tabel bukti menampilkan kedua resource. |
| `T11` | Event bertimestamp identik di akhir trace & pada pasangan 11.22 | Loader, 11.7 E, 11.22 | Urutan konsisten mengikuti `_original_order` file XES. |
| `T12` | Log tanpa kolom `lifecycle:transition` atau `org:resource` | Loader, 11.15, 11.18 | Impor sukses + peringatan eksplisit; 11.15/11.18 tidak diam-diam salah hitung. |
| `T13` | File `.xes` rusak atau kehilangan kolom wajib (`time:timestamp`) | Loader (F01) | Validasi menolak dengan pesan error jelas tanpa crash. |
| `T14` | Log valid dengan 0 case cocok pada suatu filter | 11.7 C–E, 11.22 | `matched = 0`, `mean_days = None`, `percentage = 0.0` (tanpa division by zero). |

## 4. Checklist Demonstrasi Akhir (Lampiran A)
Sebelum proyek dinyatakan selesai, pastikan seluruh butir berikut lulus melalui GUI desktop:
- [ ] Aplikasi dibuka tanpa modifikasi kode.
- [ ] BPIC17 XES diimpor dan Overview tampil.
- [ ] Exercise 11.7 A dan B terjawab benar.
- [ ] Exercise 11.7 C, D, dan E menampilkan filter, jumlah, dan mean durasi.
- [ ] Exercise 11.15 menampilkan case dengan >= 2 complete occurrences.
- [ ] Exercise 11.18 menampilkan same-resource evidence.
- [ ] Exercise 11.22 menampilkan count, persentase + denominator, dan event ordering.
- [ ] Case Explorer dan ekspor CSV berfungsi.
- [ ] Log sintetis (`sample_data/synthetic_edge_cases.xes`) untuk pengujian *edge cases* dapat ditunjukkan.
- [ ] Seluruh 4 anggota dapat menjelaskan bagian yang dikerjakan.