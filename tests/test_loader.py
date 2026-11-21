"""Unit tests for XES loader, schema validation, canonical sorting, durations, and overview."""

from __future__ import annotations

import ast
import gzip
from pathlib import Path

import pandas as pd
import pytest

from bpic17_analyzer.core.constants import (
    ACTIVITY_COL,
    CASE_ID_COL,
    ORIGINAL_ORDER_COL,
    TIMESTAMP_COL,
)
from bpic17_analyzer.core.loader import (
    EventLogLoadError,
    build_log_context_from_dataframe,
    load_xes_log,
    match_activity_labels,
)
from bpic17_analyzer.core.overview import compute_overview
from tests.conftest import make_events_df, make_log_context, write_synthetic_xes


def test_load_valid_xes_and_xes_gz_roundtrip(basic_xes_file: Path, tmp_path: Path) -> None:
    ctx = load_xes_log(basic_xes_file)
    assert ctx.validation.is_valid is True
    assert ctx.validation.has_lifecycle is True
    assert ctx.validation.has_resource is True
    assert ctx.validation.errors == []
    assert ctx.validation.warnings == []
    assert len(ctx.events_df) == 4
    assert len(ctx.case_summary_df) == 2
    assert set(ctx.case_row_slices.keys()) == {"C1", "C2"}

    # Verify .xes.gz support
    gz_path = tmp_path / "basic.xes.gz"
    with basic_xes_file.open("rb") as src, gzip.open(gz_path, "wb") as dst:
        dst.write(src.read())

    ctx_gz = load_xes_log(gz_path)
    assert ctx_gz.validation.is_valid is True
    assert len(ctx_gz.events_df) == 4
    assert len(ctx_gz.case_summary_df) == 2


def test_t11_canonical_sort_preserves_original_order_on_identical_timestamps() -> None:
    """T11: Identical timestamps within a case must follow _original_order deterministically."""
    df = make_events_df(
        [
            {"case_id": "C2", "activity": "X_Start", "timestamp": "2024-05-01T12:00:00Z"},
            {"case_id": "C1", "activity": "A_First", "timestamp": "2024-05-01T12:00:00Z"},
            {"case_id": "C1", "activity": "O_Cancelled", "timestamp": "2024-05-01T12:00:00Z"},
            {"case_id": "C2", "activity": "X_End", "timestamp": "2024-05-01T12:00:00Z"},
            {"case_id": "C1", "activity": "O_Accepted", "timestamp": "2024-05-01T12:00:00Z"},
        ]
    )
    ctx = build_log_context_from_dataframe(df)

    c1_start, c1_end = ctx.case_row_slices["C1"]
    c1_slice = ctx.events_df.iloc[c1_start:c1_end]
    assert c1_slice[ACTIVITY_COL].tolist() == ["A_First", "O_Cancelled", "O_Accepted"]
    assert c1_slice[ORIGINAL_ORDER_COL].tolist() == [1, 2, 4]

    c1_summary = ctx.case_summary_df.loc[ctx.case_summary_df["case_id"] == "C1"].iloc[0]
    assert c1_summary["end_activity"] == "O_Accepted"
    assert int(c1_summary["end_event_order"]) == 4


def test_t12_missing_optional_columns_emit_warnings_without_failing(tmp_path: Path) -> None:
    """T12: Logs missing lifecycle:transition or org:resource import cleanly with warnings."""
    df_no_lc = make_events_df(
        [{"case_id": "C1", "activity": "W_Assess potential fraud", "timestamp": "2024-01-01T00:00:00Z"}],
        include_lifecycle=False,
        include_resource=True,
    )
    ctx_no_lc = build_log_context_from_dataframe(df_no_lc)
    assert ctx_no_lc.validation.is_valid is True
    assert ctx_no_lc.validation.has_lifecycle is False
    assert ctx_no_lc.validation.has_resource is True
    assert any("lifecycle:transition" in w for w in ctx_no_lc.validation.warnings)

    df_no_res = make_events_df(
        [{"case_id": "C1", "activity": "W_Assess potential fraud", "timestamp": "2024-01-01T00:00:00Z"}],
        include_lifecycle=True,
        include_resource=False,
    )
    ctx_no_res = build_log_context_from_dataframe(df_no_res)
    assert ctx_no_res.validation.is_valid is True
    assert ctx_no_res.validation.has_lifecycle is True
    assert ctx_no_res.validation.has_resource is False
    assert any("org:resource" in w for w in ctx_no_res.validation.warnings)

    # Also test real XES file without optional columns
    xes_no_opt = write_synthetic_xes(
        make_events_df(
            [{"case_id": "C1", "activity": "A_Start", "timestamp": "2024-01-01T00:00:00Z"}],
            include_lifecycle=False,
            include_resource=False,
        ),
        tmp_path / "no_optional.xes",
    )
    ctx_xes = load_xes_log(xes_no_opt)
    assert ctx_xes.validation.is_valid is True
    assert ctx_xes.validation.has_lifecycle is False
    assert ctx_xes.validation.has_resource is False
    assert len(ctx_xes.validation.warnings) == 2


def test_t13_invalid_or_missing_required_columns_rejected_safely(tmp_path: Path) -> None:
    """T13: Corrupted XES, missing files, unsupported types, and missing required columns fail cleanly."""
    # 1. Missing file
    with pytest.raises(EventLogLoadError, match="not found"):
        load_xes_log(tmp_path / "does_not_exist.xes")

    # 2. Unsupported extension
    bad_ext = tmp_path / "events.csv"
    bad_ext.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(EventLogLoadError, match="Unsupported file format"):
        load_xes_log(bad_ext)

    # 3. Corrupted XML XES
    corrupt_xes = tmp_path / "corrupt.xes"
    corrupt_xes.write_text("<log><trace><broken_unclosed", encoding="utf-8")
    with pytest.raises(EventLogLoadError, match="Failed to parse XES"):
        load_xes_log(corrupt_xes)

    # 4. Valid XML XES missing required time:timestamp
    no_ts_xes = tmp_path / "missing_timestamp.xes"
    no_ts_xes.write_text(
        '<?xml version="1.0" encoding="UTF-8" ?>\n'
        '<log xes.version="1.0" xmlns="http://www.xes-standard.org/">\n'
        "  <trace>\n"
        '    <string key="concept:name" value="C1"/>\n'
        "    <event>\n"
        '      <string key="concept:name" value="A_Start"/>\n'
        "    </event>\n"
        "  </trace>\n"
        "</log>\n",
        encoding="utf-8",
    )
    with pytest.raises(EventLogLoadError, match=TIMESTAMP_COL) as exc_info:
        load_xes_log(no_ts_xes)
    assert exc_info.value.validation is not None
    assert exc_info.value.validation.is_valid is False

    # 5. Empty DataFrame
    empty_df = pd.DataFrame(columns=[CASE_ID_COL, ACTIVITY_COL, TIMESTAMP_COL])
    with pytest.raises(EventLogLoadError, match="0 events"):
        build_log_context_from_dataframe(empty_df)

    # 6. Null timestamp
    bad_ts_df = pd.DataFrame(
        {
            CASE_ID_COL: ["C1"],
            ACTIVITY_COL: ["A_Start"],
            TIMESTAMP_COL: [None],
        }
    )
    with pytest.raises(EventLogLoadError, match="time:timestamp"):
        build_log_context_from_dataframe(bad_ts_df)


def test_activity_trimming_and_case_insensitive_exact_match() -> None:
    ctx = make_log_context(
        [
            {
                "case_id": " C1 ",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T00:00:00Z",
            },
            {
                "case_id": "C1",
                "activity": "W_Shortened completion ",
                "timestamp": "2024-01-01T01:00:00Z",
            },
            {
                "case_id": "C1",
                "activity": "O_Accepted",
                "timestamp": "2024-01-01T02:00:00Z",
            },
        ]
    )
    assert ctx.events_df[CASE_ID_COL].unique().tolist() == ["C1"]
    assert "W_Shortened completion" in ctx.events_df[ACTIVITY_COL].tolist()

    assert match_activity_labels(ctx.events_df, "W_Assess Potential Fraud") == [
        "W_Assess potential fraud"
    ]
    assert match_activity_labels(ctx.events_df, "O_Accept") == []


def test_dst_safe_utc_duration_and_overview_metrics() -> None:
    # Europe/Amsterdam springs forward on 2024-03-31 02:00 (+01:00 -> +02:00)
    # 2024-03-31 00:30+01:00 (23:30Z prev day) to 2024-03-31 03:30+02:00 (01:30Z) is 2 hours, not 3!
    ctx = make_log_context(
        [
            {
                "case_id": "C_DST",
                "activity": "A_Start",
                "timestamp": "2024-03-31T00:30:00+01:00",
            },
            {
                "case_id": "C_DST",
                "activity": "A_End",
                "timestamp": "2024-03-31T03:30:00+02:00",
            },
            {
                "case_id": "C_SINGLE",
                "activity": "A_Only",
                "timestamp": "2024-04-01T12:00:00Z",
            },
        ]
    )
    summary = ctx.case_summary_df.set_index("case_id")
    assert summary.loc["C_DST", "duration_seconds"] == pytest.approx(7200.0)
    assert summary.loc["C_DST", "duration_days"] == pytest.approx(7200.0 / 86400.0)
    assert summary.loc["C_SINGLE", "duration_days"] == pytest.approx(0.0)

    overview = compute_overview(ctx)
    assert overview.total_cases == 2
    assert overview.total_events == 3
    expected_mean = ((7200.0 / 86400.0) + 0.0) / 2.0
    assert overview.mean_cycle_time_days == pytest.approx(expected_mean)
    assert overview.median_cycle_time_days == pytest.approx(expected_mean)
    assert overview.activity_frequency_df["event_count"].sum() == 3
    assert overview.activity_frequency_df["percentage_of_events"].sum() == pytest.approx(100.0)


def test_core_layer_has_zero_pyside6_imports() -> None:
    core_dir = Path(__file__).resolve().parent.parent / "src" / "bpic17_analyzer" / "core"
    for py_file in core_dir.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("PySide6"), (
                        f"Forbidden PySide6 import in {py_file}: {alias.name}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("PySide6"), (
                    f"Forbidden PySide6 import in {py_file}: {node.module}"
                )
