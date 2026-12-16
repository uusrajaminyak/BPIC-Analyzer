"""Unit tests for Case Explorer (O(1) trace lookup + evidence tagging) and CSV Exporter."""

from __future__ import annotations

import codecs
from pathlib import Path

import pandas as pd
import pytest

from bpic17_analyzer.core.analyzers.ex11_7 import analyze_exercise_11_7
from bpic17_analyzer.core.analyzers.ex11_15 import analyze_exercise_11_15
from bpic17_analyzer.core.analyzers.ex11_22 import analyze_exercise_11_22
from bpic17_analyzer.core.explorer import (
    build_trace_display_df,
    get_case_metadata,
    get_case_trace,
)
from bpic17_analyzer.core.exporter import export_cases_csv, export_summary_csv
from tests.conftest import make_log_context


def test_explorer_trace_lookup_and_evidence_tagging() -> None:
    ctx = make_log_context(
        [
            {"case_id": "C1", "activity": "A_Create Application", "timestamp": "2024-01-01T01:00:00Z"},
            {"case_id": "C1", "activity": "O_Cancelled", "timestamp": "2024-01-01T02:00:00Z"},
            {"case_id": "C1", "activity": "O_Create Offer", "timestamp": "2024-01-01T03:00:00Z"},
            {"case_id": "C1", "activity": "O_Accepted", "timestamp": "2024-01-01T04:00:00Z"},
            {"case_id": "C2", "activity": "A_Create Application", "timestamp": "2024-01-02T01:00:00Z"},
        ]
    )

    res_22 = analyze_exercise_11_22(ctx)
    evidence_orders = res_22.evidence_map["C1"]

    trace_df = get_case_trace(ctx, "C1", evidence_orders=evidence_orders)
    assert len(trace_df) == 4
    assert trace_df["event_index"].tolist() == [1, 2, 3, 4]
    assert trace_df["is_evidence"].tolist() == [False, True, False, True]

    # Without evidence orders, all flags should be False
    plain_trace = get_case_trace(ctx, "C1")
    assert plain_trace["is_evidence"].tolist() == [False, False, False, False]

    meta = get_case_metadata(ctx, "C1")
    assert meta["case_id"] == "C1"
    assert meta["event_count"] == 4
    assert meta["end_activity"] == "O_Accepted"
    assert meta["duration_seconds"] == pytest.approx(10800.0)

    display_df = build_trace_display_df(ctx, "C1", evidence_orders=evidence_orders)
    assert display_df["evidence"].tolist() == ["", "EVIDENCE", "", "EVIDENCE"]

    with pytest.raises(KeyError, match="UNKNOWN_CASE"):
        get_case_trace(ctx, "UNKNOWN_CASE")


def test_explorer_display_handles_missing_optional_columns() -> None:
    ctx = make_log_context(
        [{"case_id": "C1", "activity": "A_Start", "timestamp": "2024-01-01T00:00:00Z"}],
        include_lifecycle=False,
        include_resource=False,
    )
    display_df = build_trace_display_df(ctx, "C1")
    assert display_df["lifecycle"].tolist() == ["-"]
    assert display_df["resource"].tolist() == ["-"]


def test_exporter_writes_utf8_bom_summary_and_cases_csv(tmp_path: Path) -> None:
    ctx = make_log_context(
        [
            {"case_id": "C1", "activity": "O_Cancelled", "timestamp": "2024-01-01T00:00:00Z"},
            {"case_id": "C1", "activity": "O_Accepted", "timestamp": "2024-01-03T00:00:00Z"},
            {"case_id": "C2", "activity": "O_Refused", "timestamp": "2024-01-01T00:00:00Z"},
        ]
    )
    res_11_7 = analyze_exercise_11_7(ctx)
    res_11_15 = analyze_exercise_11_15(ctx)
    res_11_22 = analyze_exercise_11_22(ctx)

    all_results = [
        res_11_7["11.7_A"],
        res_11_7["11.7_B"],
        res_11_7["11.7_C"],
        res_11_7["11.7_D"],
        res_11_7["11.7_E"],
        res_11_15,
        res_11_22,
    ]

    summary_path = export_summary_csv(all_results, tmp_path / "nested" / "summary.csv")
    assert summary_path.exists()
    assert summary_path.read_bytes().startswith(codecs.BOM_UTF8)

    summary_df = pd.read_csv(summary_path, encoding="utf-8-sig")
    assert len(summary_df) == 7
    assert summary_df["exercise_code"].tolist() == [
        "11.7_A",
        "11.7_B",
        "11.7_C",
        "11.7_D",
        "11.7_E",
        "11.15",
        "11.22",
    ]
    row_22 = summary_df[summary_df["exercise_code"] == "11.22"].iloc[0]
    assert int(row_22["matched_case_count"]) == 1
    assert int(row_22["total_cases_denominator"]) == 2
    assert row_22["percentage"] == pytest.approx(50.0)

    # Export matched cases for non-empty result
    cases_path = export_cases_csv(res_11_22, tmp_path / "cases_11_22.csv")
    assert cases_path.exists()
    assert cases_path.read_bytes().startswith(codecs.BOM_UTF8)
    cases_df = pd.read_csv(cases_path, encoding="utf-8-sig")
    assert cases_df["case_id"].tolist() == ["C1"]

    # Export empty matched_cases_df (0 matches) should still write valid header CSV
    empty_cases_path = export_cases_csv(res_11_15, tmp_path / "cases_11_15.csv")
    assert empty_cases_path.exists()
    empty_df = pd.read_csv(empty_cases_path, encoding="utf-8-sig")
    assert empty_df.empty
    assert list(empty_df.columns) == [
        "case_id",
        "complete_count",
        "duration_days",
        "completed_timestamps_summary",
    ]


def test_exporter_writes_valid_xes_sublog_roundtrip(tmp_path: Path) -> None:
    from bpic17_analyzer.core.constants import INTERNAL_COLUMNS
    from bpic17_analyzer.core.exporter import export_log_xes
    from bpic17_analyzer.core.loader import load_xes_log

    ctx = make_log_context(
        [
            {"case_id": "C1", "activity": "A_SUBMITTED", "timestamp": "2024-01-01T00:00:00Z"},
            {"case_id": "C1", "activity": "A_APPROVED", "timestamp": "2024-01-02T00:00:00Z"},
        ]
    )
    out_xes = export_log_xes(ctx, tmp_path / "BPIC2012_A.xes")
    assert out_xes.exists()

    reloaded = load_xes_log(out_xes)
    assert len(reloaded.case_summary_df) == 1
    assert len(reloaded.events_df) == 2
    for internal_col in INTERNAL_COLUMNS:
        assert internal_col not in reloaded.validation.available_columns
