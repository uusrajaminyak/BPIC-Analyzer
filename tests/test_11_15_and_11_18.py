"""Unit tests for Exercises 11.15 and 11.18 (T04, T05, T06, T09, T10, T12)."""

from __future__ import annotations

import pytest

from bpic17_analyzer.core.analyzers.ex11_15 import analyze_exercise_11_15
from bpic17_analyzer.core.analyzers.ex11_18 import analyze_exercise_11_18
from tests.conftest import make_log_context


def test_t04_non_complete_lifecycles_excluded_from_11_15() -> None:
    """T04: 2 schedule + 1 complete for W_Assess Potential Fraud does NOT pass 11.15."""
    ctx = make_log_context(
        [
            {
                "case_id": "C_SCHED",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T01:00:00Z",
                "lifecycle": "schedule",
                "resource": "User_1",
            },
            {
                "case_id": "C_SCHED",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T02:00:00Z",
                "lifecycle": "schedule",
                "resource": "User_1",
            },
            {
                "case_id": "C_SCHED",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T03:00:00Z",
                "lifecycle": "complete",
                "resource": "User_1",
            },
        ]
    )

    res_15 = analyze_exercise_11_15(ctx)
    assert res_15.matched_case_count == 0
    assert res_15.matched_cases_df.empty
    assert res_15.evidence_map == {}


def test_t05_and_t06_different_vs_same_resource_complete() -> None:
    """T05 & T06: 2 complete by different resources passes 11.15 only; same resource passes both."""
    ctx = make_log_context(
        [
            # T05: different resources
            {
                "case_id": "C_DIFF",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T01:00:00Z",
                "lifecycle": "complete",
                "resource": "User_A",
            },
            {
                "case_id": "C_DIFF",
                "activity": "W_Assess Potential Fraud",
                "timestamp": "2024-01-02T01:00:00Z",
                "lifecycle": "COMPLETE",
                "resource": "User_B",
            },
            # T06: same resource
            {
                "case_id": "C_SAME",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T01:00:00Z",
                "lifecycle": "complete",
                "resource": "User_A",
            },
            {
                "case_id": "C_SAME",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-03T01:00:00Z",
                "lifecycle": "complete",
                "resource": "User_A",
            },
        ]
    )

    res_15 = analyze_exercise_11_15(ctx)
    assert res_15.matched_case_count == 2
    assert set(res_15.matched_cases_df["case_id"]) == {"C_DIFF", "C_SAME"}
    assert res_15.evidence_map == {"C_DIFF": [0, 1], "C_SAME": [2, 3]}

    res_18 = analyze_exercise_11_18(ctx)
    assert res_18.matched_case_count == 1
    assert res_18.matched_cases_df["case_id"].tolist() == ["C_SAME"]
    assert res_18.matched_cases_df["resource_id"].tolist() == ["User_A"]
    assert int(res_18.matched_cases_df.iloc[0]["complete_count"]) == 2
    assert res_18.matched_cases_df.iloc[0]["duration_days"] == pytest.approx(2.0)
    assert res_18.evidence_map == {"C_SAME": [2, 3]}


def test_t09_invalid_and_unknown_resources_excluded_from_11_18() -> None:
    """T09: NaN, empty/whitespace, and 'UNKNOWN' resources must be excluded in 11.18."""
    ctx = make_log_context(
        [
            {
                "case_id": "C_UNK",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T01:00:00Z",
                "lifecycle": "complete",
                "resource": "UNKNOWN",
            },
            {
                "case_id": "C_UNK",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T02:00:00Z",
                "lifecycle": "complete",
                "resource": "unknown",
            },
            {
                "case_id": "C_NONE",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T03:00:00Z",
                "lifecycle": "complete",
                "resource": None,
            },
            {
                "case_id": "C_NONE",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T04:00:00Z",
                "lifecycle": "complete",
                "resource": float("nan"),
            },
            {
                "case_id": "C_EMPTY",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T05:00:00Z",
                "lifecycle": "complete",
                "resource": "",
            },
            {
                "case_id": "C_EMPTY",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T06:00:00Z",
                "lifecycle": "complete",
                "resource": "   ",
            },
        ]
    )

    res_15 = analyze_exercise_11_15(ctx)
    assert res_15.matched_case_count == 3

    res_18 = analyze_exercise_11_18(ctx)
    assert res_18.matched_case_count == 0
    assert res_18.metrics["qualifying_pair_count"] == 0
    assert res_18.metrics["excluded_missing_resource_events"] == 6
    assert res_18.matched_cases_df.empty
    assert res_18.evidence_map == {}
    assert any("Excluded 6" in w for w in res_18.warnings)


def test_t10_multiple_qualifying_resources_in_one_case_counted_as_one_unique_case() -> None:
    """T10: 1 case with 2 distinct qualifying resources counts as 1 unique case; both shown in table."""
    ctx = make_log_context(
        [
            {
                "case_id": "C_MULTI",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T01:00:00Z",
                "lifecycle": "complete",
                "resource": "User_A",
            },
            {
                "case_id": "C_MULTI",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T02:00:00Z",
                "lifecycle": "complete",
                "resource": "User_A",
            },
            {
                "case_id": "C_MULTI",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T03:00:00Z",
                "lifecycle": "complete",
                "resource": "User_B",
            },
            {
                "case_id": "C_MULTI",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T04:00:00Z",
                "lifecycle": "complete",
                "resource": "User_B",
            },
            {
                "case_id": "C_MULTI",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T05:00:00Z",
                "lifecycle": "complete",
                "resource": "User_B",
            },
            # Single-occurrence resource in the same case should NOT appear in evidence_map
            {
                "case_id": "C_MULTI",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T06:00:00Z",
                "lifecycle": "complete",
                "resource": "User_C",
            },
        ]
    )

    res_18 = analyze_exercise_11_18(ctx)
    assert res_18.matched_case_count == 1
    assert res_18.metrics["qualifying_pair_count"] == 2
    assert len(res_18.matched_cases_df) == 2
    assert res_18.matched_cases_df["resource_id"].tolist() == ["User_B", "User_A"]
    assert res_18.matched_cases_df["complete_count"].tolist() == [3, 2]
    assert res_18.evidence_map == {"C_MULTI": [0, 1, 2, 3, 4]}


def test_t12_missing_lifecycle_or_resource_returns_zero_with_warning() -> None:
    """T12: Missing lifecycle:transition or org:resource emits explicit warnings, not silent errors."""
    ctx_no_lc = make_log_context(
        [
            {
                "case_id": "C1",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T01:00:00Z",
                "resource": "User_A",
            },
            {
                "case_id": "C1",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T02:00:00Z",
                "resource": "User_A",
            },
        ],
        include_lifecycle=False,
        include_resource=True,
    )
    res_15 = analyze_exercise_11_15(ctx_no_lc)
    assert res_15.matched_case_count == 0
    assert any("lifecycle:transition" in w for w in res_15.warnings)

    res_18_no_lc = analyze_exercise_11_18(ctx_no_lc)
    assert res_18_no_lc.matched_case_count == 0
    assert any("lifecycle:transition" in w for w in res_18_no_lc.warnings)

    ctx_no_res = make_log_context(
        [
            {
                "case_id": "C1",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T01:00:00Z",
                "lifecycle": "complete",
            },
            {
                "case_id": "C1",
                "activity": "W_Assess potential fraud",
                "timestamp": "2024-01-01T02:00:00Z",
                "lifecycle": "complete",
            },
        ],
        include_lifecycle=True,
        include_resource=False,
    )
    res_18_no_res = analyze_exercise_11_18(ctx_no_res)
    assert res_18_no_res.matched_case_count == 0
    assert any("org:resource" in w for w in res_18_no_res.warnings)
