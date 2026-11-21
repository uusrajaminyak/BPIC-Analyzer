# BPIC17 Event Log Analyzer

Desktop Process Mining application built with Python, PM4Py, pandas, and PySide6 to dynamically analyze XES event logs (`.xes` / `.xes.gz`) and answer the mandatory Chapter 11 exercises from *Fundamentals of Business Process Management* (FBPM) on the BPI Challenge 2017 dataset.

---

## Features & Scope

- **XES Import & Schema Validation (`F01`)**: Native Windows file dialog for `.xes` and `.xes.gz`, parsed via `pm4py.read_xes`, with mandatory column validation (`case:concept:name`, `concept:name`, `time:timestamp`), optional attribute detection (`lifecycle:transition`, `org:resource`), UTC timestamp normalization, and deterministic canonical sorting.
- **Event Log Overview (`F02`)**: Total unique cases, total events, log UTC time span, mean and median cycle times (in days), activity frequency table, and a searchable/sortable virtualized table of all cases.
- **Exercise 11.7 A-E (`F03`)**:
  - `11.7 A`: Total unique cases.
  - `11.7 B`: Mean cycle time across all unique cases (days, including `0.0`-day traces).
  - `11.7 C`: Successful cases (`contains` `O_Accepted`) and mean full-trace cycle time.
  - `11.7 D`: Unsuccessful cases (`contains` `O_Refused`) and mean full-trace cycle time (non-exclusive with C).
  - `11.7 E`: Canceled cases (`endpoint` == `O_Cancelled`) and mean full-trace cycle time.
- **Exercise 11.15 (`F04`)**: Cases with `>= 2` `complete` occurrences (`lifecycle:transition == "complete"`) of `W_Assess Potential Fraud` (trimmed, case-insensitive exact match).
- **Exercise 11.18 (`F05`)**: Unique cases with `>= 2` `complete` occurrences of `W_Assess Potential Fraud` performed by the same identified `org:resource` (explicitly excluding `NaN`, `None`, empty/whitespace, and `"UNKNOWN"`).
- **Exercise 11.22 (`F06`)**: Trace-level `eventually follows` ordering (`i < j`, non-adjacent allowed) where `O_Cancelled` precedes `O_Accepted`, with explicit denominator percentage and evidence event pairs.
- **Case Explorer & CSV Export (`F07`)**: O(1) trace lookup using precomputed contiguous row slices, visual highlighting of evidence events, per-exercise Audit Metadata panels, Reset/Re-run without reloading the file, About environment dialog, and UTF-8 with BOM (`utf-8-sig`) CSV exports for Microsoft Excel on Windows.

---

## Architecture

The codebase strictly follows a 3-layer separation under `src/bpic17_analyzer/`:

1. **`core/` (Pure Python / PM4Py / pandas — zero `PySide6` imports)**:
   - `constants.py`, `models.py`, `loader.py`, `durations.py`, `overview.py`, `explorer.py`, `exporter.py`, and `analyzers/` (`ex11_7.py`, `ex11_15.py`, `ex11_18.py`, `ex11_22.py`).
2. **`services/` (Concurrency & Application State)**:
   - `worker.py` (`QRunnable` + `WorkerSignals`) and `controller.py` (`AppStateController` on `QThreadPool`) ensuring all XES parsing, analysis, and CSV export tasks remain non-blocking.
3. **`ui/` (PySide6 Presentation Layer)**:
   - `theme.py`, `models/dataframe_model.py` (`QAbstractTableModel` + `QSortFilterProxyModel`), `widgets/` (`kpi_card.py`, `audit_panel.py`, `empty_state.py`), `views/` (`overview_view.py`, `ex11_7_view.py`, `ex11_15_view.py`, `ex11_18_view.py`, `ex11_22_view.py`, `case_explorer_view.py`), and `main_window.py`.

---

## Windows Installation & Setup

### Prerequisites
- Windows 10/11 (64-bit)
- Python **3.11** or **3.12**

### Virtual Environment Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If `bpic17_analyzer` is not installed as an editable package, set `PYTHONPATH=src` before running module commands (or run with `.venv\Scripts\python.exe src\bpic17_analyzer\main.py`).

---

## Running the Application

```powershell
# Activate virtual environment
.\.venv\Scripts\Activate.ps1

# Launch the desktop GUI
python src\bpic17_analyzer\main.py
# Or (when src is on PYTHONPATH / .pth):
python -m bpic17_analyzer.main
```

### Demo Edge-Case Dataset
A ready-to-import synthetic XES file covering repeated activities, non-complete lifecycles, excluded `UNKNOWN` resources, multi-resource rework in one case, non-adjacent eventually-follows pairs, and identical-timestamp ties is included at:

- `sample_data/synthetic_edge_cases.xes`

---

## Running Tests (`pytest`)

### Unit & Headless UI Tests (Fast Suite)
```powershell
.\.venv\Scripts\python.exe -m pytest
```
The integration tests in `tests/test_bpic17_integration.py` automatically skip unless `BPIC17_XES_PATH` is set.

### Full BPIC17 Integration Validation
Download the BPI Challenge 2017 dataset separately (not tracked in git; excluded by `.gitignore`) and run:

```powershell
$env:BPIC17_XES_PATH = "E:\Semester 5\Datmin\BPI Challenge 2017.xes.gz"
.\.venv\Scripts\python.exe -m pytest tests/test_bpic17_integration.py -s
```

### Preflight Schema Inspection Script
```powershell
.\.venv\Scripts\python.exe scripts\inspect_xes.py "E:\Semester 5\Datmin\BPI Challenge 2017.xes.gz"
```

---

## Filter Methodology & Semantic Rules

1. **Canonical Deterministic Ordering**:
   Each imported event receives `_original_order = 0..N-1` before sorting via `mergesort` on `["case:concept:name", "time:timestamp", "_original_order"]`. Timestamps are normalized to UTC (`utc=True, format="mixed"`) to avoid Daylight Saving Time (`+01:00` / `+02:00`) cycle-time distortion.
2. **Pre-Filter Cycle Time Preservation**:
   `case_summary_df` is computed once from the complete canonical trace before any exercise filter runs. Case-level filtering (`contains`, `endpoint`, `eventually follows`) never trims events or distorts case cycle time.
3. **Activity Label Matching**:
   Target activity labels are matched using trimmed, case-insensitive exact matching (`val.strip().lower() == target.strip().lower()`). In BPIC17, the actual activity label is `'W_Assess potential fraud'` (lowercase `potential fraud`), and `'W_Shortened completion '` includes a trailing space in the raw XES.
4. **Complete-Only & Resource Hygiene (11.15 & 11.18)**:
   Only events with `lifecycle:transition == "complete"` are counted. Exercise 11.18 excludes `NaN`, `None`, empty/whitespace, and `"UNKNOWN"` (case-insensitive) resources, and reports unique qualifying cases.
5. **Trace-Level Eventually Follows (11.22)**:
   Evaluated on canonical trace positions `i < j` (non-adjacent allowed), cross-checked against `pm4py.filter_eventually_follows_relation`, and reported with the full active case count as denominator.

---

## Dataset Source & Reference Notes

- **Dataset**: BPI Challenge 2017 (`BPI Challenge 2017.xes.gz`)
- **Repository**: 4TU.ResearchData — `doi:10.4121/uuid:5f3067df-f10b-45da-b98b-86ae4c7a310b`
- **Large Dataset Exclusion**: The `.xes.gz` dataset is excluded from version control via `.gitignore` and must be provided locally at runtime.
- **Known Observation on Reference Precision (`11.7 E`)**:
  On the BPIC17 dataset, both the canonical endpoint filter and `pm4py.filter_end_activities` identify `4,436` cases ending in `O_Cancelled`. The exact mathematical mean cycle time across those `4,436` full unfiltered traces is `23.5104` days, whereas the Disco-based reference PDF (`BPIC-2017.pdf`) displays `"23 days"` (truncated integer-day formatting, similar to `16.8775` displayed as `16.8` in `11.7 D`). Exact computed values are preserved without manipulation.

---

## Known Limitations

- Process discovery algorithms (Alpha, Heuristics, Inductive Miner, Petri nets) and optional Section 12 features (fast/slow case split, distribution charts, DFG visualization, PDF export) are intentionally out of scope.
- Parsing the full compressed BPIC17 log (`1,202,267` events across `31,509` traces) via `pm4py.read_xes` without optional `r4pm` takes approximately 90-110 seconds in the background worker; progress remains non-blocking on the UI thread.
