"""Event Log Overview (F02) computation from an imported LogContext."""

from __future__ import annotations

import pandas as pd

from bpic17_analyzer.core.constants import ACTIVITY_COL, TIMESTAMP_COL
from bpic17_analyzer.core.durations import (
    compute_mean_cycle_time_days,
    compute_median_cycle_time_days,
)
from bpic17_analyzer.core.models import LogContext, OverviewResult


def compute_overview(log_ctx: LogContext) -> OverviewResult:
    """Compute basic event log statistics and activity frequency table."""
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

    return OverviewResult(
        total_cases=total_cases,
        total_events=total_events,
        min_timestamp=min_ts,
        max_timestamp=max_ts,
        mean_cycle_time_days=0.0 if mean_days is None else mean_days,
        median_cycle_time_days=0.0 if median_days is None else median_days,
        activity_frequency_df=freq_df,
    )
