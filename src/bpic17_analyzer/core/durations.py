"""Case duration pre-computation and cycle time aggregation utilities."""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

from bpic17_analyzer.core.constants import (
    ACTIVITY_COL,
    CASE_ID_COL,
    ORIGINAL_ORDER_COL,
    SECONDS_PER_DAY,
    TIMESTAMP_COL,
)

CASE_SUMMARY_COLUMNS: list[str] = [
    "case_id",
    "event_count",
    "start_time",
    "end_time",
    "duration_seconds",
    "duration_days",
    "end_activity",
    "end_event_order",
]


def compute_case_summary(events_df: pd.DataFrame) -> pd.DataFrame:
    """Compute per-case cycle times and canonical endpoints from full sorted events_df.

    Assumes ``events_df`` is already canonically sorted by
    ``[CASE_ID_COL, TIMESTAMP_COL, ORIGINAL_ORDER_COL]``.
    """
    if events_df.empty:
        return pd.DataFrame(columns=CASE_SUMMARY_COLUMNS)

    grouped = events_df.groupby(CASE_ID_COL, sort=False)
    summary = grouped.agg(
        event_count=(ACTIVITY_COL, "size"),
        start_time=(TIMESTAMP_COL, "first"),
        end_time=(TIMESTAMP_COL, "last"),
        end_activity=(ACTIVITY_COL, "last"),
        end_event_order=(ORIGINAL_ORDER_COL, "last"),
    ).reset_index()

    summary = summary.rename(columns={CASE_ID_COL: "case_id"})
    summary["event_count"] = summary["event_count"].astype("int64")
    summary["end_event_order"] = summary["end_event_order"].astype("int64")
    summary["duration_seconds"] = (
        (summary["end_time"] - summary["start_time"]).dt.total_seconds().astype("float64")
    )
    summary["duration_days"] = (summary["duration_seconds"] / SECONDS_PER_DAY).astype("float64")

    return summary[CASE_SUMMARY_COLUMNS].reset_index(drop=True)


def compute_mean_cycle_time_days(
    case_summary_df: pd.DataFrame,
    case_ids: Iterable[str] | None = None,
) -> float | None:
    """Return mean cycle time in days from unfiltered case_summary_df, or None if empty."""
    subset = _select_cases(case_summary_df, case_ids)
    if subset.empty:
        return None
    return float(subset["duration_days"].mean())


def compute_median_cycle_time_days(
    case_summary_df: pd.DataFrame,
    case_ids: Iterable[str] | None = None,
) -> float | None:
    """Return median cycle time in days from unfiltered case_summary_df, or None if empty."""
    subset = _select_cases(case_summary_df, case_ids)
    if subset.empty:
        return None
    return float(subset["duration_days"].median())


def _select_cases(
    case_summary_df: pd.DataFrame,
    case_ids: Iterable[str] | None,
) -> pd.DataFrame:
    if case_ids is None:
        return case_summary_df
    case_id_set = set(case_ids)
    if not case_id_set:
        return case_summary_df.iloc[0:0]
    return case_summary_df[case_summary_df["case_id"].isin(case_id_set)]
