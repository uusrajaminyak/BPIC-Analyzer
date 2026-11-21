# Project Directory Scaffold & Initial Setup

## 1. Struktur Direktori Target

```text
Datmin/
|-- docs/
|   |-- PRD.md
|   |-- SRS.md
|   |-- ARCHITECTURE_AND_ALGORITHMS.md
|   |-- UI_DESIGN_SPEC.md
|   |-- ANTIGRAVITY_EXECUTION_PLAN.md
|   `-- PROJECT_SCAFFOLD.md
|-- sample_data/
|   `-- .gitkeep                         # Tempat synthetic_edge_cases.xes (bukan BPIC17 besar)
|-- scripts/
|   `-- inspect_xes.py                   # Step 0: inspeksi skema & 26 aktivitas aktual lokal
|-- src/
|   `-- bpic17_analyzer/
|       |-- __init__.py
|       |-- main.py                      # Entry point aplikasi PySide6
|       |-- core/                        # ZERO PySide6 imports
|       |   |-- __init__.py
|       |   |-- constants.py             # Kolom XES & target aktivitas default
|       |   |-- models.py                # Dataclasses kontrak data
|       |   |-- loader.py                # F01: pm4py.read_xes, validasi, canonical sort, slices
|       |   |-- durations.py             # Precompute case_summary_df & mean cycle time
|       |   |-- overview.py              # F02: KPI dasar & frekuensi aktivitas
|       |   |-- explorer.py              # F07: O(1) trace lookup & tag evidence
|       |   |-- exporter.py              # F07: ekspor CSV (utf-8-sig)
|       |   `-- analyzers/
|       |       |-- __init__.py
|       |       |-- ex11_7.py            # F03: Exercise 11.7 A-E
|       |       |-- ex11_15.py           # F04: Exercise 11.15
|       |       |-- ex11_18.py           # F05: Exercise 11.18
|       |       `-- ex11_22.py           # F06: Exercise 11.22
|       |-- services/
|       |   |-- __init__.py
|       |   |-- worker.py                # QRunnable + WorkerSignals + QThreadPool
|       |   `-- controller.py            # AppStateController (LogContext & cache hasil)
|       `-- ui/
|           |-- __init__.py
|           |-- theme.py                 # Palet, tipografi, QSS terpusat (zero emoji)
|           |-- main_window.py           # App Shell, Sidebar, TopBar, StatusBar, About
|           |-- models/
|           |   |-- __init__.py
|           |   `-- dataframe_model.py   # QAbstractTableModel + evidence row highlight
|           |-- widgets/
|           |   |-- __init__.py
|           |   |-- kpi_card.py
|           |   |-- audit_panel.py
|           |   `-- empty_state.py
|           `-- views/
|               |-- __init__.py
|               |-- overview_view.py
|               |-- ex11_7_view.py
|               |-- ex11_15_view.py
|               |-- ex11_18_view.py
|               |-- ex11_22_view.py
|               `-- case_explorer_view.py
|-- tests/
|   |-- __init__.py
|   |-- conftest.py                      # Factory DataFrame & file .xes sintetis
|   |-- test_loader.py
|   |-- test_durations_and_11_7.py
|   |-- test_11_15_and_11_18.py
|   |-- test_11_22.py
|   |-- test_explorer_and_exporter.py
|   `-- test_bpic17_integration.py
|-- .gitignore
|-- pyproject.toml
|-- requirements.txt
`-- README.md
```

## 2. Langkah Setup Cepat di Windows (PowerShell)
1. Jalankan skrip PowerShell pembuatan kerangka folder di direktori kerja pilihanmu.
2. Simpan keenam file markdown ini ke dalam folder `Datmin\docs\`.
3. Masuk ke folder proyek dan siapkan virtual environment Python 3.11/3.12:
   ```powershell
   cd Datmin
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install --upgrade pip
   pip install -r requirements.txt
   ```
4. Buka folder `Datmin` di Antigravity IDE dan arahkan agent membaca seluruh `docs\*.md` lalu mulai dari **Step 0** pada `docs\ANTIGRAVITY_EXECUTION_PLAN.md`.