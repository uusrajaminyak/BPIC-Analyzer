"""CSV export utilities (F07 & F11-F12) using UTF-8 with BOM for Excel compatibility."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pandas as pd
import pm4py

from bpic17_analyzer.core.constants import CASE_ID_COL, INTERNAL_COLUMNS
from bpic17_analyzer.core.models import AnalysisResult, LogContext

SUMMARY_EXPORT_COLUMNS: list[str] = [
    "exercise_code",
    "title",
    "rule_description",
    "matched_case_count",
    "total_cases_denominator",
    "mean_cycle_time_days",
    "percentage",
    "warnings",
]


def build_summary_export_df(results: Sequence[AnalysisResult]) -> pd.DataFrame:
    """Build a summary DataFrame from one or more AnalysisResult objects."""
    rows: list[dict[str, object]] = []
    for res in results:
        rows.append(
            {
                "exercise_code": res.exercise_code,
                "title": res.title,
                "rule_description": res.rule_description,
                "matched_case_count": int(res.matched_case_count),
                "total_cases_denominator": int(res.total_cases),
                "mean_cycle_time_days": res.metrics.get("mean_cycle_time_days"),
                "percentage": res.metrics.get("percentage"),
                "warnings": "; ".join(res.warnings),
            }
        )
    if not rows:
        return pd.DataFrame(columns=SUMMARY_EXPORT_COLUMNS)
    return pd.DataFrame(rows, columns=SUMMARY_EXPORT_COLUMNS)


def export_summary_csv(
    results: Sequence[AnalysisResult],
    output_path: Path | str,
) -> Path:
    """Export one or more AnalysisResult summaries to CSV with utf-8-sig encoding."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    summary_df = build_summary_export_df(results)
    summary_df.to_csv(path, index=False, encoding="utf-8-sig")
    return path


def export_cases_csv(
    result: AnalysisResult,
    output_path: Path | str,
) -> Path:
    """Export the matched cases DataFrame of an AnalysisResult to CSV with utf-8-sig encoding."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    result.matched_cases_df.to_csv(path, index=False, encoding="utf-8-sig")
    return path


def export_discovery_evaluation_csv(
    discovery: Any,
    evaluation: Any | None,
    output_path: Path | str,
) -> Path:
    """Export discovery metadata, soundness, and 4 quality metrics (with honest N/A) to CSV."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    def _fmt_metric(metric: Any | None) -> tuple[str, str]:
        if metric is None:
            return "N/A", "Evaluation not run"
        if metric.status == "OK" and metric.value is not None:
            return f"{metric.value:.6f}", metric.detail
        return "N/A", str(metric.error_message or "Metric unavailable")

    fit_val, fit_note = _fmt_metric(None if evaluation is None else evaluation.fitness)
    prec_val, prec_note = _fmt_metric(None if evaluation is None else evaluation.precision)
    gen_val, gen_note = _fmt_metric(None if evaluation is None else evaluation.generalization)
    simp_val, simp_note = _fmt_metric(None if evaluation is None else evaluation.simplicity)

    sound_status = "N/A" if evaluation is None else evaluation.soundness.status
    sound_diag = (
        "Evaluation not run"
        if evaluation is None
        else evaluation.soundness.diagnostics_summary
    )
    eval_sec = "" if evaluation is None else f"{evaluation.evaluation_time_seconds:.4f}"

    row = {
        "algorithm": discovery.algorithm_label,
        "parameters": str(discovery.parameters),
        "pm4py_version": discovery.pm4py_version,
        "dataset_scope": "Filtered Subset" if discovery.is_filtered_subset else "Full Log",
        "filter_description": discovery.filter_description,
        "evaluated_cases": int(discovery.evaluated_case_count),
        "evaluated_events": int(discovery.evaluated_event_count),
        "discovery_time_seconds": f"{discovery.discovery_time_seconds:.6f}",
        "places": int(discovery.place_count),
        "transitions": int(discovery.transition_count),
        "visible_transitions": int(
            getattr(
                discovery,
                "visible_transition_count",
                discovery.transition_count - discovery.silent_transition_count,
            )
        ),
        "silent_transitions": int(discovery.silent_transition_count),
        "arcs": int(discovery.arc_count),
        "soundness_status": sound_status,
        "soundness_diagnostics": sound_diag,
        "fitness_log_fitness": fit_val,
        "fitness_note": fit_note,
        "precision_tbr": prec_val,
        "precision_note": prec_note,
        "generalization_tbr": gen_val,
        "generalization_note": gen_note,
        "simplicity_petri_net": simp_val,
        "simplicity_note": simp_note,
        "evaluation_time_seconds": eval_sec,
    }
    df = pd.DataFrame([row])
    df.to_csv(path, index=False, encoding="utf-8-sig")
    return path


def export_log_xes(
    log_ctx: LogContext,
    output_path: Path | str,
) -> Path:
    """Export the active/filtered event log to a standard XES file via pm4py.write_xes."""
    if log_ctx.events_df.empty:
        raise ValueError("Cannot export XES: active event log contains 0 events.")

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    drop_cols = [c for c in INTERNAL_COLUMNS if c in log_ctx.events_df.columns]
    export_df = log_ctx.events_df.drop(columns=drop_cols).copy()
    pm4py.write_xes(export_df, str(path), case_id_key=CASE_ID_COL)
    return path


def export_comparison_csv(
    comparison_df: pd.DataFrame,
    output_path: Path | str,
) -> Path:
    """Export the multi-algorithm comparison table to UTF-8 BOM CSV."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    comparison_df.to_csv(path, index=False, encoding="utf-8-sig")
    return path
