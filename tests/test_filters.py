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


def test_event_level_activity_prefix_and_lifecycle_filters_report_removed_activities() -> None:
    ctx = make_log_context(
        [
            {"case_id": "C1", "activity": "A_SUBMITTED", "timestamp": "2011-11-01T00:15:00+01:00", "lifecycle": "COMPLETE"},
            {"case_id": "C1", "activity": "W_Handle", "timestamp": "2011-11-01T01:00:00+01:00", "lifecycle": "START"},
            {"case_id": "C1", "activity": "A_CANCELLED", "timestamp": "2011-11-01T02:00:00+01:00", "lifecycle": "COMPLETE"},
            {"case_id": "C2", "activity": "O_CREATED", "timestamp": "2011-11-02T00:00:00+01:00", "lifecycle": "SCHEDULE"},
        ]
    )

    # Event-level prefix filter (keep only A_*)
    f_prefix, s_prefix = apply_filter_pipeline(
        ctx,
        [FilterRule(rule_id="ea1", rule_type="event_activity", params={"mode": "keep", "prefix": "A_"})],
    )
    assert s_prefix.retained_case_count == 1
    assert s_prefix.retained_event_count == 2
    assert s_prefix.retained_unique_activities == 2
    assert s_prefix.retained_variant_count == 1
    assert set(s_prefix.removed_activities) == {"O_CREATED", "W_Handle"}
    assert f_prefix.events_df["concept:name"].tolist() == ["A_SUBMITTED", "A_CANCELLED"]

    # Event-level lifecycle filter (keep only COMPLETE)
    f_lc, s_lc = apply_filter_pipeline(
        ctx,
        [FilterRule(rule_id="el1", rule_type="event_lifecycle", params={"mode": "keep", "values": ["COMPLETE"]})],
    )
    assert s_lc.retained_event_count == 2
    assert set(s_lc.removed_activities) == {"O_CREATED", "W_Handle"}


def test_case_attribute_numeric_handles_string_typed_column() -> None:
    import pandas as pd
    from bpic17_analyzer.core.loader import build_log_context_from_dataframe

    df = pd.DataFrame(
        [
            {"case:concept:name": "C1", "concept:name": "A_SUBMITTED", "time:timestamp": "2011-11-01T10:00:00+01:00", "case:AMOUNT_REQ": "10000"},
            {"case:concept:name": "C2", "concept:name": "A_SUBMITTED", "time:timestamp": "2011-11-02T10:00:00+01:00", "case:AMOUNT_REQ": "20000"},
            {"case:concept:name": "C3", "concept:name": "A_SUBMITTED", "time:timestamp": "2011-11-03T10:00:00+01:00", "case:AMOUNT_REQ": "25000"},
        ]
    )
    ctx = build_log_context_from_dataframe(df)
    opts = get_filter_options(ctx)
    num_cols = [item["column"] for item in opts["numeric_attributes"]]
    assert "case:AMOUNT_REQ" in num_cols

    filtered_ctx, summary = apply_filter_pipeline(
        ctx,
        [
            FilterRule(
                rule_id="num1",
                rule_type="case_attribute_numeric",
                params={"attribute": "case:AMOUNT_REQ", "min_value": 10000, "max_value": 20000},
            )
        ],
    )
    assert summary.retained_case_count == 2
    assert set(filtered_ctx.case_summary_df["case_id"]) == {"C1", "C2"}


def test_time_window_original_timezone_vs_utc_and_top_k_variants(tmp_path) -> None:
    import pandas as pd
    from bpic17_analyzer.core.loader import build_log_context_from_dataframe, load_xes_log

    # C1 starts at 2011-11-01 00:30+01:00 (= 2011-10-31 23:30 UTC!) and has an event in Dec 2011
    # C2 starts at 2011-12-01 00:30+01:00 (= 2011-11-30 23:30 UTC!)
    raw_df = pd.DataFrame(
        [
            {"case:concept:name": "C1", "concept:name": "A_SUBMITTED", "time:timestamp": "2011-11-01T00:30:00+01:00"},
            {"case:concept:name": "C1", "concept:name": "A_DECLINED", "time:timestamp": "2011-12-05T10:00:00+01:00"},
            {"case:concept:name": "C2", "concept:name": "A_SUBMITTED", "time:timestamp": "2011-12-01T00:30:00+01:00"},
            {"case:concept:name": "C2", "concept:name": "A_DECLINED", "time:timestamp": "2011-12-02T10:00:00+01:00"},
            {"case:concept:name": "C3", "concept:name": "A_SUBMITTED", "time:timestamp": "2011-11-15T12:00:00+01:00"},
            {"case:concept:name": "C3", "concept:name": "A_APPROVED", "time:timestamp": "2011-11-16T12:00:00+01:00"},
        ]
    )
    ctx = build_log_context_from_dataframe(raw_df)

    # Original TZ November 2011 -> includes C1 and C3, excludes C2!
    f_orig, s_orig = apply_filter_pipeline(
        ctx,
        [
            FilterRule(
                rule_id="tw_orig",
                rule_type="time_window",
                params={
                    "scope": "case_start",
                    "timezone_mode": "original",
                    "start_time": "2011-11-01 00:00:00",
                    "end_time": "2011-11-30 23:59:59",
                },
            )
        ],
    )
    assert set(f_orig.case_summary_df["case_id"]) == {"C1", "C3"}
    assert s_orig.retained_event_count == 4  # All events of C1 & C3 retained

    # UTC November 2011 -> would shift C1 to Oct 31 and C2 to Nov 30
    f_utc, _ = apply_filter_pipeline(
        ctx,
        [
            FilterRule(
                rule_id="tw_utc",
                rule_type="time_window",
                params={
                    "scope": "case_start",
                    "timezone_mode": "utc",
                    "start_time": "2011-11-01 00:00:00",
                    "end_time": "2011-11-30 23:59:59",
                },
            )
        ],
    )
    assert set(f_utc.case_summary_df["case_id"]) == {"C2", "C3"}

    # Chain with has_event_after Nov 30 -> only C1!
    f_after, _ = apply_filter_pipeline(
        ctx,
        [
            FilterRule(
                rule_id="tw_orig",
                rule_type="time_window",
                params={
                    "scope": "case_start",
                    "timezone_mode": "original",
                    "start_time": "2011-11-01",
                    "end_time": "2011-11-30",
                },
            ),
            FilterRule(
                rule_id="tw_after",
                rule_type="time_window",
                params={
                    "scope": "has_event_after",
                    "timezone_mode": "original",
                    "start_time": "2011-11-30 23:59:59.999999",
                },
            ),
        ],
    )
    assert f_after.case_summary_df["case_id"].tolist() == ["C1"]

    # Real XES XML file with +01:00 offset preserves original timezone through load_xes_log
    xes_xml = """<?xml version="1.0" encoding="UTF-8" ?>
<log xes.version="1.0" xmlns="http://www.xes-standard.org/">
  <global scope="event"><date key="time:timestamp" value="1970-01-01T00:00:00.000+01:00"/></global>
  <trace>
    <string key="concept:name" value="C1"/>
    <event>
      <string key="concept:name" value="A_SUBMITTED"/>
      <date key="time:timestamp" value="2011-11-01T00:30:00.000+01:00"/>
    </event>
  </trace>
</log>"""
    xes_file = tmp_path / "tz_test.xes"
    xes_file.write_text(xes_xml, encoding="utf-8")
    loaded_ctx = load_xes_log(xes_file)
    f_loaded, _ = apply_filter_pipeline(
        loaded_ctx,
        [
            FilterRule(
                rule_id="tw_xml",
                rule_type="time_window",
                params={
                    "scope": "case_start",
                    "timezone_mode": "original",
                    "start_time": "2011-11-01",
                    "end_time": "2011-11-30",
                },
            )
        ],
    )
    assert f_loaded.case_summary_df["case_id"].tolist() == ["C1"]

    # Top-1 variant -> (A_SUBMITTED -> A_DECLINED) appears in C1 & C2 (2 cases)
    f_var, s_var = apply_filter_pipeline(
        ctx,
        [FilterRule(rule_id="vk1", rule_type="variant_top_k", params={"top_k": 1})],
    )
    assert s_var.retained_variant_count == 1
    assert set(f_var.case_summary_df["case_id"]) == {"C1", "C2"}
