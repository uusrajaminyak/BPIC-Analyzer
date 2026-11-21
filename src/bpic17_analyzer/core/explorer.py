"""Case Explorer (F07): O(1) trace slice lookup and evidence event tagging."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import numpy as np
import pandas as pd

from bpic17_analyzer.core.constants import (
    ACTIVITY_COL,
    LIFECYCLE_COL,
    ORIGINAL_ORDER_COL,
    RESOURCE_COL,
    TIMESTAMP_COL,
)
from bpic17_analyzer.core.models import LogContext


def get_case_trace(
    log_ctx: LogContext,
    case_id: str,
    evidence_orders: Iterable[int] | None = None,
) -> pd.DataFrame:
    """Return the canonical chronological trace for case_id using O(1) slice lookup.

    Adds 1-based ``event_index`` and boolean ``is_evidence`` columns based on
    membership of ``_original_order`` in ``evidence_orders``.
    """
    if case_id not in log_ctx.case_row_slices:
        raise KeyError(f"Case ID not found in active event log: {case_id}")

    start, end = log_ctx.case_row_slices[case_id]
    trace_df = log_ctx.events_df.iloc[start:end].copy().reset_index(drop=True)
    trace_df["event_index"] = np.arange(1, len(trace_df) + 1, dtype=np.int64)

    evidence_set = {int(order) for order in evidence_orders} if evidence_orders else set()
    if evidence_set:
        trace_df["is_evidence"] = trace_df[ORIGINAL_ORDER_COL].astype(int).isin(evidence_set)
    else:
        trace_df["is_evidence"] = False

    return trace_df


def get_case_metadata(log_ctx: LogContext, case_id: str) -> dict[str, Any]:
    """Return pre-computed summary metadata for a single case_id."""
    if case_id not in log_ctx.case_row_slices:
        raise KeyError(f"Case ID not found in active event log: {case_id}")

    row = log_ctx.case_summary_df.loc[
        log_ctx.case_summary_df["case_id"] == case_id
    ].iloc[0]
    return {
        "case_id": str(row["case_id"]),
        "event_count": int(row["event_count"]),
        "start_time": row["start_time"],
        "end_time": row["end_time"],
        "duration_seconds": float(row["duration_seconds"]),
        "duration_days": float(row["duration_days"]),
        "end_activity": str(row["end_activity"]),
        "end_event_order": int(row["end_event_order"]),
    }


def build_trace_display_df(
    log_ctx: LogContext,
    case_id: str,
    evidence_orders: Iterable[int] | None = None,
) -> pd.DataFrame:
    """Build a presentation-ready trace DataFrame with consistent columns for UI display."""
    trace_df = get_case_trace(log_ctx, case_id, evidence_orders=evidence_orders)

    lifecycle_series = (
        trace_df[LIFECYCLE_COL].fillna("-").astype(str)
        if LIFECYCLE_COL in trace_df.columns
        else pd.Series(["-"] * len(trace_df), dtype="object")
    )
    resource_series = (
        trace_df[RESOURCE_COL].fillna("-").astype(str)
        if RESOURCE_COL in trace_df.columns
        else pd.Series(["-"] * len(trace_df), dtype="object")
    )

    return pd.DataFrame(
        {
            "event_index": trace_df["event_index"],
            "timestamp_utc": trace_df[TIMESTAMP_COL],
            "activity": trace_df[ACTIVITY_COL],
            "lifecycle": lifecycle_series,
            "resource": resource_series,
            "evidence": trace_df["is_evidence"].map(lambda flag: "EVIDENCE" if flag else ""),
            "is_evidence": trace_df["is_evidence"],
        }
    )
