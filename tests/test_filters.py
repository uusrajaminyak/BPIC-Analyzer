"""Unit tests for general-purpose case-level filter pipeline (core/filters.py)."""

from __future__ import annotations

import pytest

from bpic17_analyzer.core.explorer import get_case_trace
from bpic17_analyzer.core.filters import (
    FilterRule,
    apply_filter_pipeline,
    describe_filter_rule,
    get_filter_options,
)
from tests.conftest import make_log_context


def _sample_general_log():
    return make_log_context(
        [
            # C1: A -> B -> C (duration = 5 days, B complete x1 by Res1)
            {"case_id": "C1", "activity": "ER Registration", "timestamp": "2024-01-01T00:00:00Z", "lifecycle": "complete", "resource": "Res1"},
            {"case_id": "C1", "activity": "CRP", "timestamp": "2024-01-03T00:00:00Z", "lifecycle": "complete", "resource": "Res1"},
            {"case_id": "C1", "activity": "Release A", "timestamp": "2024-01-06T00:00:00Z", "lifecycle": "complete", "resource": "Res2"},
            # C2: A -> CRP(schedule) -> CRP(complete) -> CRP(complete) by Res1 -> Release B (duration = 10 days)
            {"case_id": "C2", "activity": "ER Registration", "timestamp": "2024-01-01T00:00:00Z", "lifecycle": "complete", "resource": "Res1"},
            {"case_id": "C2", "activity": "CRP", "timestamp": "2024-01-02T00:00:00Z", "lifecycle": "schedule", "resource": "Res1"},
            {"case_id": "C2", "activity": "CRP", "timestamp": "2024-01-04T00:00:00Z", "lifecycle": "complete", "resource": "Res1"},
            {"case_id": "C2", "activity": "CRP", "timestamp": "2024-01-05T00:00:00Z", "lifecycle": "complete", "resource": "Res1"},
            {"case_id": "C2", "activity": "Release B", "timestamp": "2024-01-11T00:00:00Z", "lifecycle": "complete", "resource": "Res2"},
            # C3: ER Triage -> CRP(complete, UNKNOWN) -> CRP(complete, UNKNOWN) -> Release A (duration = 2 days)
            {"case_id": "C3", "activity": "ER Triage", "timestamp": "2024-01-01T00:00:00Z", "lifecycle": "complete", "resource": "Res3"},
            {"case_id": "C3", "activity": "CRP", "timestamp": "2024-01-02T00:00:00Z", "lifecycle": "complete", "resource": "UNKNOWN"},
            {"case_id": "C3", "activity": "CRP", "timestamp": "2024-01-02T12:00:00Z", "lifecycle": "complete", "resource": "UNKNOWN"},
            {"case_id": "C3", "activity": "Release A", "timestamp": "2024-01-03T00:00:00Z", "lifecycle": "complete", "resource": "Res3"},
        ]
    )


def test_filter_options_extracted_dynamically() -> None:
    ctx = _sample_general_log()
    opts = get_filter_options(ctx)
    assert opts["activities"] == ["CRP", "ER Registration", "ER Triage", "Release A", "Release B"]
    assert opts["lifecycles"] == ["complete", "schedule"]
    assert opts["resources"] == ["Res1", "Res2", "Res3"]  # UNKNOWN excluded from valid options
    assert opts["min_duration_days"] == pytest.approx(2.0)
    assert opts["max_duration_days"] == pytest.approx(10.0)


def test_contains_and_exclude_preserve_full_trace_and_durations() -> None:
    ctx = _sample_general_log()
    rule_contains = FilterRule(
        rule_id="r1",
        rule_type="activity_contains",
        params={"values": ["crp"], "attribute": "concept:name", "match_mode": "any"},
    )
    rule_exclude = FilterRule(
        rule_id="r2",
        rule_type="activity_exclude",
        params={"values": ["Release B"], "attribute": "concept:name"},
    )
    filtered_ctx, summary = apply_filter_pipeline(ctx, [rule_contains, rule_exclude])

    assert summary.original_case_count == 3
    assert summary.retained_case_count == 2
    assert summary.retained_case_percentage == pytest.approx(2 / 3 * 100.0)
    assert summary.filtered_mean_duration_days == pytest.approx((5.0 + 2.0) / 2.0)
    assert filtered_ctx.case_summary_df["case_id"].tolist() == ["C1", "C3"]

    # Full trace preserved (not trimmed to CRP only) and O(1) slice lookup works
    c1_trace = get_case_trace(filtered_ctx, "C1")
    assert c1_trace["concept:name"].tolist() == ["ER Registration", "CRP", "Release A"]


def test_endpoints_start_and_end_filter() -> None:
    ctx = _sample_general_log()
    rule = FilterRule(
        rule_id="r_ep",
        rule_type="endpoints",
        params={"start_activities": ["ER Registration"], "end_activities": ["Release A"]},
    )
    filtered_ctx, summary = apply_filter_pipeline(ctx, [rule])
    assert summary.retained_case_count == 1
    assert filtered_ctx.case_summary_df["case_id"].tolist() == ["C1"]


def test_follower_eventually_and_directly() -> None:
    ctx = _sample_general_log()
    # ER Registration -> Release A: non-adjacent in C1 (eventually = C1, directly = none)
    rule_ev = FilterRule(
        rule_id="r_ev",
        rule_type="follower",
        params={"first_activity": "ER Registration", "second_activity": "Release A", "relation": "eventually"},
    )
    ctx_ev, sum_ev = apply_filter_pipeline(ctx, [rule_ev])
    assert sum_ev.retained_case_count == 1
    assert ctx_ev.case_summary_df["case_id"].tolist() == ["C1"]

    rule_dir = FilterRule(
        rule_id="r_dir",
        rule_type="follower",
        params={"first_activity": "ER Registration", "second_activity": "Release A", "relation": "directly"},
    )
    ctx_dir, sum_dir = apply_filter_pipeline(ctx, [rule_dir])
    assert sum_dir.retained_case_count == 0
    assert sum_dir.filtered_mean_duration_days is None
    assert ctx_dir.events_df.empty
    assert ctx_dir.case_row_slices == {}
    assert any("0 cases" in w for w in sum_dir.warnings)

    # Directly follows: CRP -> Release A occurs in C1 and C3
    rule_dir_hit = FilterRule(
        rule_id="r_dir_hit",
        rule_type="follower",
        params={"first_activity": "CRP", "second_activity": "Release A", "relation": "directly"},
    )
    ctx_hit, sum_hit = apply_filter_pipeline(ctx, [rule_dir_hit])
    assert sum_hit.retained_case_count == 2
    assert set(ctx_hit.case_summary_df["case_id"]) == {"C1", "C3"}


def test_rework_with_lifecycle_and_same_resource_excludes_unknown() -> None:
    ctx = _sample_general_log()
    # Complete-only CRP >= 2 -> C2 and C3
    r_lc = FilterRule(
        rule_id="r_rw1",
        rule_type="rework",
        params={"activity": "CRP", "min_count": 2, "lifecycle": "complete", "same_resource": False},
    )
    ctx_lc, _ = apply_filter_pipeline(ctx, [r_lc])
    assert set(ctx_lc.case_summary_df["case_id"]) == {"C2", "C3"}

    # Same identified resource -> C3 (UNKNOWN) excluded, only C2 retained
    r_same = FilterRule(
        rule_id="r_rw2",
        rule_type="rework",
        params={"activity": "CRP", "min_count": 2, "lifecycle": "complete", "same_resource": True},
    )
    ctx_same, sum_same = apply_filter_pipeline(ctx, [r_same])
    assert ctx_same.case_summary_df["case_id"].tolist() == ["C2"]
    assert any("excluded 2" in w.lower() for w in sum_same.warnings)


def test_duration_range_and_disabled_rule_behavior() -> None:
    ctx = _sample_general_log()
    r_dur = FilterRule(
        rule_id="r_dur",
        rule_type="duration",
        params={"min_days": 3.0, "max_days": 8.0},
    )
    r_disabled = FilterRule(
        rule_id="r_off",
        rule_type="activity_contains",
        enabled=False,
        params={"values": ["NonExistent"]},
    )
    filtered_ctx, summary = apply_filter_pipeline(ctx, [r_dur, r_disabled])
    assert summary.applied_rule_count == 1
    assert filtered_ctx.case_summary_df["case_id"].tolist() == ["C1"]
    assert "Duration:" in describe_filter_rule(r_dur)

    # All disabled -> returns raw_ctx untouched
    same_ctx, noop_sum = apply_filter_pipeline(ctx, [r_disabled])
    assert same_ctx is ctx
    assert noop_sum.retained_case_count == 3
    assert noop_sum.applied_rule_count == 0
