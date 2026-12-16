"""Event Log Overview (F02) and Process Variant computation from a LogContext."""

from __future__ import annotations

import pandas as pd

from bpic17_analyzer.core.constants import ACTIVITY_COL, CASE_ID_COL, TIMESTAMP_COL
from bpic17_analyzer.core.durations import (
    compute_mean_cycle_time_days,
    compute_median_cycle_time_days,
)
from bpic17_analyzer.core.models import LogContext, OverviewResult


def compute_process_variants(events_df: pd.DataFrame) -> pd.DataFrame:
    """Compute sorted process variants (exact activity sequences) with case counts and shares."""
    columns = ["rank", "variant", "case_count", "percentage_of_cases", "sample_case_id"]
    if events_df.empty:
        return pd.DataFrame(columns=columns)

    case_variants = (
        events_df.groupby(CASE_ID_COL, sort=False)[ACTIVITY_COL]
        .agg(lambda s: " -> ".join(s.astype(str)))
    )
    total_cases = int(len(case_variants))
    if total_cases == 0:
        return pd.DataFrame(columns=columns)

    cv_df = pd.DataFrame(
        {
            "case_id": case_variants.index.astype(str),
            "variant": case_variants.to_numpy(dtype=object),
        }
    )
    agg = (
        cv_df.groupby("variant", sort=False)
        .agg(
            case_count=("case_id", "size"),
            sample_case_id=("case_id", "first"),
        )
        .reset_index()
    )
    agg["percentage_of_cases"] = agg["case_count"].astype("float64") / float(total_cases) * 100.0
    agg = agg.sort_values(
        by=["case_count", "variant"],
        ascending=[False, True],
        kind="mergesort",
    ).reset_index(drop=True)
    agg.insert(0, "rank", range(1, len(agg) + 1))
    return agg[columns]


def compute_activity_case_stats(
    events_df: pd.DataFrame,
    total_cases: int,
) -> pd.DataFrame:
    """Compute per-activity event count, unique case count, and % of active cases."""
    columns = ["activity", "event_count", "case_count", "percentage_of_cases"]
    if events_df.empty or total_cases <= 0:
        return pd.DataFrame(columns=columns)

    event_counts = events_df.groupby(ACTIVITY_COL, sort=False).size()
    case_counts = events_df.groupby(ACTIVITY_COL, sort=False)[CASE_ID_COL].nunique()
    stats = pd.DataFrame(
        {
            "activity": event_counts.index.astype(str),
            "event_count": event_counts.to_numpy(dtype="int64"),
            "case_count": case_counts.reindex(event_counts.index).to_numpy(dtype="int64"),
        }
    )
    stats["percentage_of_cases"] = stats["case_count"].astype("float64") / float(total_cases) * 100.0
    stats = stats.sort_values(
        by=["case_count", "event_count", "activity"],
        ascending=[False, False, True],
        kind="mergesort",
    ).reset_index(drop=True)
    return stats[columns]


def compute_overview(log_ctx: LogContext) -> OverviewResult:
    """Compute basic event log statistics, activity frequencies, and process variants."""
    events_df = log_ctx.events_df
    case_summary_df = log_ctx.case_summary_df

    total_cases = int(len(case_summary_df))
    total_events = int(len(events_df))

    min_ts = events_df[TIMESTAMP_COL].min()
    max_ts = events_df[TIMESTAMP_COL].max()

    mean_days = compute_mean_cycle_time_days(case_summary_df)
    median_days = compute_median_cycle_time_days(case_summary_df)

    vc = events_df[ACTIVITY_COL].value_counts(dropna=False)
    freq_df = pd.DataFrame(
        {
            "activity": vc.index.astype(str),
            "event_count": vc.to_numpy(dtype="int64"),
        }
    )
    if total_events > 0:
        freq_df["percentage_of_events"] = (
            freq_df["event_count"].astype("float64") / float(total_events) * 100.0
        )
    else:
        freq_df["percentage_of_events"] = 0.0

    freq_df = freq_df.sort_values(
        by=["event_count", "activity"],
        ascending=[False, True],
        kind="mergesort",
    ).reset_index(drop=True)

    variants_df = compute_process_variants(events_df)

    return OverviewResult(
        total_cases=total_cases,
        total_events=total_events,
        min_timestamp=min_ts,
        max_timestamp=max_ts,
        mean_cycle_time_days=0.0 if mean_days is None else mean_days,
        median_cycle_time_days=0.0 if median_days is None else median_days,
        activity_frequency_df=freq_df,
        variant_count=int(len(variants_df)),
        variants_df=variants_df,
    )
