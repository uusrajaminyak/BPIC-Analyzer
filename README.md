# Process Mining Studio (Desktop Analytics, Discovery & Evaluation)

General-purpose desktop Process Mining application built with Python, PM4Py, pandas, and PySide6. Extends the Stage 1 BPIC17 Event Log Analyzer (`src/bpic17_analyzer/`) into a Disco-inspired **Process Mining Studio** supporting dynamic case filtering, Alpha & Inductive Miner process discovery, interactive Petri net visualization with a live Token-Game Simulator, and model correctness/quality evaluation (FBPM Exercise 11.10 on the Sepsis Cases Event Log) while preserving 100% of Stage 1 BPIC17 capabilities.

---

## Key Capabilities

### General Workspace (Any `.xes` / `.xes.gz` Event Log)
- **XES Import & Schema Validation (`F01`, `F08`)**: Native Windows file dialog for `.xes` and `.xes.gz` via `pm4py.read_xes`, mandatory column checks (`case:concept:name`, `concept:name`, `time:timestamp`), optional column detection (`lifecycle:transition`, `org:resource`), UTC timestamp normalization, and deterministic canonical sorting (`["case:concept:name", "time:timestamp", "_original_order"]` with `kind="mergesort"`).
- **Event Log Overview (`F02`)**: Total unique cases, total events, UTC time span, mean & median cycle time (days), activity frequencies, searchable/sortable table of all cases, and an **Attributes** dialog showing explicit **Key Attribute Mapping** (`case:concept:name`, `concept:name`, `time:timestamp`, `lifecycle:transition`, `org:resource`) plus all detected XES columns.
- **Filter Studio (`FR-13`, Disco-style)**: Dynamic case-level filter pipeline with 6 rule types populated strictly from the active event log (`Activity/Resource Contains`, `Activity/Resource Exclude`, `Endpoints Start/End`, `Follower Eventually/Directly`, `Rework & Optional Same-Resource`, `Case Duration Range`). Produces an `Active Working Log` without cutting events or distorting trace cycle times, with a Top Bar status badge (`Full Log` vs `Filtered: X / Y cases`) and one-click `Reset Filter`.
- **Case Explorer (`F07`)**: O(1) trace slice lookup with dynamic **Filter by Activity** populated from the active log, chronological event table, and automatic preset evidence highlighting when optional Chapter 11 presets are run.
- **Process Discovery & Interactive Petri Net (`F09`, `F10`, Option B)**:
  - Official PM4Py **Alpha Miner (Default)** (`pm4py.discover_petri_net_alpha`) and **Inductive Miner (`noise_threshold=0.0`)** (`pm4py.discover_petri_net_inductive`), evaluated one model at a time on the exact same `Active Working Log` with explicit Initial/Final Marking display and exclusive `discovery_time_seconds` measurement.
  - Native `QGraphicsScene` / `QGraphicsView` canvas laid out with Graphviz (`dot -Tjson`, with deterministic BFS fallback + warning if `dot` is unavailable): Place, Labeled Transition, Silent Transition (`tau`), directional Arcs updating live when nodes are dragged, initial marking indicator, double-ring final marking indicator, legend, readable zoom/pan/fit/reset layout, Node Inspector, and **PNG** (2x high-res) + **SVG** export.
  - **Live Token-Game Simulator**: Powered by PM4Py `ClassicSemantics` on a defensive copy of `initial_marking` (never mutating `net`/`im`/`fm`), highlighting enabled transitions in green, active tokens in blue, last-fired trail in amber, click-to-fire, `Step`, `Play / Pause` (with 100-step unbounded-net safety cap), `Follow` auto-camera, `Reset`, firing history, and `Final Marking Reached` / `Deadlock` detection.
- **Soundness & 4 Quality Dimensions (`F11`, `F12`)**:
  - `pm4py.check_soundness(net, im, fm)` with defensive tuple unpacking (`(is_sound, diagnostics)`) and bounded subprocess timeout (default `30s`) so complex nets never freeze the UI.
  - Isolated evaluation of `pm4py.fitness_token_based_replay` (`log_fitness`), `pm4py.precision_token_based_replay`, `pm4py.generalization_tbr`, and `pm4py.simplicity_petri_net`. Failures or non-finite values are reported honestly as `N/A` with the technical reason—never replaced by `0` and never showing stale results from a previous model.
  - Export full experiment metadata, soundness, and 4 metrics to UTF-8 BOM CSV (`utf-8-sig`).

### FBPM Chapter 11 Presets (Stage 1 BPIC17 — Preserved Without Regression)
- **Exercise 11.7 (A-E)** (`F03`), **Exercise 11.15** (`F04`), **Exercise 11.18** (`F05`), **Exercise 11.22** (`F06`), Case Explorer evidence links, and summary/case CSV exports (`F07`).

---

## Architecture (3-Layer Strict Separation)

Package root remains `src/bpic17_analyzer/` for full Stage 1 compatibility:

1. **`core/` (Pure Python / PM4Py / pandas — ZERO `PySide6` imports)**:
   - Stage 1: `constants.py`, `models.py`, `loader.py`, `durations.py`, `overview.py`, `explorer.py`, `exporter.py`, `analyzers/` (`ex11_7.py`, `ex11_15.py`, `ex11_18.py`, `ex11_22.py`).
   - Stage 2: `filters.py`, `discovery.py`, `evaluation.py`, `petri_layout.py`, `simulator.py`.
2. **`services/` (Non-Blocking Concurrency & Anti-Stale State)**:
   - `worker.py` (`QRunnable` + `WorkerSignals`) and `controller.py` (`AppStateController` separating `raw_log_context` vs `active_log_context` and clearing stale downstream state automatically).
3. **`ui/` (PySide6 Enterprise UI — ZERO Emojis)**:
   - `theme.py`, `models/dataframe_model.py`, `widgets/` (`kpi_card.py`, `audit_panel.py`, `empty_state.py`, `petri_canvas.py`), `views/` (`overview_view.py`, `filter_studio_view.py`, `discovery_view.py`, `case_explorer_view.py`, `ex11_7_view.py`, `ex11_15_view.py`, `ex11_18_view.py`, `ex11_22_view.py`), and `main_window.py`.

---

## Windows Installation & Prerequisites

### Prerequisites
- Windows 10/11 (64-bit)
- Python **3.11** or **3.12** (recommended: `3.12.5`)
- **Graphviz** system binary (`dot.exe`) for optimal Petri net layout:
  - Download/install Graphviz for Windows (e.g., `C:\Program Files\Graphviz\bin\dot.exe`) and add `C:\Program Files\Graphviz\bin` to the Windows `PATH`.
  - Verify in PowerShell: `dot -V`
  - If `dot` is not installed, the app automatically falls back to a layered BFS layout and displays a warning banner.

### Virtual Environment Setup (PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

---

## Launching the Application

```powershell
# Using virtual environment directly
.\.venv\Scripts\python.exe src\bpic17_analyzer\main.py

# Or as a module (when src is on PYTHONPATH or .pth)
.\.venv\Scripts\python.exe -m bpic17_analyzer.main
```

### Datasets Supported
- **Sepsis Cases - Event Log** (Stage 2 / Exercise 11.10): 4TU.ResearchData (`https://data.4tu.nl/articles/dataset/Sepsis_Cases_-_Event_Log/12707639`, alias `http://tinyurl.com/SepsisLog`). Place locally (excluded from git by `.gitignore`) and open via **Import XES**.
- **BPI Challenge 2017** (Stage 1 / FBPM Ch. 11): 4TU.ResearchData (`doi:10.4121/uuid:5f3067df-f10b-45da-b98b-86ae4c7a310b`). Excluded from git by `.gitignore`.
- **Synthetic Edge-Case Sample**: Tracked at `sample_data/synthetic_edge_cases.xes` for quick live demonstration.

---

## Running Tests (`pytest`)

### 1. Fast Unit & Headless UI Suite (Default)
```powershell
.\.venv\Scripts\python.exe -m pytest
```
Integration tests (`test_bpic17_integration.py` and `test_sepsis_integration.py`) skip automatically unless their dataset environment variables are set.

### 2. Sepsis Cases Integration Validation (Exercise 11.10)
```powershell
$env:SEPSIS_XES_PATH = "E:\Semester 5\Datmin\Sepsis Cases - Event Log.xes.gz"
.\.venv\Scripts\python.exe -m pytest tests/test_sepsis_integration.py -s
```

### 3. BPIC17 Integration Regression Suite (Stage 1)
```powershell
$env:BPIC17_XES_PATH = "E:\Semester 5\Datmin\BPI Challenge 2017.xes.gz"
.\.venv\Scripts\python.exe -m pytest tests/test_bpic17_integration.py -s
```

### Preflight Inspection Scripts
```powershell
.\.venv\Scripts\python.exe scripts\inspect_sepsis_and_pm4py.py "E:\Semester 5\Datmin\Sepsis Cases - Event Log.xes.gz"
.\.venv\Scripts\python.exe scripts\inspect_xes.py "E:\Semester 5\Datmin\BPI Challenge 2017.xes.gz"
```

---

## Exercise 11.10 Experiment Configuration & Observed Sepsis Results

Both discovery algorithms run on the exact same canonical **Sepsis Cases** log (`1,050` cases, `15,214` events, `16` unique activities, `PM4Py 2.7.23.13`):

| Dimension | Alpha Miner (Default) | Inductive Miner (`noise_threshold=0.0`) |
| :--- | :--- | :--- |
| Exclusive Discovery Time | `0.0417 s` | `0.6425 s` |
| Structure (`P / T (tau) / A`) | `6 / 16 (0) / 34` | `39 / 50 (34) / 116` |
| Soundness (`check_soundness`) | `Not Sound` (not a workflow net) | `N/A` (WOFLAN exceeded 30s timeout) |
| Fitness (`log_fitness`, TBR) | `0.2659` (`0.00%` fitting traces) | `1.0000` (`100.00%` fitting traces) |
| Precision (TBR) | `0.4426` | `0.2576` |
| Generalization (TBR) | `0.9132` | `0.9025` |
| Simplicity (Petri Net) | `0.4783` | `0.6224` |

---

## Documentation & Experiment Reports
- Stage 1 Revision Log & BPIC17 Regression Proof: `docs/REVISION_LOG_TAHAP1.md`
- Exercise 11.10 Experiment Configuration, Sepsis Results & Interpretation: `docs/EXPERIMENT_REPORT_EX11_10.md`

---

## Known Limitations

- **WOFLAN Soundness Complexity on Large Concurrent Nets**: On the full Sepsis Inductive Miner Petri net (`39` places, `34` silent `tau` transitions, `116` arcs), PM4Py's `check_soundness` (WOFLAN) exceeds 30 seconds due to state-space/invariant complexity—verified with both `scipy` and `pulp[cbc]==4.3.1`. The application bounds `check_soundness` in an isolated subprocess (default `30s`) and reports `N/A` with the exact timeout message rather than hanging or fabricating a score.
- **TBR Precision Runtime**: Computing `pm4py.precision_token_based_replay` on the full Sepsis Inductive Miner model evaluates `5,886` prefix states and takes ~32-35 seconds on a background thread.
- **BPIC17 `11.7 E` Rounding Note**: Exact mean cycle time across the `4,436` full unfiltered BPIC17 cases ending in `O_Cancelled` is `23.5104` days (compared with truncated integer `"23 days"` in the Disco-based reference PDF); exact computed values are preserved without manipulation.
