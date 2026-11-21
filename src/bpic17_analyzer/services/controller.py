"""Application state controller coordinating LogContext, cached results, and QThreadPool jobs."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QThreadPool, Signal

from bpic17_analyzer.core.analyzers.ex11_7 import analyze_exercise_11_7
from bpic17_analyzer.core.analyzers.ex11_15 import analyze_exercise_11_15
from bpic17_analyzer.core.analyzers.ex11_18 import analyze_exercise_11_18
from bpic17_analyzer.core.analyzers.ex11_22 import analyze_exercise_11_22
from bpic17_analyzer.core.exporter import export_cases_csv, export_summary_csv
from bpic17_analyzer.core.loader import load_xes_log
from bpic17_analyzer.core.models import AnalysisResult, LogContext, OverviewResult
from bpic17_analyzer.core.overview import compute_overview
from bpic17_analyzer.services.worker import BackgroundWorker


class AppStateController(QObject):
    """Single source of runtime state for the desktop UI, backed by QThreadPool workers."""

    busyChanged = Signal(bool, str)
    statusMessage = Signal(str)
    logLoaded = Signal(object, object)  # (LogContext, OverviewResult)
    logLoadFailed = Signal(str)
    analysisCompleted = Signal(str, object)  # (group_key, result or dict[str, AnalysisResult])
    analysisReset = Signal(str)  # group_key
    exportCompleted = Signal(str)  # output file path string
    errorOccurred = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._thread_pool = QThreadPool.globalInstance()
        self._active_workers: set[BackgroundWorker] = set()
        self._is_busy = False
        self._log_context: LogContext | None = None
        self._overview: OverviewResult | None = None
        self._results: dict[str, AnalysisResult] = {}

    @property
    def is_busy(self) -> bool:
        return self._is_busy

    @property
    def log_context(self) -> LogContext | None:
        return self._log_context

    @property
    def overview(self) -> OverviewResult | None:
        return self._overview

    @property
    def results(self) -> dict[str, AnalysisResult]:
        return dict(self._results)

    def get_result(self, code: str) -> AnalysisResult | None:
        return self._results.get(code)

    def import_log(self, file_path: Path | str) -> bool:
        """Load and index a .xes or .xes.gz file asynchronously."""
        path = Path(file_path)
        return self._launch_task(
            task_id="import_log",
            busy_label=f"Importing {path.name}...",
            fn=self._load_and_compute_overview,
            args=(path,),
            on_success=self._handle_import_success,
            on_error=self._handle_import_error,
        )

    def run_exercise_11_7(self) -> bool:
        if self._log_context is None:
            self.errorOccurred.emit("Import an event log before running Exercise 11.7.")
            return False
        ctx = self._log_context
        return self._launch_task(
            task_id="run_11_7",
            busy_label="Running Exercise 11.7 (A-E)...",
            fn=analyze_exercise_11_7,
            args=(ctx,),
            on_success=self._handle_11_7_success,
            on_error=self._handle_generic_error,
        )

    def run_exercise_11_15(self) -> bool:
        return self._run_single_exercise(
            task_id="run_11_15",
            code="11.15",
            busy_label="Running Exercise 11.15...",
            fn=analyze_exercise_11_15,
        )

    def run_exercise_11_18(self) -> bool:
        return self._run_single_exercise(
            task_id="run_11_18",
            code="11.18",
            busy_label="Running Exercise 11.18...",
            fn=analyze_exercise_11_18,
        )

    def run_exercise_11_22(self) -> bool:
        return self._run_single_exercise(
            task_id="run_11_22",
            code="11.22",
            busy_label="Running Exercise 11.22...",
            fn=analyze_exercise_11_22,
        )

    def reset_exercise(self, group_key: str) -> None:
        """Clear cached results for a single exercise group without re-opening the XES file."""
        if self._is_busy:
            return
        if group_key == "11.7":
            for code in ("11.7_A", "11.7_B", "11.7_C", "11.7_D", "11.7_E"):
                self._results.pop(code, None)
        else:
            self._results.pop(group_key, None)
        self.analysisReset.emit(group_key)
        self.statusMessage.emit(f"Reset results for Exercise {group_key}.")

    def export_all_summary(self, output_path: Path | str) -> bool:
        """Ensure all 8 mandatory answers are computed and export summary CSV in background."""
        if self._log_context is None:
            self.errorOccurred.emit("Import an event log before exporting summary CSV.")
            return False
        ctx = self._log_context
        existing = dict(self._results)
        path = Path(output_path)
        return self._launch_task(
            task_id="export_all_summary",
            busy_label=f"Computing & exporting summary to {path.name}...",
            fn=self._compute_missing_and_export_summary,
            args=(ctx, existing, path),
            on_success=self._handle_export_all_success,
            on_error=self._handle_generic_error,
        )

    def export_summary(self, results: Sequence[AnalysisResult], output_path: Path | str) -> bool:
        """Export provided AnalysisResult list to summary CSV in background."""
        path = Path(output_path)
        return self._launch_task(
            task_id="export_summary",
            busy_label=f"Exporting summary CSV to {path.name}...",
            fn=export_summary_csv,
            args=(list(results), path),
            on_success=self._handle_export_success,
            on_error=self._handle_generic_error,
        )

    def export_cases(self, result: AnalysisResult, output_path: Path | str) -> bool:
        """Export matched cases of a single AnalysisResult to CSV in background."""
        path = Path(output_path)
        return self._launch_task(
            task_id="export_cases",
            busy_label=f"Exporting cases CSV to {path.name}...",
            fn=export_cases_csv,
            args=(result, path),
            on_success=self._handle_export_success,
            on_error=self._handle_generic_error,
        )

    def wait_for_idle(self, timeout_ms: int = 30000) -> bool:
        """Wait for all active QThreadPool tasks to finish (primarily for tests)."""
        return self._thread_pool.waitForDone(timeout_ms)

    def _run_single_exercise(
        self,
        *,
        task_id: str,
        code: str,
        busy_label: str,
        fn: Callable[[LogContext], AnalysisResult],
    ) -> bool:
        if self._log_context is None:
            self.errorOccurred.emit(f"Import an event log before running Exercise {code}.")
            return False
        ctx = self._log_context
        return self._launch_task(
            task_id=task_id,
            busy_label=busy_label,
            fn=fn,
            args=(ctx,),
            on_success=lambda _tid, res: self._handle_single_success(code, res),
            on_error=self._handle_generic_error,
        )

    def _launch_task(
        self,
        *,
        task_id: str,
        busy_label: str,
        fn: Callable[..., Any],
        args: tuple[Any, ...],
        on_success: Callable[[str, Any], None],
        on_error: Callable[[str, str], None],
    ) -> bool:
        if self._is_busy:
            self.statusMessage.emit("Another background task is currently running.")
            return False

        self._set_busy(True, busy_label)
        worker = BackgroundWorker(task_id, fn, *args)
        self._active_workers.add(worker)

        def _cleanup_and_succeed(tid: str, payload: Any) -> None:
            self._active_workers.discard(worker)
            self._set_busy(False, "Ready")
            on_success(tid, payload)

        def _cleanup_and_fail(tid: str, err: str) -> None:
            self._active_workers.discard(worker)
            self._set_busy(False, "Ready")
            on_error(tid, err)

        worker.signals.finished.connect(_cleanup_and_succeed)
        worker.signals.error.connect(_cleanup_and_fail)
        self._thread_pool.start(worker)
        return True

    def _set_busy(self, busy: bool, message: str) -> None:
        self._is_busy = busy
        self.busyChanged.emit(busy, message)
        self.statusMessage.emit(message)

    @staticmethod
    def _load_and_compute_overview(path: Path) -> tuple[LogContext, OverviewResult]:
        ctx = load_xes_log(path)
        overview = compute_overview(ctx)
        return ctx, overview

    @staticmethod
    def _compute_missing_and_export_summary(
        ctx: LogContext,
        existing: dict[str, AnalysisResult],
        output_path: Path,
    ) -> tuple[dict[str, AnalysisResult], Path]:
        computed = dict(existing)
        if not all(k in computed for k in ("11.7_A", "11.7_B", "11.7_C", "11.7_D", "11.7_E")):
            computed.update(analyze_exercise_11_7(ctx))
        if "11.15" not in computed:
            computed["11.15"] = analyze_exercise_11_15(ctx)
        if "11.18" not in computed:
            computed["11.18"] = analyze_exercise_11_18(ctx)
        if "11.22" not in computed:
            computed["11.22"] = analyze_exercise_11_22(ctx)

        ordered_codes = [
            "11.7_A",
            "11.7_B",
            "11.7_C",
            "11.7_D",
            "11.7_E",
            "11.15",
            "11.18",
            "11.22",
        ]
        ordered_results = [computed[code] for code in ordered_codes]
        saved_path = export_summary_csv(ordered_results, output_path)
        return computed, saved_path

    def _handle_import_success(self, _tid: str, payload: Any) -> None:
        ctx, overview = payload
        self._log_context = ctx
        self._overview = overview
        self._results.clear()
        self.logLoaded.emit(ctx, overview)
        self.statusMessage.emit(
            f"Loaded {ctx.file_path.name}: {overview.total_cases:,} cases, "
            f"{overview.total_events:,} events."
        )

    def _handle_import_error(self, _tid: str, message: str) -> None:
        self.logLoadFailed.emit(message)
        self.statusMessage.emit("Import failed. Previous log state preserved.")

    def _handle_11_7_success(self, _tid: str, payload: Any) -> None:
        results_dict: dict[str, AnalysisResult] = payload
        self._results.update(results_dict)
        self.analysisCompleted.emit("11.7", results_dict)
        self.statusMessage.emit("Completed Exercise 11.7 (A-E).")

    def _handle_single_success(self, code: str, result: AnalysisResult) -> None:
        self._results[code] = result
        self.analysisCompleted.emit(code, result)
        self.statusMessage.emit(
            f"Completed Exercise {code}: {result.matched_case_count:,} matched case(s)."
        )

    def _handle_export_all_success(self, _tid: str, payload: Any) -> None:
        computed, saved_path = payload
        new_11_7 = not all(
            k in self._results for k in ("11.7_A", "11.7_B", "11.7_C", "11.7_D", "11.7_E")
        )
        new_15 = "11.15" not in self._results
        new_18 = "11.18" not in self._results
        new_22 = "11.22" not in self._results

        self._results.update(computed)
        if new_11_7:
            self.analysisCompleted.emit(
                "11.7",
                {k: computed[k] for k in ("11.7_A", "11.7_B", "11.7_C", "11.7_D", "11.7_E")},
            )
        if new_15:
            self.analysisCompleted.emit("11.15", computed["11.15"])
        if new_18:
            self.analysisCompleted.emit("11.18", computed["11.18"])
        if new_22:
            self.analysisCompleted.emit("11.22", computed["11.22"])

        self.exportCompleted.emit(str(saved_path))
        self.statusMessage.emit(f"Exported complete summary CSV to {saved_path}.")

    def _handle_export_success(self, _tid: str, saved_path: Path) -> None:
        self.exportCompleted.emit(str(saved_path))
        self.statusMessage.emit(f"Exported CSV to {saved_path}.")

    def _handle_generic_error(self, _tid: str, message: str) -> None:
        self.errorOccurred.emit(message)
        self.statusMessage.emit("Operation failed.")
