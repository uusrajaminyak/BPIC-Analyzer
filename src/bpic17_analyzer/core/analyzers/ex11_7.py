"""Exercise 11.7 (A-E) analyzer: case counts, cycle times, contains vs endpoint filters."""

from __future__ import annotations

import pandas as pd
import pm4py

from bpic17_analyzer.core.constants import (
    ACTIVITY_COL,
    ACT_O_ACCEPTED,
    ACT_O_CANCELLED,
    ACT_O_REFUSED,
    CASE_ID_COL,
    ORIGINAL_ORDER_COL,
    TIMESTAMP_COL,
)
from bpic17_analyzer.core.durations import compute_mean_cycle_time_days
from bpic17_analyzer.core.loader import match_activity_labels
from bpic17_analyzer.core.models import AnalysisResult, LogContext

_ALL_CASES_COLUMNS: list[str] = [
    "case_id",
    "event_count",
    "start_time",
    "end_time",
    "duration_days",
]
_CONTAINS_COLUMNS: list[str] = [
    "case_id",
    "target_occurrences",
    "event_count",
    "start_time",
    "end_time",
    "duration_days",
]
_ENDPOINT_COLUMNS: list[str] = [
    "case_id",
    "end_activity",
    "event_count",
    "start_time",
    "end_time",
    "duration_days",
]


def analyze_exercise_11_7_a(log_ctx: LogContext) -> AnalysisResult:
    """Compute Exercise 11.7 A: total unique cases in the event log."""
    summary_df = log_ctx.case_summary_df
    total_cases = int(len(summary_df))
    return AnalysisResult(
        exercise_code="11.7_A",
        title="Exercise 11.7 A - Total Unique Cases",
        rule_description=(
            "All unique cases in the active event log grouped by case:concept:name."
        ),
        total_cases=total_cases,
        matched_case_count=total_cases,
        metrics={
            "total_cases": total_cases,
            "denominator": total_cases,
        },
        matched_cases_df=summary_df[_ALL_CASES_COLUMNS].copy().reset_index(drop=True),
        evidence_map={},
        warnings=[],
    )


def analyze_exercise_11_7_b(log_ctx: LogContext) -> AnalysisResult:
    """Compute Exercise 11.7 B: mean cycle time (days) across all unique cases."""
    summary_df = log_ctx.case_summary_df
    total_cases = int(len(summary_df))
    mean_days = compute_mean_cycle_time_days(summary_df)
    return AnalysisResult(
        exercise_code="11.7_B",
        title="Exercise 11.7 B - Mean Cycle Time (All Cases)",
        rule_description=(
            "Mean case cycle time across all unique cases using full unfiltered traces: "
            "mean((end_time - start_time) / 86400s). Cases with 0.0 days remain in denominator."
        ),
        total_cases=total_cases,
        matched_case_count=total_cases,
        metrics={
            "mean_cycle_time_days": mean_days,
            "denominator": total_cases,
        },
        matched_cases_df=summary_df[_ALL_CASES_COLUMNS].copy().reset_index(drop=True),
        evidence_map={},
        warnings=[],
    )


def analyze_exercise_11_7_c(log_ctx: LogContext) -> AnalysisResult:
    """Compute Exercise 11.7 C: successful cases (contains O_Accepted) and mean cycle time."""
    return _analyze_contains_activity(
        log_ctx=log_ctx,
        exercise_code="11.7_C",
        title="Exercise 11.7 C - Successful Cases (Contains O_Accepted)",
        target_activity=ACT_O_ACCEPTED,
        rule_description=(
            "Case-level CONTAINS filter via pm4py.filter_event_attribute_values: cases "
            "containing >= 1 event matching 'O_Accepted' (case-insensitive exact match). "
            "Non-exclusive with 11.7 D; cycle time comes from full pre-filter case_summary_df."
        ),
    )


def analyze_exercise_11_7_d(log_ctx: LogContext) -> AnalysisResult:
    """Compute Exercise 11.7 D: unsuccessful cases (contains O_Refused) and mean cycle time."""
    return _analyze_contains_activity(
        log_ctx=log_ctx,
        exercise_code="11.7_D",
        title="Exercise 11.7 D - Unsuccessful Cases (Contains O_Refused)",
        target_activity=ACT_O_REFUSED,
        rule_description=(
            "Case-level CONTAINS filter via pm4py.filter_event_attribute_values: cases "
            "containing >= 1 event matching 'O_Refused' (case-insensitive exact match). "
            "Non-exclusive with 11.7 C; cycle time comes from full pre-filter case_summary_df."
        ),
    )


def analyze_exercise_11_7_e(log_ctx: LogContext) -> AnalysisResult:
    """Compute Exercise 11.7 E: canceled cases (endpoint O_Cancelled) and mean cycle time."""
    summary_df = log_ctx.case_summary_df
    total_cases = int(len(summary_df))
    matched_labels = match_activity_labels(log_ctx.events_df, ACT_O_CANCELLED)
    rule_description = (
        "Case-level ENDPOINT filter: cases whose canonical final event (by time:timestamp, "
        "tie-broken by _original_order) matches 'O_Cancelled' (case-insensitive exact match). "
        "Cross-checked against pm4py.filter_end_activities."
    )

    if not matched_labels:
        return AnalysisResult(
            exercise_code="11.7_E",
            title="Exercise 11.7 E - Canceled Cases (Endpoint O_Cancelled)",
            rule_description=rule_description,
            total_cases=total_cases,
            matched_case_count=0,
            metrics={
                "mean_cycle_time_days": None,
                "denominator": total_cases,
                "matched_labels": [],
            },
            matched_cases_df=pd.DataFrame(columns=_ENDPOINT_COLUMNS),
            evidence_map={},
            warnings=[],
        )

    canonical_df = summary_df[summary_df["end_activity"].isin(matched_labels)].copy()
    canonical_ids = set(canonical_df["case_id"])

    warnings: list[str] = []
    pm4py_filtered = pm4py.filter_end_activities(
        log_ctx.events_df,
        matched_labels,
        retain=True,
        activity_key=ACTIVITY_COL,
        timestamp_key=TIMESTAMP_COL,
        case_id_key=CASE_ID_COL,
    )
    pm4py_ids = set(pm4py_filtered[CASE_ID_COL].unique()) if not pm4py_filtered.empty else set()
    if pm4py_ids != canonical_ids:
        warnings.append(
            f"Audit note: pm4py.filter_end_activities returned {len(pm4py_ids)} cases vs "
            f"{len(canonical_ids)} canonical cases due to identical-timestamp endpoint ties; "
            "canonical _original_order tie-breaker was applied."
        )

    mean_days = compute_mean_cycle_time_days(summary_df, canonical_ids)
    evidence_map = {
        str(case_id): [int(order)]
        for case_id, order in zip(canonical_df["case_id"], canonical_df["end_event_order"])
    }
    matched_cases_df = canonical_df[_ENDPOINT_COLUMNS].reset_index(drop=True)

    return AnalysisResult(
        exercise_code="11.7_E",
        title="Exercise 11.7 E - Canceled Cases (Endpoint O_Cancelled)",
        rule_description=rule_description,
        total_cases=total_cases,
        matched_case_count=int(len(canonical_ids)),
        metrics={
            "mean_cycle_time_days": mean_days,
            "denominator": total_cases,
            "matched_labels": matched_labels,
        },
        matched_cases_df=matched_cases_df,
        evidence_map=evidence_map,
        warnings=warnings,
    )


def analyze_exercise_11_7(log_ctx: LogContext) -> dict[str, AnalysisResult]:
    """Run all five Exercise 11.7 sub-analyses (A-E) and return keyed results."""
    return {
        "11.7_A": analyze_exercise_11_7_a(log_ctx),
        "11.7_B": analyze_exercise_11_7_b(log_ctx),
        "11.7_C": analyze_exercise_11_7_c(log_ctx),
        "11.7_D": analyze_exercise_11_7_d(log_ctx),
        "11.7_E": analyze_exercise_11_7_e(log_ctx),
    }


def _analyze_contains_activity(
    *,
    log_ctx: LogContext,
    exercise_code: str,
    title: str,
    target_activity: str,
    rule_description: str,
) -> AnalysisResult:
    summary_df = log_ctx.case_summary_df
    total_cases = int(len(summary_df))
    matched_labels = match_activity_labels(log_ctx.events_df, target_activity)

    if not matched_labels:
        return AnalysisResult(
            exercise_code=exercise_code,
            title=title,
            rule_description=rule_description,
            total_cases=total_cases,
            matched_case_count=0,
            metrics={
                "mean_cycle_time_days": None,
                "denominator": total_cases,
                "matched_labels": [],
            },
            matched_cases_df=pd.DataFrame(columns=_CONTAINS_COLUMNS),
            evidence_map={},
            warnings=[],
        )

    filtered_df = pm4py.filter_event_attribute_values(
        log_ctx.events_df,
        attribute_key=ACTIVITY_COL,
        values=matched_labels,
        level="case",
        retain=True,
        case_id_key=CASE_ID_COL,
    )
    matched_case_ids = set(filtered_df[CASE_ID_COL].unique()) if not filtered_df.empty else set()
    if not matched_case_ids:
        return AnalysisResult(
            exercise_code=exercise_code,
            title=title,
            rule_description=rule_description,
            total_cases=total_cases,
            matched_case_count=0,
            metrics={
                "mean_cycle_time_days": None,
                "denominator": total_cases,
                "matched_labels": matched_labels,
            },
            matched_cases_df=pd.DataFrame(columns=_CONTAINS_COLUMNS),
            evidence_map={},
            warnings=[],
        )

    target_rows = filtered_df[filtered_df[ACTIVITY_COL].isin(matched_labels)]
    evidence_map: dict[str, list[int]] = {
        str(case_id): grp[ORIGINAL_ORDER_COL].astype(int).tolist()
        for case_id, grp in target_rows.groupby(CASE_ID_COL, sort=False)
    }
    occ_counts = target_rows.groupby(CASE_ID_COL, sort=False).size()

    matched_cases_df = summary_df[summary_df["case_id"].isin(matched_case_ids)][
        _ALL_CASES_COLUMNS
    ].copy()
    matched_cases_df.insert(
        1,
        "target_occurrences",
        matched_cases_df["case_id"].map(occ_counts).astype("int64"),
    )
    matched_cases_df = matched_cases_df[_CONTAINS_COLUMNS].reset_index(drop=True)

    mean_days = compute_mean_cycle_time_days(summary_df, matched_case_ids)

    return AnalysisResult(
        exercise_code=exercise_code,
        title=title,
        rule_description=rule_description,
        total_cases=total_cases,
        matched_case_count=int(len(matched_case_ids)),
        metrics={
            "mean_cycle_time_days": mean_days,
            "denominator": total_cases,
            "matched_labels": matched_labels,
        },
        matched_cases_df=matched_cases_df,
        evidence_map=evidence_map,
        warnings=[],
    )
