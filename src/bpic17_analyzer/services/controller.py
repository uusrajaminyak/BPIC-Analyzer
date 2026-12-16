"""Application state controller coordinating raw/active logs, filters, discovery, and workers."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pandas as pd
from PySide6.QtCore import QObject, QThreadPool, Signal

from bpic17_analyzer.core.analyzers.ex11_7 import analyze_exercise_11_7
from bpic17_analyzer.core.analyzers.ex11_15 import analyze_exercise_11_15
from bpic17_analyzer.core.analyzers.ex11_18 import analyze_exercise_11_18
from bpic17_analyzer.core.analyzers.ex11_22 import analyze_exercise_11_22
from bpic17_analyzer.core.discovery import (
    DiscoveryAlgorithm,
    DiscoveryResult,
    discover_alpha,
    discover_heuristics,
    discover_inductive,
)
from bpic17_analyzer.core.evaluation import EvaluationResult, evaluate_model
from bpic17_analyzer.core.exporter import (
    export_cases_csv,
    export_comparison_csv,
    export_discovery_evaluation_csv,
    export_log_xes,
    export_summary_csv,
)
from bpic17_analyzer.core.filters import (
    FilterExecutionSummary,
    FilterRule,
    apply_filter_pipeline,
)
from bpic17_analyzer.core.loader import load_xes_log
from bpic17_analyzer.core.models import AnalysisResult, LogContext, OverviewResult
from bpic17_analyzer.core.overview import compute_overview
from bpic17_analyzer.core.petri_layout import PetriGraphLayout, compute_petri_net_layout
from bpic17_analyzer.services.worker import BackgroundWorker


class AppStateController(QObject):
    """Single source of runtime state for the desktop UI, backed by QThreadPool workers."""

    busyChanged = Signal(bool, str)
    statusMessage = Signal(str)
    logLoaded = Signal(object, object)  # (raw LogContext, OverviewResult)
    logLoadFailed = Signal(str)
    activeLogChanged = Signal(object, object, object)  # (active LogContext, OverviewResult, FilterExecutionSummary | None)
    analysisCompleted = Signal(str, object)  # (group_key, result or dict[str, AnalysisResult])
    analysisReset = Signal(str)  # group_key
    discoveryCleared = Signal()
    discoveryCompleted = Signal(object, object)  # (DiscoveryResult, PetriGraphLayout)
    evaluationCleared = Signal()
    evaluationCompleted = Signal(object)  # (EvaluationResult)
    comparisonUpdated = Signal(object)  # pd.DataFrame (Alpha | Heuristics | Inductive)
    exportCompleted = Signal(str)  # output file path string
    errorOccurred = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._thread_pool = QThreadPool.globalInstance()
        self._active_workers: set[BackgroundWorker] = set()
        self._is_busy = False

        # Stage 2 separation: raw_log_ctx (immutable full import) vs active_log_ctx (working log)
        self._raw_log_ctx: LogContext | None = None
        self._raw_overview: OverviewResult | None = None
        self._active_log_ctx: LogContext | None = None
        self._overview: OverviewResult | None = None
        self._active_filter_rules: list[FilterRule] = []
        self._active_filter_summary: FilterExecutionSummary | None = None

        # Stage 1 exercise cache
        self._results: dict[str, AnalysisResult] = {}

        # Stage 2 single active model & evaluation + per-active-log comparison registry
        self._active_discovery: DiscoveryResult | None = None
        self._active_layout: PetriGraphLayout | None = None
        self._active_evaluation: EvaluationResult | None = None
        self._comparison_records: dict[str, tuple[DiscoveryResult, EvaluationResult | None]] = {}

    @property
    def is_busy(self) -> bool:
        return self._is_busy

    @property
    def raw_log_context(self) -> LogContext | None:
        return self._raw_log_ctx

    @property
    def active_log_context(self) -> LogContext | None:
        return self._active_log_ctx

    @property
    def log_context(self) -> LogContext | None:
        """Backward-compatible alias pointing to the active working LogContext."""
        return self._active_log_ctx

    @property
    def overview(self) -> OverviewResult | None:
        return self._overview

    @property
    def active_filter_rules(self) -> list[FilterRule]:
        return list(self._active_filter_rules)

    @property
    def active_filter_summary(self) -> FilterExecutionSummary | None:
        return self._active_filter_summary

    @property
    def is_filtered(self) -> bool:
        return (
            self._active_filter_summary is not None
            and self._active_filter_summary.applied_rule_count > 0
        )

    @property
    def active_discovery(self) -> DiscoveryResult | None:
        return self._active_discovery

    @property
    def active_layout(self) -> PetriGraphLayout | None:
        return self._active_layout

    @property
    def active_evaluation(self) -> EvaluationResult | None:
        return self._active_evaluation

    @property
    def results(self) -> dict[str, AnalysisResult]:
        return dict(self._results)

    def get_result(self, code: str) -> AnalysisResult | None:
        return self._results.get(code)

    # ------------------------------------------------------------------
    # Import & General-Purpose Filter Studio
    # ------------------------------------------------------------------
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

    def apply_filters(self, rules: Sequence[FilterRule]) -> bool:
        """Apply Disco-style case-level filter rules to raw_log_ctx asynchronously."""
        if self._raw_log_ctx is None:
            self.errorOccurred.emit("Import an event log before applying filters.")
            return False

        raw_ctx = self._raw_log_ctx
        rule_list = list(rules)
        return self._launch_task(
            task_id="apply_filters",
            busy_label="Applying Filter Studio pipeline...",
            fn=self._apply_filters_worker,
            args=(raw_ctx, rule_list),
            on_success=self._handle_filter_success,
            on_error=self._handle_generic_error,
        )

    def reset_filters(self) -> None:
        """Reset active working log back to raw_log_ctx immediately without re-importing."""
        if self._is_busy or self._raw_log_ctx is None or self._raw_overview is None:
            return
        self._active_log_ctx = self._raw_log_ctx
        self._overview = self._raw_overview
        self._active_filter_rules = []
        self._active_filter_summary = None
        self._clear_derived_state()
        self.activeLogChanged.emit(self._active_log_ctx, self._overview, None)
        self.statusMessage.emit(
            f"Filter reset to Full Log ({self._overview.total_cases:,} cases)."
        )

    # ------------------------------------------------------------------
    # Stage 2: Process Discovery & Model Evaluation (One Model at a Time)
    # ------------------------------------------------------------------
    def run_discovery(self, algorithm: DiscoveryAlgorithm) -> bool:
        """Discover a Petri net (Alpha or Inductive) and compute Graphviz layout asynchronously."""
        if self._active_log_ctx is None:
            self.errorOccurred.emit("Import an event log before running Process Discovery.")
            return False
        if self._active_log_ctx.events_df.empty:
            self.errorOccurred.emit(
                "Active working log has 0 retained cases. Adjust or reset filters first."
            )
            return False

        # Anti-stale policy: immediately clear previous model and evaluation before running
        self._clear_discovery_and_evaluation()

        ctx = self._active_log_ctx
        is_filtered = self.is_filtered
        filter_desc = (
            " AND ".join(self._active_filter_summary.active_rule_summaries)
            if is_filtered and self._active_filter_summary
            else "Full Log"
        )
        label_map = {
            "alpha": "Alpha Miner (Default)",
            "heuristics": "Heuristics Miner (Default)",
            "inductive": "Inductive Miner (noise_threshold=0.0)",
        }
        label = label_map.get(algorithm, str(algorithm))
        return self._launch_task(
            task_id=f"discover_{algorithm}",
            busy_label=f"Discovering Petri net with {label}...",
            fn=self._discover_and_layout_worker,
            args=(ctx, algorithm, is_filtered, filter_desc),
            on_success=self._handle_discovery_success,
            on_error=self._handle_generic_error,
        )

    def run_evaluation(self, *, soundness_timeout_seconds: float | None = 30.0) -> bool:
        """Evaluate soundness and 4 quality dimensions on the active discovered model."""
        if self._active_log_ctx is None or self._active_discovery is None:
            self.errorOccurred.emit("Discover a Petri net model before running evaluation.")
            return False

        # Anti-stale policy: clear previous evaluation immediately
        self._active_evaluation = None
        self.evaluationCleared.emit()

        ctx = self._active_log_ctx
        disc = self._active_discovery
        run_metrics_out_of_proc = (
            soundness_timeout_seconds is not None and soundness_timeout_seconds > 0
        )
        return self._launch_task(
            task_id="evaluate_model",
            busy_label=f"Evaluating soundness & quality metrics for {disc.algorithm_label}...",
            fn=evaluate_model,
            args=(ctx, disc),
            kwargs={
                "soundness_timeout_seconds": soundness_timeout_seconds,
                "use_subprocess_for_metrics": run_metrics_out_of_proc,
            },
            on_success=self._handle_evaluation_success,
            on_error=self._handle_generic_error,
        )

    def export_discovery_report(self, output_path: Path | str) -> bool:
        """Export active discovery & evaluation report to CSV in background."""
        if self._active_discovery is None:
            self.errorOccurred.emit("Discover a Petri net model before exporting metrics CSV.")
            return False
        path = Path(output_path)
        return self._launch_task(
            task_id="export_discovery_report",
            busy_label=f"Exporting experiment report to {path.name}...",
            fn=export_discovery_evaluation_csv,
            args=(self._active_discovery, self._active_evaluation, path),
            on_success=self._handle_export_success,
            on_error=self._handle_generic_error,
        )

    def export_active_log_xes(self, output_path: Path | str) -> bool:
        """Export the active/filtered event log to a standard .xes file asynchronously."""
        if self._active_log_ctx is None or self._active_log_ctx.events_df.empty:
            self.errorOccurred.emit("Active event log is empty; cannot export XES.")
            return False
        path = Path(output_path)
        ctx = self._active_log_ctx
        return self._launch_task(
            task_id="export_active_log_xes",
            busy_label=f"Exporting XES sublog to {path.name}...",
            fn=export_log_xes,
            args=(ctx, path),
            on_success=self._handle_export_success,
            on_error=self._handle_generic_error,
        )

    def build_comparison_df(self) -> pd.DataFrame:
        """Build the 3-algorithm comparison table (Alpha | Heuristics | Inductive) for active log."""
        alg_cols: list[tuple[str, str]] = [
            ("alpha", "Alpha Miner"),
            ("heuristics", "Heuristics Miner"),
            ("inductive", "Inductive Miner"),
        ]

        def _fmt_metric(ev: EvaluationResult | None, attr: str) -> str:
            if ev is None:
                return "-"
            m = getattr(ev, attr, None)
            if m is None:
                return "-"
            if m.status == "OK" and m.value is not None:
                return f"{m.value:.4f}"
            return "N/A"

        def _fmt_sound(ev: EvaluationResult | None) -> str:
            if ev is None:
                return "-"
            return str(ev.soundness.status)

        def _col_values(alg_key: str) -> list[str]:
            rec = self._comparison_records.get(alg_key)
            if rec is None:
                return ["-"] * 10
            disc, ev = rec
            return [
                _fmt_sound(ev),
                _fmt_metric(ev, "fitness"),
                _fmt_metric(ev, "precision"),
                _fmt_metric(ev, "generalization"),
                _fmt_metric(ev, "simplicity"),
                f"{disc.place_count:,}",
                f"{disc.visible_transition_count:,}",
                f"{disc.silent_transition_count:,}",
                f"{disc.arc_count:,}",
                f"{disc.discovery_time_seconds:.4f}",
            ]

        data: dict[str, list[str]] = {
            "Parameter": [
                "Soundness",
                "Fitness",
                "Precision",
                "Generalization",
                "Simplicity",
                "Places",
                "Visible Transitions",
                "Silent Transitions (tau)",
                "Arcs",
                "Discovery Time (s)",
            ]
        }
        for key, col_name in alg_cols:
            data[col_name] = _col_values(key)
        return pd.DataFrame(data)

    def export_comparison_table(self, output_path: Path | str) -> bool:
        """Export the 3-algorithm comparison table to UTF-8 BOM CSV asynchronously."""
        if not self._comparison_records:
            self.errorOccurred.emit("Run discovery on at least one model before exporting comparison.")
            return False
        path = Path(output_path)
        comp_df = self.build_comparison_df()
        return self._launch_task(
            task_id="export_comparison_table",
            busy_label=f"Exporting comparison table to {path.name}...",
            fn=export_comparison_csv,
            args=(comp_df, path),
            on_success=self._handle_export_success,
            on_error=self._handle_generic_error,
        )

    # ------------------------------------------------------------------
    # Stage 1: FBPM Chapter 11 Preset Analyses
    # ------------------------------------------------------------------
    def run_exercise_11_7(self) -> bool:
        if self._active_log_ctx is None:
            self.errorOccurred.emit("Import an event log before running Exercise 11.7.")
            return False
        ctx = self._active_log_ctx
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
        if self._active_log_ctx is None:
            self.errorOccurred.emit("Import an event log before exporting summary CSV.")
            return False
        ctx = self._active_log_ctx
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

    # ------------------------------------------------------------------
    # Internal Helpers & Worker Callbacks
    # ------------------------------------------------------------------
    def _clear_discovery_and_evaluation(self) -> None:
        self._active_discovery = None
        self._active_layout = None
        self._active_evaluation = None
        self.discoveryCleared.emit()
        self.evaluationCleared.emit()

    def _clear_derived_state(self) -> None:
        self._results.clear()
        self._comparison_records.clear()
        self._clear_discovery_and_evaluation()
        self.comparisonUpdated.emit(self.build_comparison_df())

    def _run_single_exercise(
        self,
        *,
        task_id: str,
        code: str,
        busy_label: str,
        fn: Callable[[LogContext], AnalysisResult],
    ) -> bool:
        if self._active_log_ctx is None:
            self.errorOccurred.emit(f"Import an event log before running Exercise {code}.")
            return False
        ctx = self._active_log_ctx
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
        kwargs: dict[str, Any] | None = None,
    ) -> bool:
        if self._is_busy:
            self.statusMessage.emit("Another background task is currently running.")
            return False

        self._set_busy(True, busy_label)
        worker = BackgroundWorker(task_id, fn, *args, **(kwargs or {}))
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
    def _apply_filters_worker(
        raw_ctx: LogContext,
        rules: list[FilterRule],
    ) -> tuple[LogContext, OverviewResult, list[FilterRule], FilterExecutionSummary]:
        filtered_ctx, summary = apply_filter_pipeline(raw_ctx, rules)
        overview = compute_overview(filtered_ctx)
        return filtered_ctx, overview, rules, summary

    @staticmethod
    def _discover_and_layout_worker(
        ctx: LogContext,
        algorithm: DiscoveryAlgorithm,
        is_filtered: bool,
        filter_desc: str,
    ) -> tuple[DiscoveryResult, PetriGraphLayout]:
        if algorithm == "alpha":
            disc = discover_alpha(ctx, is_filtered=is_filtered, filter_desc=filter_desc)
        elif algorithm == "heuristics":
            disc = discover_heuristics(ctx, is_filtered=is_filtered, filter_desc=filter_desc)
        else:
            disc = discover_inductive(
                ctx,
                is_filtered=is_filtered,
                filter_desc=filter_desc,
                noise_threshold=0.0,
            )
        layout = compute_petri_net_layout(
            disc.net,
            disc.initial_marking,
            disc.final_marking,
            activity_frequencies=disc.activity_frequencies,
        )
        return disc, layout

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
        self._raw_log_ctx = ctx
        self._raw_overview = overview
        self._active_log_ctx = ctx
        self._overview = overview
        self._active_filter_rules = []
        self._active_filter_summary = None
        self._clear_derived_state()
        self.logLoaded.emit(ctx, overview)
        self.activeLogChanged.emit(ctx, overview, None)
        self.statusMessage.emit(
            f"Loaded {ctx.file_path.name}: {overview.total_cases:,} cases, "
            f"{overview.total_events:,} events."
        )

    def _handle_import_error(self, _tid: str, message: str) -> None:
        self.logLoadFailed.emit(message)
        self.statusMessage.emit("Import failed. Previous log state preserved.")

    def _handle_filter_success(self, _tid: str, payload: Any) -> None:
        filtered_ctx, overview, rules, summary = payload
        self._active_log_ctx = filtered_ctx
        self._overview = overview
        self._active_filter_rules = list(rules)
        self._active_filter_summary = summary if summary.applied_rule_count > 0 else None
        self._clear_derived_state()
        self.activeLogChanged.emit(filtered_ctx, overview, self._active_filter_summary)
        self.statusMessage.emit(
            f"Filter applied: {summary.retained_case_count:,} / {summary.original_case_count:,} "
            f"cases retained ({summary.retained_case_percentage:.1f}%)."
        )

    def _handle_discovery_success(self, _tid: str, payload: Any) -> None:
        disc, layout = payload
        self._active_discovery = disc
        self._active_layout = layout
        self._active_evaluation = None
        self._comparison_records[disc.algorithm] = (disc, None)
        self.discoveryCompleted.emit(disc, layout)
        self.comparisonUpdated.emit(self.build_comparison_df())
        self.statusMessage.emit(
            f"Discovered {disc.algorithm_label} in {disc.discovery_time_seconds:.4f}s "
            f"({disc.place_count} places, {disc.visible_transition_count} visible / "
            f"{disc.silent_transition_count} tau transitions, {disc.arc_count} arcs)."
        )

    def _handle_evaluation_success(self, _tid: str, payload: Any) -> None:
        ev: EvaluationResult = payload
        self._active_evaluation = ev
        if self._active_discovery is not None:
            self._comparison_records[self._active_discovery.algorithm] = (
                self._active_discovery,
                ev,
            )
            self.comparisonUpdated.emit(self.build_comparison_df())
        self.evaluationCompleted.emit(ev)
        self.statusMessage.emit(
            f"Evaluation finished in {ev.evaluation_time_seconds:.2f}s "
            f"(Soundness: {ev.soundness.status})."
        )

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
