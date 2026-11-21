"""Exercise 11.18 analyzer: same-resource repeated complete occurrences."""

from __future__ import annotations

import pandas as pd

from bpic17_analyzer.core.analyzers.ex11_15 import (
    format_timestamps_summary,
    select_completed_target_events,
)
from bpic17_analyzer.core.constants import (
    ACT_W_ASSESS_FRAUD,
    CASE_ID_COL,
    INVALID_RESOURCE_TOKENS,
    ORIGINAL_ORDER_COL,
    RESOURCE_COL,
    TIMESTAMP_COL,
)
from bpic17_analyzer.core.models import AnalysisResult, LogContext

_EX11_18_COLUMNS: list[str] = [
    "case_id",
    "resource_id",
    "complete_count",
    "duration_days",
    "completed_timestamps_summary",
]


def analyze_exercise_11_18(log_ctx: LogContext) -> AnalysisResult:
    """Compute Exercise 11.18: cases with >= 2 complete W_Assess Potential Fraud by same resource."""
    summary_df = log_ctx.case_summary_df
    total_cases = int(len(summary_df))
    rule_description = (
        "Within a single case, >= 2 events with concept:name == 'W_Assess Potential Fraud' "
        "(case-insensitive exact match, trimmed) AND lifecycle:transition == 'complete' "
        "performed by the same identified org:resource (NaN, None, empty/whitespace, and "
        "'UNKNOWN' excluded). Matched count reflects unique cases."
    )

    missing_cols: list[str] = []
    if not log_ctx.validation.has_lifecycle:
        missing_cols.append("lifecycle:transition")
    if not log_ctx.validation.has_resource:
        missing_cols.append("org:resource")

    if missing_cols:
        return AnalysisResult(
            exercise_code="11.18",
            title="Exercise 11.18 - Same-Resource Repeated Fraud Assessment",
            rule_description=rule_description,
            total_cases=total_cases,
            matched_case_count=0,
            metrics={
                "denominator": total_cases,
                "qualifying_pair_count": 0,
                "excluded_missing_resource_events": 0,
            },
            matched_cases_df=pd.DataFrame(columns=_EX11_18_COLUMNS),
            evidence_map={},
            warnings=[
                "Missing required column(s) for Exercise 11.18: "
                + ", ".join(missing_cols)
                + ". Complete-only same-resource verification cannot be performed."
            ],
        )

    completed = select_completed_target_events(log_ctx.events_df, ACT_W_ASSESS_FRAUD)
    if completed.empty:
        return AnalysisResult(
            exercise_code="11.18",
            title="Exercise 11.18 - Same-Resource Repeated Fraud Assessment",
            rule_description=rule_description,
            total_cases=total_cases,
            matched_case_count=0,
            metrics={
                "denominator": total_cases,
                "qualifying_pair_count": 0,
                "excluded_missing_resource_events": 0,
            },
            matched_cases_df=pd.DataFrame(columns=_EX11_18_COLUMNS),
            evidence_map={},
            warnings=[],
        )

    raw_resource = completed[RESOURCE_COL]
    is_na = raw_resource.isna()
    clean_resource = raw_resource.fillna("").astype(str).str.strip()
    is_invalid_token = clean_resource.str.lower().isin(INVALID_RESOURCE_TOKENS)
    valid_mask = (~is_na) & (~is_invalid_token)

    excluded_count = int((~valid_mask).sum())
    warnings: list[str] = []
    if excluded_count > 0:
        warnings.append(
            f"Excluded {excluded_count} completed 'W_Assess Potential Fraud' event(s) "
            "with missing, empty, or 'UNKNOWN' org:resource values."
        )

    valid_completed = completed[valid_mask].copy()
    if valid_completed.empty:
        return AnalysisResult(
            exercise_code="11.18",
            title="Exercise 11.18 - Same-Resource Repeated Fraud Assessment",
            rule_description=rule_description,
            total_cases=total_cases,
            matched_case_count=0,
            metrics={
                "denominator": total_cases,
                "qualifying_pair_count": 0,
                "excluded_missing_resource_events": excluded_count,
            },
            matched_cases_df=pd.DataFrame(columns=_EX11_18_COLUMNS),
            evidence_map={},
            warnings=warnings,
        )

    valid_completed["_clean_resource"] = clean_resource[valid_mask]

    pair_counts = (
        valid_completed.groupby([CASE_ID_COL, "_clean_resource"], sort=False)
        .size()
        .reset_index(name="complete_count")
    )
    qualifying_pairs = pair_counts[pair_counts["complete_count"] >= 2].copy()

    if qualifying_pairs.empty:
        return AnalysisResult(
            exercise_code="11.18",
            title="Exercise 11.18 - Same-Resource Repeated Fraud Assessment",
            rule_description=rule_description,
            total_cases=total_cases,
            matched_case_count=0,
            metrics={
                "denominator": total_cases,
                "qualifying_pair_count": 0,
                "excluded_missing_resource_events": excluded_count,
            },
            matched_cases_df=pd.DataFrame(columns=_EX11_18_COLUMNS),
            evidence_map={},
            warnings=warnings,
        )

    qualifying_pair_set = set(
        zip(
            qualifying_pairs[CASE_ID_COL].astype(str),
            qualifying_pairs["_clean_resource"].astype(str),
        )
    )
    pair_mask = [
        (str(c), str(r)) in qualifying_pair_set
        for c, r in zip(valid_completed[CASE_ID_COL], valid_completed["_clean_resource"])
    ]
    qualifying_events = valid_completed[pair_mask]

    evidence_map: dict[str, list[int]] = {}
    pair_ts_summaries: dict[tuple[str, str], str] = {}
    for (case_id, res_id), grp in qualifying_events.groupby(
        [CASE_ID_COL, "_clean_resource"], sort=False
    ):
        cid = str(case_id)
        rid = str(res_id)
        pair_ts_summaries[(cid, rid)] = format_timestamps_summary(grp[TIMESTAMP_COL])
        evidence_map.setdefault(cid, []).extend(grp[ORIGINAL_ORDER_COL].astype(int).tolist())

    for cid in evidence_map:
        evidence_map[cid].sort()

    qualifying_pairs = qualifying_pairs.rename(
        columns={CASE_ID_COL: "case_id", "_clean_resource": "resource_id"}
    )
    qualifying_pairs["completed_timestamps_summary"] = [
        pair_ts_summaries[(str(c), str(r))]
        for c, r in zip(qualifying_pairs["case_id"], qualifying_pairs["resource_id"])
    ]
    matched_df = qualifying_pairs.merge(
        summary_df[["case_id", "duration_days"]],
        on="case_id",
        how="left",
    )[_EX11_18_COLUMNS]
    matched_df = matched_df.sort_values(
        by=["complete_count", "case_id", "resource_id"],
        ascending=[False, True, True],
        kind="mergesort",
    ).reset_index(drop=True)

    unique_case_count = int(matched_df["case_id"].nunique())

    return AnalysisResult(
        exercise_code="11.18",
        title="Exercise 11.18 - Same-Resource Repeated Fraud Assessment",
        rule_description=rule_description,
        total_cases=total_cases,
        matched_case_count=unique_case_count,
        metrics={
            "denominator": total_cases,
            "qualifying_pair_count": int(len(matched_df)),
            "excluded_missing_resource_events": excluded_count,
        },
        matched_cases_df=matched_df,
        evidence_map=evidence_map,
        warnings=warnings,
    )
