"""Exercise 11.22 analyzer: trace-level O_Cancelled eventually followed by O_Accepted."""

from __future__ import annotations

import pandas as pd
import pm4py

from bpic17_analyzer.core.constants import (
    ACTIVITY_COL,
    ACT_O_ACCEPTED,
    ACT_O_CANCELLED,
    CASE_ID_COL,
    ORIGINAL_ORDER_COL,
    TIMESTAMP_COL,
)
from bpic17_analyzer.core.loader import match_activity_labels
from bpic17_analyzer.core.models import AnalysisResult, LogContext

_EX11_22_COLUMNS: list[str] = [
    "case_id",
    "first_cancel_time",
    "following_accept_time",
    "events_between",
    "same_timestamp_tie",
    "duration_days",
]


def analyze_exercise_11_22(log_ctx: LogContext) -> AnalysisResult:
    """Compute Exercise 11.22: cases where O_Cancelled eventually precedes O_Accepted (i < j)."""
    summary_df = log_ctx.case_summary_df
    events_df = log_ctx.events_df
    total_cases = int(len(summary_df))
    rule_description = (
        "Trace-level EVENTUALLY FOLLOWS ordering on canonical trace positions: exists (i, j) "
        "with i < j where event[i] is 'O_Cancelled' and event[j] is 'O_Accepted' "
        "(non-adjacent allowed; not an endpoint filter). Percentage uses total active cases "
        "as explicit denominator."
    )

    first_labels = match_activity_labels(events_df, ACT_O_CANCELLED)
    second_labels = match_activity_labels(events_df, ACT_O_ACCEPTED)

    if not first_labels or not second_labels:
        return AnalysisResult(
            exercise_code="11.22",
            title="Exercise 11.22 - O_Cancelled Eventually Followed By O_Accepted",
            rule_description=rule_description,
            total_cases=total_cases,
            matched_case_count=0,
            metrics={
                "denominator": total_cases,
                "percentage": 0.0,
                "same_timestamp_tie_count": 0,
            },
            matched_cases_df=pd.DataFrame(columns=_EX11_22_COLUMNS),
            evidence_map={},
            warnings=[],
        )

    # Because events_df has a 0..N-1 RangeIndex sorted by (case_id, ts, _original_order),
    # positional index increases monotonically within every case.
    first_rows = events_df[events_df[ACTIVITY_COL].isin(first_labels)]
    second_rows = events_df[events_df[ACTIVITY_COL].isin(second_labels)]

    first_min = (
        first_rows.groupby(CASE_ID_COL, sort=False)
        .head(1)[[CASE_ID_COL, TIMESTAMP_COL, ORIGINAL_ORDER_COL]]
        .copy()
    )
    first_min["first_pos"] = first_min.index.to_numpy(dtype="int64")
    first_min = first_min.rename(
        columns={
            CASE_ID_COL: "case_id",
            TIMESTAMP_COL: "first_cancel_time",
            ORIGINAL_ORDER_COL: "first_cancel_order",
        }
    )

    second_max = (
        second_rows.groupby(CASE_ID_COL, sort=False)
        .tail(1)[[CASE_ID_COL]]
        .copy()
    )
    second_max["max_second_pos"] = second_max.index.to_numpy(dtype="int64")
    second_max = second_max.rename(columns={CASE_ID_COL: "case_id"})

    # Theorem: exists (i < j) iff min_pos(first) < max_pos(second)
    candidates = first_min.merge(second_max, on="case_id", how="inner")
    candidates = candidates[candidates["first_pos"] < candidates["max_second_pos"]].copy()

    if candidates.empty:
        warnings = _cross_check_pm4py_eventually_follows(
            events_df=events_df,
            first_labels=first_labels,
            second_labels=second_labels,
            canonical_case_ids=set(),
        )
        return AnalysisResult(
            exercise_code="11.22",
            title="Exercise 11.22 - O_Cancelled Eventually Followed By O_Accepted",
            rule_description=rule_description,
            total_cases=total_cases,
            matched_case_count=0,
            metrics={
                "denominator": total_cases,
                "percentage": 0.0,
                "same_timestamp_tie_count": 0,
            },
            matched_cases_df=pd.DataFrame(columns=_EX11_22_COLUMNS),
            evidence_map={},
            warnings=warnings,
        )

    # Extract deterministic evidence pair (i*, j*) where j* = min { j > i* | event[j] == O_Accepted }
    first_pos_by_case = dict(zip(candidates["case_id"], candidates["first_pos"]))
    matched_case_ids = set(first_pos_by_case.keys())

    second_candidates = second_rows[second_rows[CASE_ID_COL].isin(matched_case_ids)].copy()
    second_candidates["second_pos"] = second_candidates.index.to_numpy(dtype="int64")
    second_candidates["first_pos"] = second_candidates[CASE_ID_COL].map(first_pos_by_case)
    second_after = second_candidates[
        second_candidates["second_pos"] > second_candidates["first_pos"]
    ]
    first_following_accept = (
        second_after.groupby(CASE_ID_COL, sort=False)
        .head(1)[[CASE_ID_COL, TIMESTAMP_COL, ORIGINAL_ORDER_COL, "second_pos"]]
        .rename(
            columns={
                CASE_ID_COL: "case_id",
                TIMESTAMP_COL: "following_accept_time",
                ORIGINAL_ORDER_COL: "following_accept_order",
            }
        )
    )

    paired = candidates.merge(first_following_accept, on="case_id", how="inner")
    paired["events_between"] = (
        paired["second_pos"] - paired["first_pos"] - 1
    ).astype("int64")
    paired["same_timestamp_tie"] = (
        paired["first_cancel_time"] == paired["following_accept_time"]
    )

    evidence_map: dict[str, list[int]] = {
        str(cid): [int(c_ord), int(a_ord)]
        for cid, c_ord, a_ord in zip(
            paired["case_id"],
            paired["first_cancel_order"],
            paired["following_accept_order"],
        )
    }

    matched_df = paired.merge(
        summary_df[["case_id", "duration_days"]],
        on="case_id",
        how="left",
    )[_EX11_22_COLUMNS].sort_values(
        by=["case_id"],
        ascending=[True],
        kind="mergesort",
    ).reset_index(drop=True)

    matched_count = int(len(matched_df))
    percentage = (matched_count / total_cases * 100.0) if total_cases > 0 else 0.0
    tie_count = int(matched_df["same_timestamp_tie"].sum())

    warnings = _cross_check_pm4py_eventually_follows(
        events_df=events_df,
        first_labels=first_labels,
        second_labels=second_labels,
        canonical_case_ids=matched_case_ids,
    )

    return AnalysisResult(
        exercise_code="11.22",
        title="Exercise 11.22 - O_Cancelled Eventually Followed By O_Accepted",
        rule_description=rule_description,
        total_cases=total_cases,
        matched_case_count=matched_count,
        metrics={
            "denominator": total_cases,
            "percentage": percentage,
            "same_timestamp_tie_count": tie_count,
        },
        matched_cases_df=matched_df,
        evidence_map=evidence_map,
        warnings=warnings,
    )


def _cross_check_pm4py_eventually_follows(
    *,
    events_df: pd.DataFrame,
    first_labels: list[str],
    second_labels: list[str],
    canonical_case_ids: set[str],
) -> list[str]:
    relations = [(f_lbl, s_lbl) for f_lbl in first_labels for s_lbl in second_labels]
    pm4py_df = pm4py.filter_eventually_follows_relation(
        events_df,
        relations,
        retain=True,
        activity_key=ACTIVITY_COL,
        timestamp_key=TIMESTAMP_COL,
        case_id_key=CASE_ID_COL,
    )
    pm4py_ids = set(pm4py_df[CASE_ID_COL].unique()) if not pm4py_df.empty else set()
    if pm4py_ids != canonical_case_ids:
        return [
            f"Audit note: pm4py.filter_eventually_follows_relation returned {len(pm4py_ids)} "
            f"cases vs {len(canonical_case_ids)} canonical cases (likely due to identical-timestamp "
            "tie handling); canonical position ordering i < j was preserved."
        ]
    return []
