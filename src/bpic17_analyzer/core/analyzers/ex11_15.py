"""Exercise 11.15 analyzer: repeated complete occurrences of W_Assess Potential Fraud."""

from __future__ import annotations

import pandas as pd

from bpic17_analyzer.core.constants import (
    ACTIVITY_COL,
    ACT_W_ASSESS_FRAUD,
    CASE_ID_COL,
    LIFECYCLE_COL,
    LIFECYCLE_COMPLETE,
    ORIGINAL_ORDER_COL,
    TIMESTAMP_COL,
)
from bpic17_analyzer.core.models import AnalysisResult, LogContext

_EX11_15_COLUMNS: list[str] = [
    "case_id",
    "complete_count",
    "duration_days",
    "completed_timestamps_summary",
]


def select_completed_target_events(
    events_df: pd.DataFrame,
    target_activity: str = ACT_W_ASSESS_FRAUD,
) -> pd.DataFrame:
    """Select events matching target_activity (trimmed, case-insensitive) with lifecycle == complete."""
    act_mask = (
        events_df[ACTIVITY_COL].astype(str).str.strip().str.lower()
        == target_activity.strip().lower()
    )
    lc_mask = (
        events_df[LIFECYCLE_COL].fillna("").astype(str).str.strip().str.lower()
        == LIFECYCLE_COMPLETE
    )
    return events_df[act_mask & lc_mask]


def format_timestamps_summary(timestamps: pd.Series) -> str:
    """Format a series of UTC timestamps into a compact semicolon-separated summary."""
    return "; ".join(ts.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3] + "Z" for ts in timestamps)


def analyze_exercise_11_15(log_ctx: LogContext) -> AnalysisResult:
    """Compute Exercise 11.15: cases with >= 2 complete occurrences of W_Assess Potential Fraud."""
    summary_df = log_ctx.case_summary_df
    total_cases = int(len(summary_df))
    rule_description = (
        "concept:name == 'W_Assess Potential Fraud' (case-insensitive exact match, trimmed) "
        "AND lifecycle:transition == 'complete' (>= 2 complete occurrences per case)."
    )

    if not log_ctx.validation.has_lifecycle:
        return AnalysisResult(
            exercise_code="11.15",
            title="Exercise 11.15 - Repeated Fraud Assessment (Complete-Only)",
            rule_description=rule_description,
            total_cases=total_cases,
            matched_case_count=0,
            metrics={
                "denominator": total_cases,
                "total_qualifying_complete_events": 0,
            },
            matched_cases_df=pd.DataFrame(columns=_EX11_15_COLUMNS),
            evidence_map={},
            warnings=[
                "Missing 'lifecycle:transition' column: complete-only filtering for "
                "Exercise 11.15 cannot be verified."
            ],
        )

    completed = select_completed_target_events(log_ctx.events_df, ACT_W_ASSESS_FRAUD)
    if completed.empty:
        return AnalysisResult(
            exercise_code="11.15",
            title="Exercise 11.15 - Repeated Fraud Assessment (Complete-Only)",
            rule_description=rule_description,
            total_cases=total_cases,
            matched_case_count=0,
            metrics={
                "denominator": total_cases,
                "total_qualifying_complete_events": 0,
            },
            matched_cases_df=pd.DataFrame(columns=_EX11_15_COLUMNS),
            evidence_map={},
            warnings=[],
        )

    counts_per_case = completed.groupby(CASE_ID_COL, sort=False).size()
    qualifying_counts = counts_per_case[counts_per_case >= 2]
    if qualifying_counts.empty:
        return AnalysisResult(
            exercise_code="11.15",
            title="Exercise 11.15 - Repeated Fraud Assessment (Complete-Only)",
            rule_description=rule_description,
            total_cases=total_cases,
            matched_case_count=0,
            metrics={
                "denominator": total_cases,
                "total_qualifying_complete_events": 0,
            },
            matched_cases_df=pd.DataFrame(columns=_EX11_15_COLUMNS),
            evidence_map={},
            warnings=[],
        )

    qualifying_ids = set(qualifying_counts.index.astype(str))
    qualifying_events = completed[completed[CASE_ID_COL].isin(qualifying_ids)]

    evidence_map: dict[str, list[int]] = {}
    ts_summaries: dict[str, str] = {}
    for case_id, grp in qualifying_events.groupby(CASE_ID_COL, sort=False):
        cid = str(case_id)
        evidence_map[cid] = grp[ORIGINAL_ORDER_COL].astype(int).tolist()
        ts_summaries[cid] = format_timestamps_summary(grp[TIMESTAMP_COL])

    matched_df = summary_df[summary_df["case_id"].isin(qualifying_ids)][
        ["case_id", "duration_days"]
    ].copy()
    matched_df["complete_count"] = (
        matched_df["case_id"].map(qualifying_counts).astype("int64")
    )
    matched_df["completed_timestamps_summary"] = matched_df["case_id"].map(ts_summaries)
    matched_df = matched_df[_EX11_15_COLUMNS].sort_values(
        by=["complete_count", "case_id"],
        ascending=[False, True],
        kind="mergesort",
    ).reset_index(drop=True)

    return AnalysisResult(
        exercise_code="11.15",
        title="Exercise 11.15 - Repeated Fraud Assessment (Complete-Only)",
        rule_description=rule_description,
        total_cases=total_cases,
        matched_case_count=int(len(qualifying_ids)),
        metrics={
            "denominator": total_cases,
            "total_qualifying_complete_events": int(len(qualifying_events)),
        },
        matched_cases_df=matched_df,
        evidence_map=evidence_map,
        warnings=[],
    )
