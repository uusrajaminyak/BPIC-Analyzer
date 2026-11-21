"""Unit tests for Exercise 11.22 (T07, T08, T11, T14)."""

from __future__ import annotations

import pytest

from bpic17_analyzer.core.analyzers.ex11_22 import analyze_exercise_11_22
from tests.conftest import make_log_context


def test_t07_and_t08_eventually_follows_non_adjacent_and_reverse_order() -> None:
    """T07 & T08: O_Cancelled -> ... -> O_Accepted passes; reverse order without later O_Accepted fails."""
    ctx = make_log_context(
        [
            # T07: non-adjacent eventually follows
            {"case_id": "C_PASS", "activity": "O_Cancelled", "timestamp": "2024-01-01T01:00:00Z"},
            {"case_id": "C_PASS", "activity": "O_Create Offer", "timestamp": "2024-01-01T02:00:00Z"},
            {"case_id": "C_PASS", "activity": "O_Accepted", "timestamp": "2024-01-01T03:00:00Z"},
            {"case_id": "C_PASS", "activity": "A_Pending", "timestamp": "2024-01-01T04:00:00Z"},
            # T08: O_Accepted precedes O_Cancelled with no O_Accepted afterwards
            {"case_id": "C_REV", "activity": "O_Accepted", "timestamp": "2024-01-01T01:00:00Z"},
            {"case_id": "C_REV", "activity": "O_Cancelled", "timestamp": "2024-01-01T02:00:00Z"},
            # Re-offer loop: O_Accepted -> O_Cancelled -> O_Accepted -> must pick the LATER O_Accepted
            {"case_id": "C_LOOP", "activity": "O_Accepted", "timestamp": "2024-01-01T01:00:00Z"},
            {"case_id": "C_LOOP", "activity": "O_Cancelled", "timestamp": "2024-01-01T02:00:00Z"},
            {"case_id": "C_LOOP", "activity": "O_Sent (mail and online)", "timestamp": "2024-01-01T03:00:00Z"},
            {"case_id": "C_LOOP", "activity": "O_Accepted", "timestamp": "2024-01-01T04:00:00Z"},
            # Control case without either target
            {"case_id": "C_CTRL", "activity": "A_Create Application", "timestamp": "2024-01-01T01:00:00Z"},
        ]
    )

    res = analyze_exercise_11_22(ctx)
    assert res.total_cases == 4
    assert res.matched_case_count == 2
    assert res.metrics["denominator"] == 4
    assert res.metrics["percentage"] == pytest.approx(50.0)
    assert res.matched_cases_df["case_id"].tolist() == ["C_LOOP", "C_PASS"]

    loop_row = res.matched_cases_df[res.matched_cases_df["case_id"] == "C_LOOP"].iloc[0]
    assert int(loop_row["events_between"]) == 1
    assert bool(loop_row["same_timestamp_tie"]) is False
    assert res.evidence_map["C_LOOP"] == [7, 9]

    pass_row = res.matched_cases_df[res.matched_cases_df["case_id"] == "C_PASS"].iloc[0]
    assert int(pass_row["events_between"]) == 1
    assert res.evidence_map["C_PASS"] == [0, 2]


def test_t11_identical_timestamp_pair_uses_original_order_in_11_22() -> None:
    """T11: Identical timestamps between O_Cancelled and O_Accepted follow canonical _original_order."""
    ctx = make_log_context(
        [
            # Cancel before Accept in XES -> passes with same_timestamp_tie=True
            {"case_id": "C_TIE_PASS", "activity": "O_Cancelled", "timestamp": "2024-03-01T12:00:00Z"},
            {"case_id": "C_TIE_PASS", "activity": "O_Accepted", "timestamp": "2024-03-01T12:00:00Z"},
            # Accept before Cancel in XES -> must NOT pass
            {"case_id": "C_TIE_FAIL", "activity": "O_Accepted", "timestamp": "2024-03-01T12:00:00Z"},
            {"case_id": "C_TIE_FAIL", "activity": "O_Cancelled", "timestamp": "2024-03-01T12:00:00Z"},
        ]
    )

    res = analyze_exercise_11_22(ctx)
    assert res.matched_case_count == 1
    assert res.matched_cases_df["case_id"].tolist() == ["C_TIE_PASS"]
    assert bool(res.matched_cases_df.iloc[0]["same_timestamp_tie"]) is True
    assert res.metrics["same_timestamp_tie_count"] == 1
    assert res.metrics["percentage"] == pytest.approx(50.0)
    assert res.evidence_map == {"C_TIE_PASS": [0, 1]}


def test_t14_zero_matched_cases_in_11_22() -> None:
    """T14: Valid log with zero eventually-follows matches returns count=0 and percentage=0.0."""
    ctx = make_log_context(
        [
            {"case_id": "C1", "activity": "A_Create Application", "timestamp": "2024-01-01T00:00:00Z"},
            {"case_id": "C1", "activity": "O_Accepted", "timestamp": "2024-01-02T00:00:00Z"},
        ]
    )

    res = analyze_exercise_11_22(ctx)
    assert res.matched_case_count == 0
    assert res.total_cases == 1
    assert res.metrics["denominator"] == 1
    assert res.metrics["percentage"] == 0.0
    assert res.matched_cases_df.empty
    assert res.evidence_map == {}
