"""General-purpose case-level filter pipeline (Disco-style) with zero PySide6 imports."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np
import pandas as pd

from bpic17_analyzer.core.constants import (
    ACTIVITY_COL,
    CASE_ID_COL,
    INVALID_RESOURCE_TOKENS,
    LIFECYCLE_COL,
    RESOURCE_COL,
)
from bpic17_analyzer.core.durations import compute_mean_cycle_time_days
from bpic17_analyzer.core.loader import _build_case_row_slices
from bpic17_analyzer.core.models import LogContext

FilterRuleType = Literal[
    "activity_contains",
    "activity_exclude",
    "endpoints",
    "follower",
    "rework",
    "duration",
]


@dataclass(frozen=True)
class FilterRule:
    """Single dynamic case-level filter rule applied in Filter Studio."""

    rule_id: str
    rule_type: FilterRuleType
    enabled: bool = True
    params: dict[str, Any] = field(default_factory=dict)
    summary: str = ""


@dataclass(frozen=True)
class FilterExecutionSummary:
    """Before/after retention statistics for an executed filter pipeline."""

    original_case_count: int
    retained_case_count: int
    retained_case_percentage: float
    original_event_count: int
    retained_event_count: int
    filtered_mean_duration_days: float | None
    applied_rule_count: int
    active_rule_summaries: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def get_filter_options(log_ctx: LogContext) -> dict[str, Any]:
    """Extract dynamic dropdown options directly from the active/raw event log."""
    events_df = log_ctx.events_df
    summary_df = log_ctx.case_summary_df

    activities = sorted(
        events_df[ACTIVITY_COL].dropna().astype(str).str.strip().unique().tolist()
    )

    lifecycles: list[str] = []
    if log_ctx.validation.has_lifecycle and LIFECYCLE_COL in events_df.columns:
        lifecycles = sorted(
            val
            for val in events_df[LIFECYCLE_COL].dropna().astype(str).str.strip().unique().tolist()
            if val != ""
        )

    resources: list[str] = []
    if log_ctx.validation.has_resource and RESOURCE_COL in events_df.columns:
        resources = sorted(
            val
            for val in events_df[RESOURCE_COL].dropna().astype(str).str.strip().unique().tolist()
            if val.lower() not in INVALID_RESOURCE_TOKENS
        )

    min_days = float(summary_df["duration_days"].min()) if not summary_df.empty else 0.0
    max_days = float(summary_df["duration_days"].max()) if not summary_df.empty else 0.0

    return {
        "activities": activities,
        "lifecycles": lifecycles,
        "resources": resources,
        "has_lifecycle": log_ctx.validation.has_lifecycle,
        "has_resource": log_ctx.validation.has_resource,
        "min_duration_days": min_days,
        "max_duration_days": max_days,
    }


def describe_filter_rule(rule: FilterRule) -> str:
    """Build a concise human-readable description for a FilterRule."""
    if rule.summary.strip():
        return rule.summary.strip()

    p = rule.params
    if rule.rule_type == "activity_contains":
        attr = p.get("attribute", ACTIVITY_COL)
        mode = str(p.get("match_mode", "any")).upper()
        vals = ", ".join(str(v) for v in p.get("values", []))
        return f"Contains ({mode}) {attr} in [{vals}]"

    if rule.rule_type == "activity_exclude":
        attr = p.get("attribute", ACTIVITY_COL)
        vals = ", ".join(str(v) for v in p.get("values", []))
        return f"Exclude cases where {attr} in [{vals}]"

    if rule.rule_type == "endpoints":
        parts: list[str] = []
        starts = [str(v) for v in p.get("start_activities", []) if str(v).strip()]
        ends = [str(v) for v in p.get("end_activities", []) if str(v).strip()]
        if starts:
            parts.append(f"Start in [{', '.join(starts)}]")
        if ends:
            parts.append(f"End in [{', '.join(ends)}]")
        return "Endpoints: " + (" AND ".join(parts) if parts else "Any")

    if rule.rule_type == "follower":
        rel = str(p.get("relation", "eventually")).lower()
        rel_label = "directly followed by" if rel == "directly" else "eventually followed by"
        return f"Follower: '{p.get('first_activity', '')}' {rel_label} '{p.get('second_activity', '')}'"

    if rule.rule_type == "rework":
        act = str(p.get("activity", ""))
        min_count = int(p.get("min_count", 2))
        lc = str(p.get("lifecycle") or "").strip()
        same_res = bool(p.get("same_resource", False))
        details = f">= {min_count}x"
        if lc and lc.upper() != "ALL":
            details += f" (lifecycle={lc})"
        if same_res:
            details += " by same identified resource"
        return f"Rework: '{act}' {details}"

    if rule.rule_type == "duration":
        min_d = p.get("min_days")
        max_d = p.get("max_days")
        lo = f"{float(min_d):.2f}" if min_d is not None else "0.00"
        hi = f"{float(max_d):.2f}" if max_d is not None else "inf"
        return f"Duration: [{lo}, {hi}] days"

    return f"Filter ({rule.rule_type})"


def apply_filter_pipeline(
    raw_ctx: LogContext,
    rules: Sequence[FilterRule],
) -> tuple[LogContext, FilterExecutionSummary]:
    """Apply enabled case-level filter rules sequentially (AND logic) to raw_ctx.

    Always preserves full unfiltered traces and original precomputed durations from
    ``raw_ctx.case_summary_df``.
    """
    original_cases = int(len(raw_ctx.case_summary_df))
    original_events = int(len(raw_ctx.events_df))

    enabled_rules = [r for r in rules if r.enabled]
    if not enabled_rules:
        mean_days = compute_mean_cycle_time_days(raw_ctx.case_summary_df)
        summary = FilterExecutionSummary(
            original_case_count=original_cases,
            retained_case_count=original_cases,
            retained_case_percentage=100.0 if original_cases > 0 else 0.0,
            original_event_count=original_events,
            retained_event_count=original_events,
            filtered_mean_duration_days=mean_days,
            applied_rule_count=0,
            active_rule_summaries=[],
            warnings=[],
        )
        return raw_ctx, summary

    retained_ids: set[str] = set(raw_ctx.case_summary_df["case_id"].astype(str))
    warnings: list[str] = []
    active_summaries: list[str] = []

    for rule in enabled_rules:
        active_summaries.append(describe_filter_rule(rule))
        if not retained_ids:
            continue
        matched_ids, rule_warnings = _evaluate_single_rule(raw_ctx, rule)
        warnings.extend(rule_warnings)
        retained_ids &= matched_ids

    if not retained_ids:
        empty_events = raw_ctx.events_df.iloc[0:0].copy().reset_index(drop=True)
        empty_summary = raw_ctx.case_summary_df.iloc[0:0].copy().reset_index(drop=True)
        filtered_ctx = LogContext(
            file_path=raw_ctx.file_path,
            events_df=empty_events,
            case_summary_df=empty_summary,
            case_row_slices={},
            validation=raw_ctx.validation,
        )
        warnings.append("Active filter pipeline retained 0 cases.")
        exec_summary = FilterExecutionSummary(
            original_case_count=original_cases,
            retained_case_count=0,
            retained_case_percentage=0.0,
            original_event_count=original_events,
            retained_event_count=0,
            filtered_mean_duration_days=None,
            applied_rule_count=len(enabled_rules),
            active_rule_summaries=active_summaries,
            warnings=warnings,
        )
        return filtered_ctx, exec_summary

    events_mask = raw_ctx.events_df[CASE_ID_COL].isin(retained_ids)
    filtered_events = raw_ctx.events_df.loc[events_mask].copy().reset_index(drop=True)

    summary_mask = raw_ctx.case_summary_df["case_id"].isin(retained_ids)
    filtered_summary = raw_ctx.case_summary_df.loc[summary_mask].copy().reset_index(drop=True)

    filtered_slices = _build_case_row_slices(filtered_events)
    filtered_ctx = LogContext(
        file_path=raw_ctx.file_path,
        events_df=filtered_events,
        case_summary_df=filtered_summary,
        case_row_slices=filtered_slices,
        validation=raw_ctx.validation,
    )

    retained_cases = int(len(filtered_summary))
    retained_events = int(len(filtered_events))
    retained_pct = (retained_cases / original_cases * 100.0) if original_cases > 0 else 0.0
    mean_days = compute_mean_cycle_time_days(filtered_summary)

    exec_summary = FilterExecutionSummary(
        original_case_count=original_cases,
        retained_case_count=retained_cases,
        retained_case_percentage=retained_pct,
        original_event_count=original_events,
        retained_event_count=retained_events,
        filtered_mean_duration_days=mean_days,
        applied_rule_count=len(enabled_rules),
        active_rule_summaries=active_summaries,
        warnings=warnings,
    )
    return filtered_ctx, exec_summary


def _evaluate_single_rule(
    raw_ctx: LogContext,
    rule: FilterRule,
) -> tuple[set[str], list[str]]:
    if rule.rule_type == "activity_contains":
        return _eval_activity_contains(raw_ctx, rule.params)
    if rule.rule_type == "activity_exclude":
        return _eval_activity_exclude(raw_ctx, rule.params)
    if rule.rule_type == "endpoints":
        return _eval_endpoints(raw_ctx, rule.params)
    if rule.rule_type == "follower":
        return _eval_follower(raw_ctx, rule.params)
    if rule.rule_type == "rework":
        return _eval_rework(raw_ctx, rule.params)
    if rule.rule_type == "duration":
        return _eval_duration(raw_ctx, rule.params)
    raise ValueError(f"Unsupported filter rule_type: {rule.rule_type}")


def _normalized_value_set(values: Sequence[Any]) -> set[str]:
    return {str(v).strip().lower() for v in values if v is not None and str(v).strip() != ""}


def _eval_activity_contains(
    raw_ctx: LogContext,
    params: dict[str, Any],
) -> tuple[set[str], list[str]]:
    attribute = str(params.get("attribute", ACTIVITY_COL))
    target_set = _normalized_value_set(params.get("values", []))
    match_mode = str(params.get("match_mode", "any")).strip().lower()

    if not target_set:
        return set(raw_ctx.case_summary_df["case_id"].astype(str)), []

    if attribute not in raw_ctx.events_df.columns:
        return set(), [f"Filter skipped/empty: column '{attribute}' not present in event log."]

    norm_series = raw_ctx.events_df[attribute].fillna("").astype(str).str.strip().str.lower()
    matched_rows = raw_ctx.events_df.loc[norm_series.isin(target_set), [CASE_ID_COL]].copy()
    if matched_rows.empty:
        return set(), []

    if match_mode == "all" and len(target_set) > 1:
        matched_rows["_val"] = norm_series.loc[matched_rows.index]
        per_case_nunique = matched_rows.groupby(CASE_ID_COL, sort=False)["_val"].nunique()
        qualified = per_case_nunique[per_case_nunique == len(target_set)].index
        return set(qualified.astype(str)), []

    return set(matched_rows[CASE_ID_COL].astype(str).unique()), []


def _eval_activity_exclude(
    raw_ctx: LogContext,
    params: dict[str, Any],
) -> tuple[set[str], list[str]]:
    attribute = str(params.get("attribute", ACTIVITY_COL))
    target_set = _normalized_value_set(params.get("values", []))
    all_cases = set(raw_ctx.case_summary_df["case_id"].astype(str))

    if not target_set:
        return all_cases, []

    if attribute not in raw_ctx.events_df.columns:
        return all_cases, [
            f"Exclude filter warning: column '{attribute}' not present in event log; no cases excluded."
        ]

    norm_series = raw_ctx.events_df[attribute].fillna("").astype(str).str.strip().str.lower()
    excluded_ids = set(
        raw_ctx.events_df.loc[norm_series.isin(target_set), CASE_ID_COL].astype(str).unique()
    )
    return all_cases - excluded_ids, []


def _eval_endpoints(
    raw_ctx: LogContext,
    params: dict[str, Any],
) -> tuple[set[str], list[str]]:
    start_targets = _normalized_value_set(params.get("start_activities", []))
    end_targets = _normalized_value_set(params.get("end_activities", []))
    all_cases = set(raw_ctx.case_summary_df["case_id"].astype(str))

    if not start_targets and not end_targets:
        return all_cases, []

    retained = set(all_cases)
    if start_targets:
        first_rows = raw_ctx.events_df.groupby(CASE_ID_COL, sort=False).head(1)
        start_norm = first_rows[ACTIVITY_COL].astype(str).str.strip().str.lower()
        start_ids = set(first_rows.loc[start_norm.isin(start_targets), CASE_ID_COL].astype(str))
        retained &= start_ids

    if end_targets:
        end_norm = raw_ctx.case_summary_df["end_activity"].astype(str).str.strip().str.lower()
        end_ids = set(raw_ctx.case_summary_df.loc[end_norm.isin(end_targets), "case_id"].astype(str))
        retained &= end_ids

    return retained, []


def _eval_follower(
    raw_ctx: LogContext,
    params: dict[str, Any],
) -> tuple[set[str], list[str]]:
    first_norm = str(params.get("first_activity", "")).strip().lower()
    second_norm = str(params.get("second_activity", "")).strip().lower()
    relation = str(params.get("relation", "eventually")).strip().lower()

    if not first_norm or not second_norm:
        return set(raw_ctx.case_summary_df["case_id"].astype(str)), []

    df = raw_ctx.events_df
    act_norm = df[ACTIVITY_COL].astype(str).str.strip().str.lower()

    if relation == "directly":
        case_arr = df[CASE_ID_COL].to_numpy()
        act_arr = act_norm.to_numpy()
        if len(act_arr) < 2:
            return set(), []
        same_case = case_arr[:-1] == case_arr[1:]
        direct_hit = same_case & (act_arr[:-1] == first_norm) & (act_arr[1:] == second_norm)
        hit_indices = np.flatnonzero(direct_hit)
        return set(case_arr[hit_indices].astype(str)), []

    # Eventually follows: exists (i < j) iff min_pos(first) < max_pos(second)
    first_rows = df.loc[act_norm == first_norm, [CASE_ID_COL]]
    second_rows = df.loc[act_norm == second_norm, [CASE_ID_COL]]
    if first_rows.empty or second_rows.empty:
        return set(), []

    first_min = first_rows.groupby(CASE_ID_COL, sort=False).head(1).copy()
    first_min["min_pos"] = first_min.index.to_numpy(dtype="int64")

    second_max = second_rows.groupby(CASE_ID_COL, sort=False).tail(1).copy()
    second_max["max_pos"] = second_max.index.to_numpy(dtype="int64")

    joined = first_min.merge(second_max, on=CASE_ID_COL, how="inner")
    matched = joined.loc[joined["min_pos"] < joined["max_pos"], CASE_ID_COL]
    return set(matched.astype(str)), []


def _eval_rework(
    raw_ctx: LogContext,
    params: dict[str, Any],
) -> tuple[set[str], list[str]]:
    target_norm = str(params.get("activity", "")).strip().lower()
    min_count = max(1, int(params.get("min_count", 2)))
    lifecycle = str(params.get("lifecycle") or "").strip().lower()
    same_resource = bool(params.get("same_resource", False))

    if not target_norm:
        return set(raw_ctx.case_summary_df["case_id"].astype(str)), []

    df = raw_ctx.events_df
    warnings: list[str] = []

    use_lifecycle = bool(lifecycle) and lifecycle != "all"
    if use_lifecycle and (not raw_ctx.validation.has_lifecycle or LIFECYCLE_COL not in df.columns):
        return set(), [
            "Rework filter requires 'lifecycle:transition', which is missing in this event log."
        ]

    if same_resource and (not raw_ctx.validation.has_resource or RESOURCE_COL not in df.columns):
        return set(), [
            "Same-resource rework filter requires 'org:resource', which is missing in this event log."
        ]

    mask = df[ACTIVITY_COL].astype(str).str.strip().str.lower() == target_norm
    if use_lifecycle:
        lc_norm = df[LIFECYCLE_COL].fillna("").astype(str).str.strip().str.lower()
        mask &= lc_norm == lifecycle

    subset = df.loc[mask]
    if subset.empty:
        return set(), warnings

    if same_resource:
        raw_res = subset[RESOURCE_COL]
        clean_res = raw_res.fillna("").astype(str).str.strip()
        valid_mask = raw_res.notna() & (~clean_res.str.lower().isin(INVALID_RESOURCE_TOKENS))
        excluded = int((~valid_mask).sum())
        if excluded > 0:
            warnings.append(
                f"Rework filter excluded {excluded} event(s) with missing, empty, or 'UNKNOWN' resource."
            )
        valid_subset = subset.loc[valid_mask, [CASE_ID_COL]].copy()
        if valid_subset.empty:
            return set(), warnings
        valid_subset["_res"] = clean_res.loc[valid_mask]
        pair_counts = valid_subset.groupby([CASE_ID_COL, "_res"], sort=False).size()
        qualified_pairs = pair_counts[pair_counts >= min_count]
        matched_ids = set(qualified_pairs.index.get_level_values(0).astype(str))
        return matched_ids, warnings

    case_counts = subset.groupby(CASE_ID_COL, sort=False).size()
    matched_ids = set(case_counts[case_counts >= min_count].index.astype(str))
    return matched_ids, warnings


def _eval_duration(
    raw_ctx: LogContext,
    params: dict[str, Any],
) -> tuple[set[str], list[str]]:
    min_days = params.get("min_days")
    max_days = params.get("max_days")
    summary_df = raw_ctx.case_summary_df

    mask = pd.Series(True, index=summary_df.index)
    if min_days is not None:
        mask &= summary_df["duration_days"] >= float(min_days)
    if max_days is not None:
        mask &= summary_df["duration_days"] <= float(max_days)

    return set(summary_df.loc[mask, "case_id"].astype(str)), []
