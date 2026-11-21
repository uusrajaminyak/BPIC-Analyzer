# UI/UX Design Specification — Clean & Professional Desktop Interface

## 1. Prinsip Desain Visual
* **Gaya Visual**: *Enterprise Analytical Desktop* — bersih, rapi, kontras jelas, lega, berhierarki kuat, dan mudah dibaca saat presentasi proyektor.
* **Aturan Ketat Zero-Emoji**: **Dilarang keras** menggunakan karakter emoji Unicode pada judul, sidebar, tombol, label, badge, status bar, pesan error, dialog, maupun header file CSV. Gunakan tipografi presisi, label singkat yang tegas, badge teks berwarna lembut, dan garis pemisah tipis (`1px`).
* **Kejelasan Numerik**: Angka metrik dan tabel menggunakan satuan eksplisit (`cases`, `events`, `days`, `%`) serta konsistensi format desimal.

## 2. Design Tokens (`src/bpic17_analyzer/ui/theme.py`)

### 2.1 Palet Warna
| Token | Hex | Penggunaan |
| :--- | :--- | :--- |
| `BG_CANVAS` | `#F6F8FA` | Latar belakang utama area kerja |
| `BG_SURFACE` | `#FFFFFF` | Kartu KPI, tabel, top context bar, dialog |
| `BG_SIDEBAR` | `#0F172A` | Panel navigasi kiri (Slate 900) |
| `BG_SIDEBAR_ACTIVE` | `#1E293B` | Item navigasi aktif (dengan border kiri `3px solid #2563EB`) |
| `TEXT_SIDEBAR` | `#CBD5E1` | Teks item navigasi standar |
| `TEXT_SIDEBAR_MUTED` | `#64748B` | Header grup sidebar (`DATA`, `EXERCISES`, `INSPECTION`) |
| `ACCENT_PRIMARY` | `#2563EB` | Tombol utama (`Import XES`, `Run Analysis`), tab aktif |
| `ACCENT_HOVER` | `#1D4ED8` | State hover tombol utama |
| `TEXT_PRIMARY` | `#0F172A` | Judul halaman, nilai KPI, isi tabel utama |
| `TEXT_SECONDARY` | `#475569` | Subjudul, deskripsi aturan filter |
| `TEXT_MUTED` | `#64748B` | Label kecil, caption metadata |
| `BORDER_SUBTLE` | `#E2E8F0` | Garis tepi kartu, pembatas header, grid tabel |
| `BADGE_SUCCESS_BG` / `FG` | `#ECFDF5` / `#065F46` | Status valid, atribut terdeteksi |
| `BADGE_WARN_BG` / `FG` | `#FFFBEB` / `#92400E` | Peringatan atribut opsional hilang |
| `BADGE_ERROR_BG` / `FG` | `#FEF2F2` / `#991B1B` | Pesan error validasi XES |
| `EVIDENCE_ROW_BG` / `FG` | `#EFF6FF` / `#1E3A8A` | Sorotan baris event bukti pada Case Explorer |

### 2.2 Tipografi & Geometri (Windows Native)
* **Font UI Utama**: `"Segoe UI", "Inter", sans-serif`
* **Font Monospace (Data/ID/Timestamp)**: `"Cascadia Mono", "Consolas", monospace`
* **Skala Ukuran**:
  * Page Title: `18pt`, Bold
  * Section Title: `12pt`, SemiBold
  * KPI Metric Value: `22pt`, Bold
  * Body & Table Cell: `10pt`, Regular
  * Metadata / Badge / Caption: `9pt`, Medium
* **Spacing**: Grid dasar `8px`, padding konten halaman `20px`, jarak antar kartu `12px`, radius sudut kartu `8px`, radius tombol/input `6px`, tinggi baris tabel `32px`, ukuran jendela minimum `1200 x 760` px.

## 3. Tata Letak Application Shell (`ui/main_window.py`)

```text
+-----------------------------------------------------------------------------+
| [Sidebar 230px - #0F172A]  | [Top Context Bar 56px - #FFFFFF]               |
|                            |  Active File: BPI Challenge 2017.xes.gz        |
|  BPIC17 ANALYZER           |  31,509 cases | 1,202,267 events               |
|  Process Mining Desktop    |  [Import XES]  [Export All Summary]  [About]   |
|                            +------------------------------------------------+
|  DATA                      | [Main Workspace - QStackedWidget - #F6F8FA]    |
|   | Overview               |                                                |
|                            |  Page Title + Subtitle   [Reset] [Run/Re-run]  |
|  EXERCISES                 |  +------------------------------------------+  |
|   | Exercise 11.7 (A-E)    |  | Audit Metadata: Filter Rule & Denominator|  |
|   | Exercise 11.15         |  +------------------------------------------+  |
|   | Exercise 11.18         |  +----------+ +----------+ +----------+        |
|   | Exercise 11.22         |  | KPI Card | | KPI Card | | KPI Card |        |
|                            |  +----------+ +----------+ +----------+        |
|  INSPECTION                |  +------------------------------------------+  |
|   | Case Explorer          |  | Search Case ID ...   [Inspect] [Export]  |  |
|                            |  | Virtualized QTableView (Sortable)        |  |
|                            |  +------------------------------------------+  |
|                            +------------------------------------------------+
|                            | [Status Bar 28px] Ready | [ProgressBar]        |
+-----------------------------------------------------------------------------+
```

## 4. Spesifikasi Tampilan per Layar

### 4.1 Empty State (Sebelum File XES Diimpor)
* Kartu terpusat (`max-width: 560px`) dengan judul `No Event Log Loaded`.
* Menjelaskan format yang didukung (`.xes`, `.xes.gz`) dan daftar atribut yang akan divalidasi (`case:concept:name`, `concept:name`, `time:timestamp`, `lifecycle:transition`, `org:resource`).
* Satu tombol CTA utama: `Import Event Log (.xes / .xes.gz)`.

### 4.2 Overview (`ui/views/overview_view.py`) — F02
* **KPI Row (4 Kartu)**: `Total Unique Cases`, `Total Events`, `Mean Cycle Time (days)` (2 desimal, tooltip presisi penuh), `Log Time Span`.
* **Attribute Status Bar**: Badge teks `Lifecycle: Detected / Missing`, `Resource: Detected / Missing`, dan tombol `View Attributes` untuk menampilkan seluruh kolom terdeteksi pada dialog ringkas.
* **Area Utama (2 Tab Internal / Splitter)**:
  1. `Activity Frequencies`: `Activity Name`, `Event Count`, `% of Total Events`.
  2. `All Cases & Durations`: Search box Case ID + `QTableView` virtualized (`Case ID`, `Event Count`, `Start Time (UTC)`, `End Time (UTC)`, `Duration (days)`) + tombol `Inspect Selected Case` (dan *double-click* baris untuk melompat ke Case Explorer).

### 4.3 Exercise 11.7 (`ui/views/ex11_7_view.py`) — F03
* **Header Aksi**: Tombol `Run Analysis` / `Re-run`, `Reset`, `Export Summary CSV`, dan `Export Active Category CSV`.
* **5 Kartu Hasil (A–E)**:
  * **11.7 A**: Total Unique Cases (tag `ALL CASES`).
  * **11.7 B**: Mean Cycle Time All Cases dalam `days` (tag `ALL CASES`).
  * **11.7 C**: Successful Cases — count & mean `days` (tag `CONTAINS: O_Accepted`).
  * **11.7 D**: Unsuccessful Cases — count & mean `days` (tag `CONTAINS: O_Refused`).
  * **11.7 E**: Canceled Cases — count & mean `days` (tag `ENDPOINT: O_Cancelled`).
* **Panel Inspeksi Kategori**: Segmented tab (`11.7 C — Successful`, `11.7 D — Unsuccessful`, `11.7 E — Canceled`) -> *Audit Metadata Panel* (menjelaskan aturan `contains` vs `endpoint` serta sifat non-eksklusif C & D) -> search box Case ID -> `QTableView` daftar case terpilih + tombol `Inspect Selected Case`.

### 4.4 Exercise 11.15 (`ui/views/ex11_15_view.py`) — F04
* **Header Aksi**: `Run Analysis`, `Reset`, `Export Cases CSV`.
* **Banner Peringatan**: Tampil otomatis dengan gaya `BADGE_WARN` bila `lifecycle:transition` tidak tersedia pada log.
* **KPI & Audit Panel**: `Matched Cases`, `Total Active Cases`, serta teks aturan eksplisit `concept:name == "W_Assess Potential Fraud" (case-insensitive) AND lifecycle:transition == "complete" (>= 2 occurrences per case)`.
* **Tabel Bukti**: `Case ID`, `Complete Occurrences`, `Case Duration (days)`, `Completed Event Timestamps` + tombol `Inspect Selected Case`.

### 4.5 Exercise 11.18 (`ui/views/ex11_18_view.py`) — F05
* **Header Aksi**: `Run Analysis`, `Reset`, `Export Cases CSV`.
* **Banner Peringatan**: Tampil otomatis bila `lifecycle:transition` atau `org:resource` tidak tersedia, atau catatan informatif bila ada event complete dengan resource kosong/`UNKNOWN` yang dikecualikan.
* **KPI & Audit Panel**: `Matched Unique Cases`, `Qualifying (Case, Resource) Pairs`, `Excluded Missing-Resource Events`, serta teks aturan eksplisit.
* **Tabel Bukti**: `Case ID`, `Resource ID`, `Complete Count by Resource`, `Case Duration (days)`, `Completed Event Timestamps` + tombol `Inspect Selected Case`.

### 4.6 Exercise 11.22 (`ui/views/ex11_22_view.py`) — F06
* **Header Aksi**: `Run Analysis`, `Reset`, `Export Cases CSV`.
* **KPI Row (3 Kartu)**: `Matched Cases`, `Percentage of Active Log` (beserta subteks denominator eksplisit `matched / total_cases`), `Total Active Cases (Denominator)`.
* **Audit Panel**: Menegaskan aturan trace-level `eventually follows` (`i < j`, tidak harus bersebelahan, bukan filter endpoint).
* **Tabel Pasangan Bukti**: `Case ID`, `First O_Cancelled Time`, `Following O_Accepted Time`, `Events Between`, `Same-Timestamp Tie`, `Case Duration (days)` + tombol `Inspect Timeline in Case Explorer`.

### 4.7 Case Explorer (`ui/views/case_explorer_view.py`) — F07
* **Splitter Horizontal**:
  * **Panel Kiri (~300px)**: Dropdown sumber kasus (`All Cases`, `11.7 C`, `11.7 D`, `11.7 E`, `11.15`, `11.18`, `11.22`), input pencarian Case ID, dan daftar case virtualized.
  * **Panel Kanan**: Kartu metadata case terpilih (`Case ID`, `Event Count`, `Start Time`, `End Time`, `Duration (days)`, `Evidence Context`) + `QTableView` kronologis seluruh event (`#`, `Timestamp (UTC)`, `Activity`, `Lifecycle`, `Resource`, `Evidence`) dengan highlight `EVIDENCE_ROW_BG` pada baris bukti.

### 4.8 Dialog About
Menampilkan nama & versi aplikasi, versi Python, PM4Py, pandas, numpy, PySide6, serta platform OS demi reproduktibilitas eksperimen.