"""CSV export utilities (F07) using UTF-8 with BOM for Microsoft Excel compatibility."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from bpic17_analyzer.core.models import AnalysisResult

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
