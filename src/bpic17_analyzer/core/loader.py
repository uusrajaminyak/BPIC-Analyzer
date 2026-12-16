"""XES loading, schema validation, canonical deterministic sorting, and slice indexing."""

from __future__ import annotations

import gzip
import re
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd
import pm4py

from bpic17_analyzer.core.constants import (
    ACTIVITY_COL,
    CASE_ID_COL,
    LIFECYCLE_COL,
    LOCAL_TIMESTAMP_COL,
    ORIGINAL_ORDER_COL,
    REQUIRED_COLUMNS,
    RESOURCE_COL,
    SUPPORTED_EXTENSIONS,
    TIMESTAMP_COL,
    TZ_OFFSET_COL,
)
from bpic17_analyzer.core.durations import compute_case_summary
from bpic17_analyzer.core.models import LogContext, LogValidationReport

_RAW_XES_TS_PATTERN_KV = re.compile(
    rb"<date\b[^>]*\bkey=[\"']time:timestamp[\"'][^>]*\bvalue=[\"']([^\"']+)[\"']"
)
_RAW_XES_TS_PATTERN_VK = re.compile(
    rb"<date\b[^>]*\bvalue=[\"']([^\"']+)[\"'][^>]*\bkey=[\"']time:timestamp[\"']"
)
_ISO_OFFSET_SUFFIX_RE = re.compile(r"(Z|[+-]\d{2}:?\d{2})$", re.IGNORECASE)


class EventLogLoadError(Exception):
    """Raised when an event log file cannot be read or fails core schema validation."""

    def __init__(self, message: str, validation: LogValidationReport | None = None) -> None:
        super().__init__(message)
        self.validation = validation


def is_supported_xes_path(file_path: Path) -> bool:
    """Return True if file_path has a supported .xes or .xes.gz suffix."""
    lower_name = file_path.name.lower()
    return any(lower_name.endswith(ext) for ext in SUPPORTED_EXTENSIONS)


def load_xes_log(file_path: Path | str) -> LogContext:
    """Load a .xes or .xes.gz file via PM4Py, validate schema, sort canonically, and index."""
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        report = LogValidationReport(
            file_path=path,
            is_valid=False,
            has_lifecycle=False,
            has_resource=False,
            available_columns=[],
            errors=[f"Event log file not found: {path}"],
        )
        raise EventLogLoadError(report.errors[0], validation=report)

    if not is_supported_xes_path(path):
        report = LogValidationReport(
            file_path=path,
            is_valid=False,
            has_lifecycle=False,
            has_resource=False,
            available_columns=[],
            errors=[
                f"Unsupported file format '{path.name}'. Expected .xes or .xes.gz."
            ],
        )
        raise EventLogLoadError(report.errors[0], validation=report)

    try:
        raw_obj = pm4py.read_xes(str(path))
        if isinstance(raw_obj, pd.DataFrame):
            raw_df = raw_obj
        else:
            raw_df = pm4py.convert_to_dataframe(raw_obj)
    except Exception as exc:
        report = LogValidationReport(
            file_path=path,
            is_valid=False,
            has_lifecycle=False,
            has_resource=False,
            available_columns=[],
            errors=[f"Failed to parse XES file '{path.name}': {exc}"],
        )
        raise EventLogLoadError(report.errors[0], validation=report) from exc

    raw_timestamps = _extract_raw_xes_timestamps(path)
    return build_log_context_from_dataframe(
        raw_df,
        file_path=path,
        raw_timestamps=raw_timestamps,
    )


def build_log_context_from_dataframe(
    raw_df: pd.DataFrame,
    file_path: Path | str = Path("<memory>"),
    *,
    raw_timestamps: Sequence[str] | None = None,
) -> LogContext:
    """Validate an event DataFrame, sort canonically, and build a read-only LogContext."""
    path = Path(file_path)
    if raw_df is None or len(raw_df) == 0:
        cols = list(raw_df.columns) if raw_df is not None else []
        report = LogValidationReport(
            file_path=path,
            is_valid=False,
            has_lifecycle=LIFECYCLE_COL in cols,
            has_resource=RESOURCE_COL in cols,
            available_columns=[str(c) for c in cols],
            errors=["The imported event log contains 0 events."],
        )
        raise EventLogLoadError(report.errors[0], validation=report)

    available_columns = [str(c) for c in raw_df.columns]
    has_lifecycle = LIFECYCLE_COL in raw_df.columns
    has_resource = RESOURCE_COL in raw_df.columns

    missing_required = [col for col in REQUIRED_COLUMNS if col not in raw_df.columns]
    if missing_required:
        err_msg = (
            "Missing required XES column(s): " + ", ".join(missing_required)
        )
        report = LogValidationReport(
            file_path=path,
            is_valid=False,
            has_lifecycle=has_lifecycle,
            has_resource=has_resource,
            available_columns=available_columns,
            errors=[err_msg],
        )
        raise EventLogLoadError(err_msg, validation=report)

    warnings: list[str] = []
    if not has_lifecycle:
        warnings.append(
            "Optional column 'lifecycle:transition' is missing; complete-only filtering "
            "in Exercises 11.15 and 11.18 cannot be verified."
        )
    if not has_resource:
        warnings.append(
            "Optional column 'org:resource' is missing; same-resource verification "
            "in Exercise 11.18 cannot be performed."
        )

    df = raw_df.copy()

    # Validate non-null and non-empty case IDs and activity names
    if df[CASE_ID_COL].isna().any():
        err_msg = f"Column '{CASE_ID_COL}' contains missing (null) values."
        report = LogValidationReport(
            file_path=path,
            is_valid=False,
            has_lifecycle=has_lifecycle,
            has_resource=has_resource,
            available_columns=available_columns,
            warnings=warnings,
            errors=[err_msg],
        )
        raise EventLogLoadError(err_msg, validation=report)

    if df[ACTIVITY_COL].isna().any():
        err_msg = f"Column '{ACTIVITY_COL}' contains missing (null) values."
        report = LogValidationReport(
            file_path=path,
            is_valid=False,
            has_lifecycle=has_lifecycle,
            has_resource=has_resource,
            available_columns=available_columns,
            warnings=warnings,
            errors=[err_msg],
        )
        raise EventLogLoadError(err_msg, validation=report)

    df[CASE_ID_COL] = df[CASE_ID_COL].astype(str).str.strip()
    df[ACTIVITY_COL] = df[ACTIVITY_COL].astype(str).str.strip()

    if (df[CASE_ID_COL] == "").any():
        err_msg = f"Column '{CASE_ID_COL}' contains empty case identifiers."
        report = LogValidationReport(
            file_path=path,
            is_valid=False,
            has_lifecycle=has_lifecycle,
            has_resource=has_resource,
            available_columns=available_columns,
            warnings=warnings,
            errors=[err_msg],
        )
        raise EventLogLoadError(err_msg, validation=report)

    if (df[ACTIVITY_COL] == "").any():
        err_msg = f"Column '{ACTIVITY_COL}' contains empty activity labels."
        report = LogValidationReport(
            file_path=path,
            is_valid=False,
            has_lifecycle=has_lifecycle,
            has_resource=has_resource,
            available_columns=available_columns,
            warnings=warnings,
            errors=[err_msg],
        )
        raise EventLogLoadError(err_msg, validation=report)

    # Normalize timestamps to UTC for DST-safe duration calculation
    try:
        parsed_ts = pd.to_datetime(df[TIMESTAMP_COL], utc=True, format="mixed")
    except Exception as exc:
        err_msg = f"Failed to parse '{TIMESTAMP_COL}' as UTC timestamps: {exc}"
        report = LogValidationReport(
            file_path=path,
            is_valid=False,
            has_lifecycle=has_lifecycle,
            has_resource=has_resource,
            available_columns=available_columns,
            warnings=warnings,
            errors=[err_msg],
        )
        raise EventLogLoadError(err_msg, validation=report) from exc

    if parsed_ts.isna().any():
        err_msg = f"Column '{TIMESTAMP_COL}' contains missing or unparseable timestamps."
        report = LogValidationReport(
            file_path=path,
            is_valid=False,
            has_lifecycle=has_lifecycle,
            has_resource=has_resource,
            available_columns=available_columns,
            warnings=warnings,
            errors=[err_msg],
        )
        raise EventLogLoadError(err_msg, validation=report)

    df[TIMESTAMP_COL] = parsed_ts

    # Preserve original wall-clock local timestamp & timezone offset alongside UTC timestamp
    local_ts, tz_offsets = _derive_original_local_timestamps(
        raw_series=raw_df[TIMESTAMP_COL],
        parsed_utc=parsed_ts,
        raw_timestamps=raw_timestamps,
    )
    df[LOCAL_TIMESTAMP_COL] = local_ts
    df[TZ_OFFSET_COL] = tz_offsets

    # Preserve physical XES appearance order before canonical deterministic sorting
    df[ORIGINAL_ORDER_COL] = np.arange(len(df), dtype=np.int64)

    events_df = df.sort_values(
        by=[CASE_ID_COL, TIMESTAMP_COL, ORIGINAL_ORDER_COL],
        kind="mergesort",
    ).reset_index(drop=True)

    case_row_slices = _build_case_row_slices(events_df)
    case_summary_df = compute_case_summary(events_df)

    report = LogValidationReport(
        file_path=path,
        is_valid=True,
        has_lifecycle=has_lifecycle,
        has_resource=has_resource,
        available_columns=available_columns,
        warnings=warnings,
        errors=[],
    )

    return LogContext(
        file_path=path,
        events_df=events_df,
        case_summary_df=case_summary_df,
        case_row_slices=case_row_slices,
        validation=report,
    )


def match_activity_labels(events_df: pd.DataFrame, target_activity: str) -> list[str]:
    """Return exact unique activity labels matching target_activity case-insensitively (trimmed)."""
    target_norm = target_activity.strip().lower()
    unique_acts = events_df[ACTIVITY_COL].dropna().astype(str).unique()
    return [act for act in unique_acts if act.strip().lower() == target_norm]


def _build_case_row_slices(events_df: pd.DataFrame) -> dict[str, tuple[int, int]]:
    """Build contiguous [start, end) row slices per case_id for O(1) trace lookup."""
    if events_df.empty:
        return {}
    case_arr = events_df[CASE_ID_COL].to_numpy()
    n = len(case_arr)
    change_idx = np.flatnonzero(case_arr[1:] != case_arr[:-1]) + 1
    starts = np.concatenate(([0], change_idx))
    ends = np.concatenate((change_idx, [n]))
    return {str(case_arr[s]): (int(s), int(e)) for s, e in zip(starts, ends)}


def _extract_raw_xes_timestamps(path: Path) -> list[str] | None:
    """Fast streaming scan of raw <date key="time:timestamp"> inside <trace> blocks."""
    try:
        if path.name.lower().endswith(".gz"):
            with gzip.open(path, "rb") as fh:
                raw_bytes = fh.read()
        else:
            raw_bytes = path.read_bytes()

        trace_pos = raw_bytes.find(b"<trace")
        if trace_pos < 0:
            return None
        body = raw_bytes[trace_pos:]

        matches = _RAW_XES_TS_PATTERN_KV.findall(body)
        if not matches:
            matches = _RAW_XES_TS_PATTERN_VK.findall(body)
        if not matches:
            return None
        return [m.decode("utf-8", errors="ignore") for m in matches]
    except Exception:
        return None


def _split_iso_local_and_offset(ts_strings: Sequence[str]) -> tuple[list[str], list[str]]:
    local_parts: list[str] = []
    offsets: list[str] = []
    for raw in ts_strings:
        s = str(raw).strip()
        m = _ISO_OFFSET_SUFFIX_RE.search(s)
        if m:
            off = m.group(1).upper()
            offsets.append("+00:00" if off == "Z" else off)
            local_parts.append(s[: m.start()])
        else:
            offsets.append("+00:00")
            local_parts.append(s)
    return local_parts, offsets


def _derive_original_local_timestamps(
    *,
    raw_series: pd.Series,
    parsed_utc: pd.Series,
    raw_timestamps: Sequence[str] | None,
) -> tuple[pd.Series, pd.Series]:
    """Build timezone-naive original local wall-clock timestamps + offset strings."""
    n = len(parsed_utc)
    if n == 0:
        return (
            pd.Series(dtype="datetime64[ns]", index=parsed_utc.index),
            pd.Series(dtype="object", index=parsed_utc.index),
        )

    # 1. Prefer raw XES ISO strings when exact count and boundary UTC instants match
    if raw_timestamps is not None and len(raw_timestamps) == n:
        try:
            probe_indices = sorted({0, n // 2, n - 1})
            all_match = True
            for idx in probe_indices:
                probe_utc = pd.to_datetime(raw_timestamps[idx], utc=True)
                actual_utc = parsed_utc.iloc[idx]
                if abs((probe_utc - actual_utc).total_seconds()) > 0.01:
                    all_match = False
                    break
            if all_match:
                local_parts, offsets = _split_iso_local_and_offset(raw_timestamps)
                local_dt = pd.to_datetime(local_parts, format="mixed")
                if not local_dt.isna().any():
                    return (
                        pd.Series(local_dt.to_numpy(), index=parsed_utc.index),
                        pd.Series(offsets, index=parsed_utc.index, dtype="object"),
                    )
        except Exception:
            pass

    # 2. If in-memory raw_series is string/object containing ISO offsets, preserve them directly
    if pd.api.types.is_string_dtype(raw_series.dtype) or raw_series.dtype == object:
        try:
            str_vals = raw_series.astype(str).tolist()
            if any(_ISO_OFFSET_SUFFIX_RE.search(v.strip()) for v in str_vals[: min(10, n)]):
                local_parts, offsets = _split_iso_local_and_offset(str_vals)
                local_dt = pd.to_datetime(local_parts, format="mixed")
                if not local_dt.isna().any():
                    return (
                        pd.Series(local_dt.to_numpy(), index=parsed_utc.index),
                        pd.Series(offsets, index=parsed_utc.index, dtype="object"),
                    )
        except Exception:
            pass

    # 3. If raw_series is tz-aware in a specific timezone, drop tz keeping local wall-clock
    raw_tz = getattr(raw_series.dtype, "tz", None)
    if raw_tz is not None:
        try:
            local_dt = raw_series.dt.tz_localize(None)
            offset_label = str(raw_tz)
            return (
                pd.Series(local_dt.to_numpy(), index=parsed_utc.index),
                pd.Series([offset_label] * n, index=parsed_utc.index, dtype="object"),
            )
        except Exception:
            pass

    # 4. Safe fallback: UTC wall-clock
    return (
        parsed_utc.dt.tz_localize(None),
        pd.Series(["+00:00"] * n, index=parsed_utc.index, dtype="object"),
    )
