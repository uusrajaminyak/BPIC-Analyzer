# Software Requirements Specification (SRS) — BPIC17 Event Log Analyzer

## 1. Spesifikasi Dataset Target
* **Nama Dataset**: BPI Challenge 2017 (`BPI Challenge 2017.xes.gz` / `.xes`)
* **DOI Sumber**: `doi:10.4121/uuid:5f3067df-f10b-45da-b98b-86ae4c7a310b` (4TU.ResearchData)
* **Format File Didukung**: `.xes` dan `.xes.gz` (keduanya didukung langsung oleh `pm4py.read_xes()`).

### Profil Metadata Terverifikasi (`DATA.xml`)
* **Total Traces (Unique Cases)**: 31.509
* **Total Events**: 1.202.267 (rata-rata 38,156 event/trace; min 10, maks 180)
* **Rentang Waktu Log**: `2016-01-01T10:51:15.304+01:00` s.d. `2017-02-01T15:11:03.499+01:00`
* **Rata-rata Durasi Case**: 1.892.125,923 detik (~21,90 hari)
* **Kardinalitas Atribut**: 26 nilai unik `concept:name`, 7 nilai unik `lifecycle:transition`, dan 149 nilai unik `org:resource`
* **Atribut Global Event**: `Action`, `EventID`, `EventOrigin`, `concept:name`, `lifecycle:transition`, `org:resource`, `time:timestamp` (default string: `"UNKNOWN"`)
* **Atribut Global Trace**: `ApplicationType`, `LoanGoal`, `RequestedAmount`, `concept:name`

## 2. Definisi Operasional Wajib
Seluruh modul analisis wajib mematuhi definisi berikut secara konsisten:
* **Case / Trace**: Satu instance proses yang dikelompokkan berdasarkan `case:concept:name` dalam XES.
* **Event**: Satu catatan kejadian dengan aktivitas (`concept:name`), timestamp (`time:timestamp`), serta atribut terkait.
* **Cycle Time**: Selisih timestamp event terakhir dikurangi event pertama pada trace utuh satu case, dinyatakan dalam satuan **hari** (`duration_seconds / 86400.0`).
* **Contains**: Case dipilih apabila memuat minimal satu event dengan aktivitas target; satu case dihitung tepat satu kali meskipun aktivitas muncul berkali-kali.
* **Endpoint**: Case dipilih apabila event paling terakhir pada urutan trace kanonik memenuhi aktivitas target.
* **Complete Occurrence**: Kejadian aktivitas yang merepresentasikan penyelesaian (`lifecycle:transition == "complete"`), bukan `schedule`, `start`, `suspend`, `resume`, `ate_abort`, atau `withdraw`.
* **Same Resource**: Dalam satu case, terdapat minimal dua `complete` occurrence aktivitas target dengan nilai `org:resource` identik dan teridentifikasi (bukan `NaN`, `None`, string kosong, atau `"UNKNOWN"`).
* **Eventually Follows**: Terdapat pasangan posisi `(i, j)` dengan `i < j` dalam urutan trace kanonik suatu case di mana event ke-`i` adalah aktivitas pertama dan event ke-`j` adalah aktivitas kedua (tidak harus bersebelahan).
* **Persentase Exercise 11.22**: `(jumlah_case_cocok / total_seluruh_case_aktif) * 100%`; denominator wajib ditampilkan secara eksplisit.

## 3. Kebutuhan Fungsional (`FR-01` s.d. `FR-12`)

| ID | Fitur | Deskripsi Kebutuhan | Kriteria Penerimaan |
| :--- | :---: | :--- | :--- |
| `FR-01` | F01 | Membuka dialog file native Windows untuk memilih berkas `.xes` atau `.xes.gz` dan membacanya menggunakan `pm4py.read_xes()`. | File BPIC17 dan log sintetis dapat diimpor tanpa mengubah kode sumber. |
| `FR-02` | F01 | Memvalidasi keberadaan atribut wajib (`case:concept:name`, `concept:name`, `time:timestamp`), mendeteksi atribut opsional (`lifecycle:transition`, `org:resource`), menampilkan daftar atribut tersedia, dan menampilkan pesan error jelas bila file rusak atau atribut inti hilang. | File rusak atau kehilangan kolom wajib ditolak aman tanpa crash; state sebelumnya tetap terjaga. |
| `FR-03` | F02 | Menampilkan Event Log Overview: nama file aktif, total unique cases, total events, rentang waktu, rata-rata cycle time (hari, satuan & ketelitian jelas), serta tabel frekuensi seluruh aktivitas. | Metrik konsisten terhadap isi file yang diimpor (pada BPIC17: 31.509 cases, 1.202.267 events, mean ~21,90 hari). |
| `FR-04` | F02 | Menampilkan tabel seluruh case beserta `event_count`, `start_time`, `end_time`, dan `duration_days` dengan fitur pencarian Case ID dan pengurutan kolom. | Tabel 31.509 baris dapat dicari dan di-scroll lancar tanpa lag. |
| `FR-05` | F03 | Menjalankan Exercise 11.7 A–E: total cases (A), mean cycle time semua cases (B), `contains(O_Accepted)` + mean cycle time (C), `contains(O_Refused)` + mean cycle time (D), `endpoint(O_Cancelled)` + mean cycle time (E), disertai daftar case terpilih dan tombol buka rincian case. | Pemisahan `contains` vs `endpoint` terjaga; C dan D tidak dipaksa saling eksklusif; durasi case tidak terdistorsi filter. |
| `FR-06` | F04 | Menjalankan Exercise 11.15: memilih case dengan >= 2 kejadian `W_Assess Potential Fraud` (case-insensitive exact match) berstatus `complete`, menampilkan jumlah case, daftar case ID, jumlah complete per case, dan bukti event terhitung. | Kejadian non-complete tidak dihitung; menampilkan peringatan eksplisit bila kolom `lifecycle:transition` tidak tersedia. |
| `FR-07` | F05 | Menjalankan Exercise 11.18: melanjutkan F04 dengan syarat >= 2 kejadian complete dilakukan oleh `org:resource` identik dan teridentifikasi dalam satu case; menampilkan `case_id`, `resource_id`, jumlah penyelesaian, dan bukti event. | Resource kosong/`NaN`/`"UNKNOWN"` dikecualikan eksplisit; satu case dengan >= 2 resource rework tetap dihitung sebagai 1 unique case. |
| `FR-08` | F06 | Menjalankan Exercise 11.22 pada level trace/case: memilih case dengan pasangan posisi `i < j` (`O_Cancelled` lalu `O_Accepted`, tidak harus bersebelahan), menghitung jumlah serta persentase terhadap seluruh case aktif dengan denominator eksplisit, dan menampilkan pasangan event bukti. | Tidak disamakan dengan `endpoint(O_Cancelled)`; `O_Accepted` sebelum `O_Cancelled` tanpa `O_Accepted` sesudahnya tidak lolos. |
| `FR-09` | F07 | Menyediakan Case Explorer: daftar case dari Overview maupun setiap latihan dapat dicari dan dipilih untuk melihat urutan trace lengkap (indeks, timestamp, aktivitas, lifecycle jika ada, resource jika ada) dengan sorotan visual pada event bukti. | Klik *Inspect Case* dari panel latihan mana pun langsung membuka trace kasus terkait dengan event bukti tersorot. |
| `FR-10` | F07 | Setiap tampilan hasil latihan wajib menampilkan kotak *Audit Metadata* berisi aturan/filter aktif, jumlah case terpilih, dan denominator persentase. | Tidak ada hasil numerik yang tampil tanpa penjelasan aturan filter dan denominatornya. |
| `FR-11` | F07 | Menyediakan tombol *Run / Re-run* dan *Reset* per analisis tanpa membuka file ulang, serta menu/dialog *About* yang menampilkan versi Python, PM4Py, pandas, numpy, dan PySide6. | Analisis dapat diulang berkali-kali dengan output identik 100%. |
| `FR-12` | F07 | Menyediakan ekspor CSV (UTF-8 with BOM agar rapi di Microsoft Excel Windows) untuk: (1) ringkasan jawaban beserta aturan & denominator, dan (2) daftar case terpilih beserta metrik/bukti per case. | File CSV valid, dapat dibuka di Excel/text editor, dan sesuai dengan hasil analisis aktif. |

## 4. Kebutuhan Non-Fungsional (`NFR-01` s.d. `NFR-07`)
* `NFR-01` (**Responsivitas & Non-Blocking Concurrency**): Impor XES, pembuatan indeks, eksekusi analisis, dan ekspor CSV besar berjalan di *background thread* (`QThreadPool`/`QRunnable`) dengan indikator progres/status aktif sehingga UI tidak pernah membeku.
* `NFR-02` (**Efisiensi Memori & Virtualized Rendering**): Hanya satu salinan `events_df` *read-only* di memori; seluruh tabel menggunakan `QAbstractTableModel` + `QTableView` + `QSortFilterProxyModel` agar scrolling/pencarian 31.509 baris instan.
* `NFR-03` (**Integritas Semantik & Determinisme**): Urutan event dengan timestamp identik dijamin deterministik menggunakan tie-breaker urutan asli XES (`_original_order`); durasi case selalu dirujuk dari `case_summary_df` pra-filter.
* `NFR-04` (**Zero-Emoji & Enterprise UI Clarity**): Seluruh antarmuka, pesan status, dialog, dan file ekspor bersih, profesional, dan bebas total dari karakter emoji.
* `NFR-05` (**Strict Core Isolation**): Paket `core/` bebas dari import `PySide6`, sehingga 100% logika analisis dapat diuji otomatis secara headless via `pytest`.
* `NFR-06` (**Reproduktibilitas**): Mengimpor ulang dataset yang sama dan menjalankan ulang analisis menghasilkan nilai identik di setiap eksekusi.
* `NFR-07` (**Portabilitas Windows**): Seluruh path file menggunakan `pathlib.Path`; lingkungan direproduksi mudah melalui `venv` Python 3.11/3.12 dan `requirements.txt`.

## 5. Deskripsi Use Case Ringkas
* **UC-01 (Import & Validate XES)**: Pengguna memilih `.xes`/`.xes.gz` -> worker memuat via PM4Py -> validasi skema & canonical sort -> status bar aktif dan pindah ke Overview (atau dialog error bila gagal).
* **UC-02 (Inspect Overview)**: Pengguna meninjau KPI dasar, status atribut, frekuensi aktivitas, dan mencari durasi kasus pada tabel seluruh case.
* **UC-03 (Run Exercise 11.7 A–E)**: Pengguna menjalankan analisis 11.7 -> melihat 5 kartu jawaban (A–E) -> memilih kategori C/D/E untuk melihat daftar case dan membuka bukti di Case Explorer.
* **UC-04 (Run Exercise 11.15 & 11.18)**: Pengguna menjalankan analisis 11.15 atau 11.18 -> melihat jumlah case, aturan complete-only (serta same-resource di 11.18), tabel bukti, dan melompat ke Case Explorer.
* **UC-05 (Run Exercise 11.22)**: Pengguna menjalankan analisis 11.22 -> melihat count, persentase + denominator eksplisit, pasangan event `O_Cancelled` -> `O_Accepted`, dan membuka timeline di Case Explorer.
* **UC-06 (Explore Case Evidence)**: Pengguna memilih/mencari Case ID dari Overview atau hasil latihan -> memeriksa tabel trace kronologis lengkap dengan sorotan event pemicu.
* **UC-07 (Export CSV)**: Pengguna mengekspor ringkasan jawaban atau daftar case terpilih ke berkas `.csv` melalui dialog simpan.

## 6. Matriks Referensi Validasi BPIC17 (Khusus Pengujian — Dilarang Hardcode)

| Kode Soal | Nilai Referensi (`BPIC-2017.pdf` / `DATA.xml`) | Catatan Audit Validasi |
| :--- | :--- | :--- |
| **11.7 A** | 31.509 cases | Cocok eksak dengan `<number_of_traces>31509</number_of_traces>`. |
| **11.7 B** | 21,9 hari (21,90 hari) | Cocok eksak dengan `1892125.923 / 86400 = 21.8996` hari. |
| **11.7 C** | 17.228 cases, mean 18,1 hari | Filter level case `contains(O_Accepted)`. |
| **11.7 D** | 3.720 cases, mean 16,8 hari | Filter level case `contains(O_Refused)`. |
| **11.7 E** | 4.436 cases, mean 23 hari | Filter level case `endpoint(O_Cancelled)`. |
| **11.15** | 13 cases (Celonis *complete-only*) | Berbeda dari 20 cases Disco v2.0 yang menghitung non-complete. |
| **11.18** | 3 cases (Celonis *complete-only*) | Berbeda dari 8 cases Disco v2.0 yang menghitung non-complete. |
| **11.22** | Tidak tercantum di PDF (*Further Exercises*) | Diverifikasi via unit test sintetis, cross-check PM4Py, dan inspeksi trace BPIC17. |

**Kebijakan Integritas Ilmiah**: Dilarang memanipulasi hasil agar cocok secara artifisial dengan angka referensi. Apabila ditemukan selisih kecil akibat pembulatan atau aturan tie-breaking timestamp, selisih wajib diinvestigasi dan didokumentasikan secara transparan pada laporan pengujian.