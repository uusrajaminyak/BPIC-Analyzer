"""General-purpose event-level & case-level filter pipeline (Disco-style) with zero PySide6 imports."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np
import pandas as pd

from bpic17_analyzer.core.constants import (
    ACTIVITY_COL,
    CASE_ID_COL,
    INTERNAL_COLUMNS,
    INVALID_RESOURCE_TOKENS,
    LIFECYCLE_COL,
    LOCAL_TIMESTAMP_COL,
    RESOURCE_COL,
    TIMESTAMP_COL,
)
from bpic17_analyzer.core.durations import compute_case_summary, compute_mean_cycle_time_days
from bpic17_analyzer.core.loader import _build_case_row_slices
from bpic17_analyzer.core.models import LogContext
from bpic17_analyzer.core.overview import compute_activity_case_stats, compute_process_variants

FilterRuleType = Literal[
    "event_activity",
    "event_lifecycle",
    "case_attribute_numeric",
    "activity_contains",
    "activity_exclude",
    "endpoints",
    "time_window",
    "variant_top_k",
    "follower",
    "rework",
    "duration",
]

EVENT_LEVEL_RULE_TYPES: frozenset[str] = frozenset({"event_activity", "event_lifecycle"})


@dataclass(frozen=True)
class FilterRule:
    """Single dynamic event-level or case-level filter rule applied in Filter Studio."""

    rule_id: str
    rule_type: FilterRuleType
    enabled: bool = True
    params: dict[str, Any] = field(default_factory=dict)
    summary: str = ""


@dataclass(frozen=True)
class FilterExecutionSummary:
    """Before/after retention statistics, activity counts, and variants for a filter pipeline."""

    original_case_count: int
    retained_case_count: int
    retained_case_percentage: float
    original_event_count: int
    retained_event_count: int
    filtered_mean_duration_days: float | None
    applied_rule_count: int
    active_rule_summaries: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    original_unique_activities: int = 0
    retained_unique_activities: int = 0
    removed_activities: list[str] = field(default_factory=list)
    retained_variant_count: int = 0
    activity_stats_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    variants_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    has_event_level_rules: bool = False


def get_filter_options(log_ctx: LogContext) -> dict[str, Any]:
    """Extract dynamic dropdown options, numeric attributes, time bounds, and variants from log."""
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

    # Dynamically discover numeric or numeric-string attributes (e.g., case:AMOUNT_REQ, Age, CRP)
    excluded_cols = {
        CASE_ID_COL,
        ACTIVITY_COL,
        TIMESTAMP_COL,
        LIFECYCLE_COL,
        RESOURCE_COL,
        *INTERNAL_COLUMNS,
    }
    numeric_attributes: list[dict[str, Any]] = []
    for col in events_df.columns:
        if col in excluded_cols:
            continue
        series = events_df[col]
        if pd.api.types.is_bool_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
            continue
        non_null = series.dropna()
        if non_null.empty:
            continue
        if pd.api.types.is_numeric_dtype(series):
            num_vals = non_null.astype("float64")
        else:
            # Sample first 2000 non-null values for fast check on large logs
            sample = non_null.iloc[: min(2000, len(non_null))]
            sample_num = pd.to_numeric(sample, errors="coerce")
            if float(sample_num.notna().mean()) < 0.95:
                continue
            num_vals = pd.to_numeric(non_null, errors="coerce").dropna()
        finite_vals = num_vals[np.isfinite(num_vals)]
        if finite_vals.empty:
            continue
        numeric_attributes.append(
            {
                "column": str(col),
                "min": float(finite_vals.min()),
                "max": float(finite_vals.max()),
            }
        )
    numeric_attributes.sort(key=lambda item: (0 if item["column"].startswith("case:") else 1, item["column"]))

    min_days = float(summary_df["duration_days"].min()) if not summary_df.empty else 0.0
    max_days = float(summary_df["duration_days"].max()) if not summary_df.empty else 0.0

    # Local (original timezone) & UTC time bounds
    if LOCAL_TIMESTAMP_COL in events_df.columns and not events_df.empty:
        min_local = pd.Timestamp(events_df[LOCAL_TIMESTAMP_COL].min())
        max_local = pd.Timestamp(events_df[LOCAL_TIMESTAMP_COL].max())
    elif not events_df.empty:
        min_local = pd.Timestamp(events_df[TIMESTAMP_COL].min()).tz_localize(None)
        max_local = pd.Timestamp(events_df[TIMESTAMP_COL].max()).tz_localize(None)
    else:
        min_local = pd.NaT
        max_local = pd.NaT

    if not events_df.empty:
        min_utc = pd.Timestamp(events_df[TIMESTAMP_COL].min())
        max_utc = pd.Timestamp(events_df[TIMESTAMP_COL].max())
    else:
        min_utc = pd.NaT
        max_utc = pd.NaT

    variants_df = compute_process_variants(events_df)

    return {
        "activities": activities,
        "lifecycles": lifecycles,
        "resources": resources,
        "has_lifecycle": log_ctx.validation.has_lifecycle,
        "has_resource": log_ctx.validation.has_resource,
        "numeric_attributes": numeric_attributes,
        "min_duration_days": min_days,
        "max_duration_days": max_days,
        "min_local_timestamp": min_local,
        "max_local_timestamp": max_local,
        "min_utc_timestamp": min_utc,
        "max_utc_timestamp": max_utc,
        "variant_count": int(len(variants_df)),
    }


def describe_filter_rule(rule: FilterRule) -> str:
    """Build a concise human-readable description for a FilterRule."""
    if rule.summary.strip():
        return rule.summary.strip()

    p = rule.params
    if rule.rule_type == "event_activity":
        mode = "Keep" if str(p.get("mode", "keep")).lower() != "exclude" else "Exclude"
        prefix = str(p.get("prefix", "")).strip()
        vals = [str(v) for v in p.get("values", []) if str(v).strip()]
        if prefix:
            return f"[Event] {mode} activities starting with '{prefix}'"
        return f"[Event] {mode} activities in [{', '.join(vals)}]"

    if rule.rule_type == "event_lifecycle":
        mode = "Keep" if str(p.get("mode", "keep")).lower() != "exclude" else "Exclude"
        vals = ", ".join(str(v) for v in p.get("values", []))
        return f"[Event] {mode} lifecycle in [{vals}]"

    if rule.rule_type == "case_attribute_numeric":
        attr = str(p.get("attribute", ""))
        lo = p.get("min_value")
        hi = p.get("max_value")
        lo_str = f"{float(lo):g}" if lo is not None else "-inf"
        hi_str = f"{float(hi):g}" if hi is not None else "inf"
        return f"[Case] Attribute {attr} in [{lo_str}, {hi_str}]"

    if rule.rule_type == "time_window":
        scope = str(p.get("scope", "case_start"))
        tz_mode = "Original TZ" if str(p.get("timezone_mode", "original")).lower() != "utc" else "UTC"
        st = str(p.get("start_time") or "").strip()
        et = str(p.get("end_time") or "").strip()
        if scope == "has_event_after":
            return f"[Case] Has event after {st} ({tz_mode})"
        if scope == "has_event_before":
            return f"[Case] Has event before {et} ({tz_mode})"
        scope_lbl = {
            "case_start": "Case Start",
            "case_end": "Case End",
            "any_event": "Any Event",
        }.get(scope, scope)
        return f"[Case] Time ({scope_lbl}, {tz_mode}): [{st or '-inf'}, {et or 'inf'}]"

    if rule.rule_type == "variant_top_k":
        top_k = max(1, int(p.get("top_k", 5)))
        return f"[Case] Top-{top_k} Most Frequent Process Variants"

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
    """Apply enabled event-level and case-level filter rules sequentially (AND logic).

    - Case-level rules preserve full unfiltered traces and precomputed durations.
    - Event-level rules prune non-matching events, drop 0-event cases, and recompute
      case summaries on the resulting sublog.
    """
    original_cases = int(len(raw_ctx.case_summary_df))
    original_events = int(len(raw_ctx.events_df))
    orig_act_set = set(
        raw_ctx.events_df[ACTIVITY_COL].dropna().astype(str).str.strip().unique().tolist()
    )

    enabled_rules = [r for r in rules if r.enabled]
    if not enabled_rules:
        mean_days = compute_mean_cycle_time_days(raw_ctx.case_summary_df)
        act_stats = compute_activity_case_stats(raw_ctx.events_df, original_cases)
        variants_df = compute_process_variants(raw_ctx.events_df)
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
            original_unique_activities=len(orig_act_set),
            retained_unique_activities=len(orig_act_set),
            removed_activities=[],
            retained_variant_count=int(len(variants_df)),
            activity_stats_df=act_stats,
            variants_df=variants_df,
            has_event_level_rules=False,
        )
        return raw_ctx, summary

    current_ctx = raw_ctx
    warnings: list[str] = []
    active_summaries: list[str] = []
    has_event_level = False

    for rule in enabled_rules:
        active_summaries.append(describe_filter_rule(rule))
        if current_ctx.events_df.empty:
            continue

        if rule.rule_type in EVENT_LEVEL_RULE_TYPES:
            has_event_level = True
            filtered_events, rule_warnings = _apply_event_level_rule(current_ctx, rule)
            warnings.extend(rule_warnings)
            if filtered_events.empty:
                current_ctx = _build_empty_context(raw_ctx)
            else:
                filtered_events = filtered_events.reset_index(drop=True)
                recomputed_summary = compute_case_summary(filtered_events)
                recomputed_slices = _build_case_row_slices(filtered_events)
                current_ctx = LogContext(
                    file_path=raw_ctx.file_path,
                    events_df=filtered_events,
                    case_summary_df=recomputed_summary,
                    case_row_slices=recomputed_slices,
                    validation=raw_ctx.validation,
                )
        else:
            matched_ids, rule_warnings = _evaluate_case_level_rule(current_ctx, rule)
            warnings.extend(rule_warnings)
            if not matched_ids:
                current_ctx = _build_empty_context(raw_ctx)
            else:
                events_mask = current_ctx.events_df[CASE_ID_COL].isin(matched_ids)
                next_events = current_ctx.events_df.loc[events_mask].copy().reset_index(drop=True)
                summary_mask = current_ctx.case_summary_df["case_id"].isin(matched_ids)
                next_summary = current_ctx.case_summary_df.loc[summary_mask].copy().reset_index(drop=True)
                next_slices = _build_case_row_slices(next_events)
                current_ctx = LogContext(
                    file_path=raw_ctx.file_path,
                    events_df=next_events,
                    case_summary_df=next_summary,
                    case_row_slices=next_slices,
                    validation=raw_ctx.validation,
                )

    retained_cases = int(len(current_ctx.case_summary_df))
    retained_events = int(len(current_ctx.events_df))
    if retained_cases == 0:
        warnings.append("Active filter pipeline retained 0 cases.")

    retained_act_set = set(
        current_ctx.events_df[ACTIVITY_COL].dropna().astype(str).str.strip().unique().tolist()
    )
    removed_activities = sorted(orig_act_set - retained_act_set)
    act_stats = compute_activity_case_stats(current_ctx.events_df, retained_cases)
    variants_df = compute_process_variants(current_ctx.events_df)

    retained_pct = (retained_cases / original_cases * 100.0) if original_cases > 0 else 0.0
    mean_days = compute_mean_cycle_time_days(current_ctx.case_summary_df)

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
        original_unique_activities=len(orig_act_set),
        retained_unique_activities=len(retained_act_set),
        removed_activities=removed_activities,
        retained_variant_count=int(len(variants_df)),
        activity_stats_df=act_stats,
        variants_df=variants_df,
        has_event_level_rules=has_event_level,
    )
    return current_ctx, exec_summary


def _build_empty_context(raw_ctx: LogContext) -> LogContext:
    empty_events = raw_ctx.events_df.iloc[0:0].copy().reset_index(drop=True)
    empty_summary = raw_ctx.case_summary_df.iloc[0:0].copy().reset_index(drop=True)
    return LogContext(
        file_path=raw_ctx.file_path,
        events_df=empty_events,
        case_summary_df=empty_summary,
        case_row_slices={},
        validation=raw_ctx.validation,
    )


def _apply_event_level_rule(
    ctx: LogContext,
    rule: FilterRule,
) -> tuple[pd.DataFrame, list[str]]:
    df = ctx.events_df
    p = rule.params

    if rule.rule_type == "event_activity":
        mode = str(p.get("mode", "keep")).strip().lower()
        prefix = str(p.get("prefix", "")).strip()
        target_set = _normalized_value_set(p.get("values", []))
        act_clean = df[ACTIVITY_COL].fillna("").astype(str).str.strip()

        if prefix:
            match_mask = act_clean.str.lower().str.startswith(prefix.lower())
        elif target_set:
            match_mask = act_clean.str.lower().isin(target_set)
        else:
            return df.copy(), []

        if mode == "exclude":
            match_mask = ~match_mask
        return df.loc[match_mask].copy(), []

    if rule.rule_type == "event_lifecycle":
        if not ctx.validation.has_lifecycle or LIFECYCLE_COL not in df.columns:
            return df.iloc[0:0].copy(), [
                "Event lifecycle filter requires 'lifecycle:transition', which is missing in this log."
            ]
        mode = str(p.get("mode", "keep")).strip().lower()
        target_set = _normalized_value_set(p.get("values", []))
        if not target_set:
            return df.copy(), []
        lc_norm = df[LIFECYCLE_COL].fillna("").astype(str).str.strip().str.lower()
        match_mask = lc_norm.isin(target_set)
        if mode == "exclude":
            match_mask = ~match_mask
        return df.loc[match_mask].copy(), []

    raise ValueError(f"Unsupported event-level rule_type: {rule.rule_type}")


def _evaluate_case_level_rule(
    ctx: LogContext,
    rule: FilterRule,
) -> tuple[set[str], list[str]]:
    if rule.rule_type == "activity_contains":
        return _eval_activity_contains(ctx, rule.params)
    if rule.rule_type == "activity_exclude":
        return _eval_activity_exclude(ctx, rule.params)
    if rule.rule_type == "endpoints":
        return _eval_endpoints(ctx, rule.params)
    if rule.rule_type == "follower":
        return _eval_follower(ctx, rule.params)
    if rule.rule_type == "rework":
        return _eval_rework(ctx, rule.params)
    if rule.rule_type == "duration":
        return _eval_duration(ctx, rule.params)
    if rule.rule_type == "case_attribute_numeric":
        return _eval_case_attribute_numeric(ctx, rule.params)
    if rule.rule_type == "time_window":
        return _eval_time_window(ctx, rule.params)
    if rule.rule_type == "variant_top_k":
        return _eval_variant_top_k(ctx, rule.params)
    raise ValueError(f"Unsupported filter rule_type: {rule.rule_type}")


def _normalized_value_set(values: Sequence[Any]) -> set[str]:
    return {str(v).strip().lower() for v in values if v is not None and str(v).strip() != ""}


def _eval_case_attribute_numeric(
    ctx: LogContext,
    params: dict[str, Any],
) -> tuple[set[str], list[str]]:
    attribute = str(params.get("attribute", "")).strip()
    min_val = params.get("min_value")
    max_val = params.get("max_value")
    df = ctx.events_df

    if not attribute:
        return set(ctx.case_summary_df["case_id"].astype(str)), []
    if attribute not in df.columns:
        return set(), [f"Attribute filter skipped/empty: column '{attribute}' not found in event log."]

    numeric_series = pd.to_numeric(df[attribute], errors="coerce")
    # Take first non-null numeric value per case (standard case-attribute semantics)
    valid_rows = pd.DataFrame(
        {
            "case_id": df[CASE_ID_COL].astype(str),
            "_num": numeric_series,
        }
    ).dropna(subset=["_num"])
    if valid_rows.empty:
        return set(), [f"Column '{attribute}' contains no numeric values."]

    per_case = valid_rows.groupby("case_id", sort=False)["_num"].first()
    mask = pd.Series(True, index=per_case.index)
    if min_val is not None:
        mask &= per_case >= float(min_val)
    if max_val is not None:
        mask &= per_case <= float(max_val)
    return set(per_case.index[mask].astype(str)), []


def _parse_bound_timestamp(raw_val: Any, *, tz_mode: str, is_end: bool) -> pd.Timestamp | None:
    if raw_val is None:
        return None
    s = str(raw_val).strip()
    if not s:
        return None
    ts = pd.Timestamp(s)
    # If date-only (e.g., "2011-11-30") and used as inclusive upper bound, extend to end of day
    if is_end and len(s) <= 10 and "T" not in s and " " not in s:
        ts = ts + pd.Timedelta(hours=23, minutes=59, seconds=59, microseconds=999999)
    if tz_mode == "utc":
        if ts.tzinfo is None:
            ts = ts.tz_localize("UTC")
        else:
            ts = ts.tz_convert("UTC")
    else:
        if ts.tzinfo is not None:
            ts = ts.tz_localize(None)
    return ts


def _eval_time_window(
    ctx: LogContext,
    params: dict[str, Any],
) -> tuple[set[str], list[str]]:
    scope = str(params.get("scope", "case_start")).strip().lower()
    tz_mode = str(params.get("timezone_mode", "original")).strip().lower()
    df = ctx.events_df
    warnings: list[str] = []

    if tz_mode == "original" and LOCAL_TIMESTAMP_COL in df.columns:
        ts_series = df[LOCAL_TIMESTAMP_COL]
    else:
        if tz_mode == "original":
            warnings.append("Original timezone column unavailable; falling back to UTC timestamps.")
            tz_mode = "utc"
        ts_series = df[TIMESTAMP_COL]

    start_bound = _parse_bound_timestamp(params.get("start_time"), tz_mode=tz_mode, is_end=False)
    end_bound = _parse_bound_timestamp(params.get("end_time"), tz_mode=tz_mode, is_end=True)

    if scope == "has_event_after":
        if start_bound is None:
            return set(ctx.case_summary_df["case_id"].astype(str)), warnings
        matched = df.loc[ts_series > start_bound, CASE_ID_COL].astype(str).unique()
        return set(matched), warnings

    if scope == "has_event_before":
        if end_bound is None:
            return set(ctx.case_summary_df["case_id"].astype(str)), warnings
        matched = df.loc[ts_series < end_bound, CASE_ID_COL].astype(str).unique()
        return set(matched), warnings

    if scope == "any_event":
        mask = pd.Series(True, index=df.index)
        if start_bound is not None:
            mask &= ts_series >= start_bound
        if end_bound is not None:
            mask &= ts_series <= end_bound
        matched = df.loc[mask, CASE_ID_COL].astype(str).unique()
        return set(matched), warnings

    if scope == "case_end":
        edge_rows = df.groupby(CASE_ID_COL, sort=False).tail(1)
    else:
        # Default: case_start (first event timestamp per case)
        edge_rows = df.groupby(CASE_ID_COL, sort=False).head(1)

    edge_ts = ts_series.loc[edge_rows.index]
    mask = pd.Series(True, index=edge_rows.index)
    if start_bound is not None:
        mask &= edge_ts >= start_bound
    if end_bound is not None:
        mask &= edge_ts <= end_bound
    matched = edge_rows.loc[mask, CASE_ID_COL].astype(str).unique()
    return set(matched), warnings


def _eval_variant_top_k(
    ctx: LogContext,
    params: dict[str, Any],
) -> tuple[set[str], list[str]]:
    top_k = max(1, int(params.get("top_k", 5)))
    df = ctx.events_df
    if df.empty:
        return set(), []

    variants_df = compute_process_variants(df)
    top_variants = set(variants_df.head(top_k)["variant"].astype(str).tolist())
    if not top_variants:
        return set(), []

    case_variants = (
        df.groupby(CASE_ID_COL, sort=False)[ACTIVITY_COL]
        .agg(lambda s: " -> ".join(s.astype(str)))
    )
    matched = case_variants[case_variants.isin(top_variants)].index.astype(str)
    return set(matched), []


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
