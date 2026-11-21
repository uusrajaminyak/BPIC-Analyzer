"""Optional headless integration validation against the real BPIC17 dataset.

Set the environment variable ``BPIC17_XES_PATH`` to run these tests, e.g.::

    $env:BPIC17_XES_PATH = "E:\\Semester 5\\Datmin\\BPI Challenge 2017.xes.gz"
    pytest tests/test_bpic17_integration.py -s
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from bpic17_analyzer.core.analyzers.ex11_7 import analyze_exercise_11_7
from bpic17_analyzer.core.analyzers.ex11_15 import analyze_exercise_11_15
from bpic17_analyzer.core.analyzers.ex11_18 import analyze_exercise_11_18
from bpic17_analyzer.core.analyzers.ex11_22 import analyze_exercise_11_22
from bpic17_analyzer.core.explorer import get_case_trace
from bpic17_analyzer.core.loader import load_xes_log
from bpic17_analyzer.core.models import LogContext
from bpic17_analyzer.core.overview import compute_overview


@pytest.fixture(scope="module")
def bpic17_context() -> LogContext:
    """Load the real BPIC17 XES log once per module if BPIC17_XES_PATH is set."""
    raw_path = os.environ.get("BPIC17_XES_PATH", "").strip()
    if not raw_path:
        pytest.skip("BPIC17_XES_PATH is not set; skipping full BPIC17 integration test.")
    xes_path = Path(raw_path)
    if not xes_path.exists():
        pytest.skip(f"BPIC17_XES_PATH does not exist: {xes_path}")
    return load_xes_log(xes_path)


def test_bpic17_overview_and_schema(bpic17_context: LogContext) -> None:
    overview = compute_overview(bpic17_context)
    print(
        f"\n[BPIC17 Overview] cases={overview.total_cases}, events={overview.total_events}, "
        f"mean_days={overview.mean_cycle_time_days:.4f}, "
        f"median_days={overview.median_cycle_time_days:.4f}, "
        f"min={overview.min_timestamp}, max={overview.max_timestamp}"
    )

    assert bpic17_context.validation.is_valid is True
    assert bpic17_context.validation.has_lifecycle is True
    assert bpic17_context.validation.has_resource is True
    assert overview.total_cases == 31509
    assert overview.total_events == 1202267
    assert overview.mean_cycle_time_days == pytest.approx(21.90, abs=0.05)


def test_bpic17_exercise_11_7(bpic17_context: LogContext) -> None:
    results = analyze_exercise_11_7(bpic17_context)

    for code in ("11.7_A", "11.7_B", "11.7_C", "11.7_D", "11.7_E"):
        res = results[code]
        mean_val = res.metrics.get("mean_cycle_time_days")
        mean_str = f"{mean_val:.4f}" if mean_val is not None else "None"
        print(
            f"\n[{code}] matched={res.matched_case_count}, total={res.total_cases}, "
            f"mean_days={mean_str}, warnings={res.warnings}"
        )

    assert results["11.7_A"].matched_case_count == 31509
    assert results["11.7_B"].metrics["mean_cycle_time_days"] == pytest.approx(21.90, abs=0.05)

    assert results["11.7_C"].matched_case_count == 17228
    assert results["11.7_C"].metrics["mean_cycle_time_days"] == pytest.approx(18.1, abs=0.1)

    assert results["11.7_D"].matched_case_count == 3720
    assert results["11.7_D"].metrics["mean_cycle_time_days"] == pytest.approx(16.8, abs=0.1)

    assert results["11.7_E"].matched_case_count == 4436
    # Exact mathematical mean across the 4,436 full unfiltered traces is 23.5104 days
    # (compared against "23 days" in BPIC-2017.pdf; pm4py.filter_end_activities matches the exact same 4,436 cases).
    e_mean = results["11.7_E"].metrics["mean_cycle_time_days"]
    assert e_mean is not None
    assert e_mean == pytest.approx(23.5104, abs=0.01)


def test_bpic17_exercise_11_15_and_11_18(bpic17_context: LogContext) -> None:
    res_15 = analyze_exercise_11_15(bpic17_context)
    print(
        f"\n[11.15] matched={res_15.matched_case_count}, total={res_15.total_cases}, "
        f"cases={res_15.matched_cases_df['case_id'].tolist()}"
    )
    assert res_15.matched_case_count == 13

    first_case_15 = str(res_15.matched_cases_df.iloc[0]["case_id"])
    trace_15 = get_case_trace(bpic17_context, first_case_15, res_15.evidence_map[first_case_15])
    assert int(trace_15["is_evidence"].sum()) >= 2

    res_18 = analyze_exercise_11_18(bpic17_context)
    print(
        f"\n[11.18] matched_unique_cases={res_18.matched_case_count}, "
        f"qualifying_pairs={res_18.metrics['qualifying_pair_count']}, "
        f"excluded_missing_resource={res_18.metrics['excluded_missing_resource_events']}, "
        f"rows={res_18.matched_cases_df[['case_id', 'resource_id', 'complete_count']].to_dict('records')}"
    )
    assert res_18.matched_case_count == 3


def test_bpic17_exercise_11_22(bpic17_context: LogContext) -> None:
    res_22 = analyze_exercise_11_22(bpic17_context)
    pct = res_22.metrics["percentage"]
    print(
        f"\n[11.22] matched={res_22.matched_case_count}, denominator={res_22.total_cases}, "
        f"percentage={pct:.4f}%, ties={res_22.metrics['same_timestamp_tie_count']}, "
        f"warnings={res_22.warnings}"
    )

    assert res_22.total_cases == 31509
    assert res_22.matched_case_count == len(res_22.matched_cases_df)
    assert pct == pytest.approx(res_22.matched_case_count / 31509 * 100.0)

    if res_22.matched_case_count > 0:
        sample_case = str(res_22.matched_cases_df.iloc[0]["case_id"])
        trace_22 = get_case_trace(bpic17_context, sample_case, res_22.evidence_map[sample_case])
        ev_rows = trace_22[trace_22["is_evidence"]]
        assert len(ev_rows) == 2
        assert ev_rows.iloc[0]["concept:name"] == "O_Cancelled"
        assert ev_rows.iloc[1]["concept:name"] == "O_Accepted"
        assert int(ev_rows.iloc[0]["event_index"]) < int(ev_rows.iloc[1]["event_index"])
