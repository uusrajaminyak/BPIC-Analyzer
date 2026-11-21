"""Unit tests for cycle time durations and Exercise 11.7 A-E (T01, T02, T03, T11, T14)."""

from __future__ import annotations

import pytest

from bpic17_analyzer.core.analyzers.ex11_7 import (
    analyze_exercise_11_7,
    analyze_exercise_11_7_a,
    analyze_exercise_11_7_b,
    analyze_exercise_11_7_c,
    analyze_exercise_11_7_d,
    analyze_exercise_11_7_e,
)
from tests.conftest import make_log_context


def test_t01_repeated_o_accepted_counts_once_and_preserves_full_trace_duration() -> None:
    """T01: Case with O_Accepted 2x counts as 1 case; cycle time uses full unfiltered trace."""
    ctx = make_log_context(
        [
            {"case_id": "C1", "activity": "A_Create Application", "timestamp": "2024-01-01T00:00:00Z"},
            {"case_id": "C1", "activity": "O_Accepted", "timestamp": "2024-01-02T00:00:00Z"},
            {"case_id": "C1", "activity": "O_Accepted", "timestamp": "2024-01-03T00:00:00Z"},
            {"case_id": "C1", "activity": "A_Pending", "timestamp": "2024-01-06T00:00:00Z"},
            {"case_id": "C2", "activity": "A_Create Application", "timestamp": "2024-01-01T00:00:00Z"},
        ]
    )

    res_a = analyze_exercise_11_7_a(ctx)
    assert res_a.matched_case_count == 2

    res_b = analyze_exercise_11_7_b(ctx)
    assert res_b.metrics["mean_cycle_time_days"] == pytest.approx((5.0 + 0.0) / 2.0)

    res_c = analyze_exercise_11_7_c(ctx)
    assert res_c.matched_case_count == 1
    assert res_c.metrics["mean_cycle_time_days"] == pytest.approx(5.0)
    assert int(res_c.matched_cases_df.iloc[0]["target_occurrences"]) == 2
    assert res_c.evidence_map["C1"] == [1, 2]


def test_t02_middle_o_cancelled_excluded_from_11_7_e_endpoint() -> None:
    """T02: Case with O_Cancelled in the middle followed by another event does not pass 11.7 E."""
    ctx = make_log_context(
        [
            {"case_id": "C_MID", "activity": "A_Create Application", "timestamp": "2024-01-01T00:00:00Z"},
            {"case_id": "C_MID", "activity": "O_Cancelled", "timestamp": "2024-01-02T00:00:00Z"},
            {"case_id": "C_MID", "activity": "A_Complete", "timestamp": "2024-01-03T00:00:00Z"},
            {"case_id": "C_END", "activity": "A_Create Application", "timestamp": "2024-01-01T00:00:00Z"},
            {"case_id": "C_END", "activity": "O_Cancelled", "timestamp": "2024-01-05T00:00:00Z"},
        ]
    )

    res_e = analyze_exercise_11_7_e(ctx)
    assert res_e.matched_case_count == 1
    assert res_e.matched_cases_df["case_id"].tolist() == ["C_END"]
    assert res_e.metrics["mean_cycle_time_days"] == pytest.approx(4.0)
    assert res_e.evidence_map == {"C_END": [4]}


def test_t03_non_exclusive_o_accepted_and_o_refused() -> None:
    """T03: A case containing both O_Accepted and O_Refused passes both 11.7 C and 11.7 D."""
    ctx = make_log_context(
        [
            {"case_id": "C_BOTH", "activity": "O_Refused", "timestamp": "2024-01-01T00:00:00Z"},
            {"case_id": "C_BOTH", "activity": "O_Accepted", "timestamp": "2024-01-03T00:00:00Z"},
            {"case_id": "C_REF_ONLY", "activity": "O_Refused", "timestamp": "2024-01-01T00:00:00Z"},
            {"case_id": "C_REF_ONLY", "activity": "A_Denied", "timestamp": "2024-01-02T00:00:00Z"},
        ]
    )

    results = analyze_exercise_11_7(ctx)
    assert results["11.7_C"].matched_case_count == 1
    assert results["11.7_C"].matched_cases_df["case_id"].tolist() == ["C_BOTH"]
    assert results["11.7_C"].metrics["mean_cycle_time_days"] == pytest.approx(2.0)

    assert results["11.7_D"].matched_case_count == 2
    assert set(results["11.7_D"].matched_cases_df["case_id"]) == {"C_BOTH", "C_REF_ONLY"}
    assert results["11.7_D"].metrics["mean_cycle_time_days"] == pytest.approx((2.0 + 1.0) / 2.0)


def test_t11_endpoint_identical_timestamp_uses_canonical_original_order() -> None:
    """T11: Identical timestamps at trace end resolve deterministically via _original_order."""
    ctx = make_log_context(
        [
            # In C_CANCEL_LAST, O_Cancelled is physically last at the identical end timestamp
            {"case_id": "C_CANCEL_LAST", "activity": "A_Complete", "timestamp": "2024-02-01T10:00:00Z"},
            {"case_id": "C_CANCEL_LAST", "activity": "O_Cancelled", "timestamp": "2024-02-01T10:00:00Z"},
            # In C_CANCEL_FIRST, A_Complete is physically last at the identical end timestamp
            {"case_id": "C_CANCEL_FIRST", "activity": "O_Cancelled", "timestamp": "2024-02-01T10:00:00Z"},
            {"case_id": "C_CANCEL_FIRST", "activity": "A_Complete", "timestamp": "2024-02-01T10:00:00Z"},
        ]
    )

    res_e = analyze_exercise_11_7_e(ctx)
    assert res_e.matched_case_count == 1
    assert res_e.matched_cases_df["case_id"].tolist() == ["C_CANCEL_LAST"]
    assert res_e.evidence_map == {"C_CANCEL_LAST": [1]}


def test_t14_zero_matched_cases_in_11_7_c_d_e() -> None:
    """T14: Valid log with zero matches returns count=0 and mean_cycle_time_days=None."""
    ctx = make_log_context(
        [
            {"case_id": "C1", "activity": "A_Create Application", "timestamp": "2024-01-01T00:00:00Z"},
            {"case_id": "C1", "activity": "A_Concept", "timestamp": "2024-01-02T00:00:00Z"},
        ]
    )

    results = analyze_exercise_11_7(ctx)
    for code in ("11.7_C", "11.7_D", "11.7_E"):
        res = results[code]
        assert res.matched_case_count == 0
        assert res.total_cases == 1
        assert res.metrics["mean_cycle_time_days"] is None
        assert res.matched_cases_df.empty
        assert res.evidence_map == {}
