"""Shared pytest fixtures and synthetic event-log factories."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
import pm4py
import pytest

from bpic17_analyzer.core.constants import (
    ACTIVITY_COL,
    CASE_ID_COL,
    LIFECYCLE_COL,
    RESOURCE_COL,
    TIMESTAMP_COL,
)
from bpic17_analyzer.core.loader import build_log_context_from_dataframe
from bpic17_analyzer.core.models import LogContext


def make_events_df(
    rows: list[dict[str, Any]],
    *,
    include_lifecycle: bool = True,
    include_resource: bool = True,
) -> pd.DataFrame:
    """Build a synthetic event-log DataFrame from compact event dictionaries.

    Supported row keys:
    - ``case_id`` (or ``case:concept:name``)
    - ``activity`` (or ``concept:name``)
    - ``timestamp`` (or ``time:timestamp``)
    - ``lifecycle`` (or ``lifecycle:transition``), optional
    - ``resource`` (or ``org:resource``), optional
    """
    records: list[dict[str, Any]] = []
    for row in rows:
        record: dict[str, Any] = {
            CASE_ID_COL: row.get(CASE_ID_COL, row.get("case_id")),
            ACTIVITY_COL: row.get(ACTIVITY_COL, row.get("activity")),
            TIMESTAMP_COL: row.get(TIMESTAMP_COL, row.get("timestamp")),
        }
        if include_lifecycle:
            record[LIFECYCLE_COL] = row.get(LIFECYCLE_COL, row.get("lifecycle", "complete"))
        if include_resource:
            record[RESOURCE_COL] = row.get(RESOURCE_COL, row.get("resource", "User_1"))
        records.append(record)

    df = pd.DataFrame(records)
    if TIMESTAMP_COL in df.columns and not df.empty:
        df[TIMESTAMP_COL] = pd.to_datetime(df[TIMESTAMP_COL], utc=True, format="mixed")
    return df


def make_log_context(
    rows: list[dict[str, Any]],
    *,
    include_lifecycle: bool = True,
    include_resource: bool = True,
    file_path: Path | str = Path("synthetic.xes"),
) -> LogContext:
    """Build a LogContext directly from synthetic event dictionaries."""
    df = make_events_df(
        rows,
        include_lifecycle=include_lifecycle,
        include_resource=include_resource,
    )
    return build_log_context_from_dataframe(df, file_path=file_path)


def write_synthetic_xes(df: pd.DataFrame, output_path: Path) -> Path:
    """Write a synthetic DataFrame to a .xes (or .xes.gz) file via PM4Py."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pm4py.write_xes(df, str(output_path))
    return output_path


@pytest.fixture
def basic_xes_file(tmp_path: Path) -> Path:
    """Create a small valid .xes file on disk for roundtrip loader tests."""
    df = make_events_df(
        [
            {
                "case_id": "C1",
                "activity": "A_Create Application",
                "timestamp": "2024-01-01T10:00:00Z",
                "lifecycle": "complete",
                "resource": "User_1",
            },
            {
                "case_id": "C1",
                "activity": "O_Accepted",
                "timestamp": "2024-01-03T10:00:00Z",
                "lifecycle": "complete",
                "resource": "User_2",
            },
            {
                "case_id": "C2",
                "activity": "A_Create Application",
                "timestamp": "2024-01-02T00:00:00Z",
                "lifecycle": "complete",
                "resource": "User_1",
            },
            {
                "case_id": "C2",
                "activity": "O_Cancelled",
                "timestamp": "2024-01-03T00:00:00Z",
                "lifecycle": "complete",
                "resource": "User_1",
            },
        ]
    )
    return write_synthetic_xes(df, tmp_path / "basic.xes")
