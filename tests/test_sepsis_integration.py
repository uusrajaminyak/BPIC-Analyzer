"""Optional headless integration validation against the real Sepsis Cases event log.

Set ``SEPSIS_XES_PATH`` to run these tests, e.g.::

    $env:SEPSIS_XES_PATH = "E:\\Semester 5\\Datmin\\Sepsis Cases - Event Log.xes.gz"
    pytest tests/test_sepsis_integration.py -s
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from bpic17_analyzer.core.discovery import discover_alpha, discover_inductive
from bpic17_analyzer.core.evaluation import evaluate_model
from bpic17_analyzer.core.filters import FilterRule, apply_filter_pipeline
from bpic17_analyzer.core.loader import load_xes_log
from bpic17_analyzer.core.models import LogContext
from bpic17_analyzer.core.overview import compute_overview
from bpic17_analyzer.core.petri_layout import compute_petri_net_layout
from bpic17_analyzer.core.simulator import PetriNetSimulator


@pytest.fixture(scope="module")
def sepsis_context() -> LogContext:
    """Load the real Sepsis Cases XES log once per module if SEPSIS_XES_PATH is set."""
    raw_path = os.environ.get("SEPSIS_XES_PATH", "").strip()
    if not raw_path:
        pytest.skip("SEPSIS_XES_PATH is not set; skipping Sepsis integration tests.")
    xes_path = Path(raw_path)
    if not xes_path.exists():
        pytest.skip(f"SEPSIS_XES_PATH does not exist: {xes_path}")
    return load_xes_log(xes_path)


def _format_metric(metric) -> str:
    if metric.status == "OK" and metric.value is not None:
        return f"{metric.value:.4f} (OK; {metric.detail})"
    return f"N/A ({metric.error_message})"


def test_sepsis_overview_and_schema(sepsis_context: LogContext) -> None:
    overview = compute_overview(sepsis_context)
    print(
        f"\n[Sepsis Overview] cases={overview.total_cases}, events={overview.total_events}, "
        f"unique_activities={len(overview.activity_frequency_df)}, "
        f"mean_days={overview.mean_cycle_time_days:.4f}, "
        f"has_lifecycle={sepsis_context.validation.has_lifecycle}, "
        f"has_resource={sepsis_context.validation.has_resource}"
    )

    assert sepsis_context.validation.is_valid is True
    assert overview.total_cases == 1050
    assert overview.total_events == 15214
    assert len(overview.activity_frequency_df) == 16


def test_sepsis_alpha_miner_discovery_layout_and_evaluation(sepsis_context: LogContext) -> None:
    disc = discover_alpha(sepsis_context)
    layout = compute_petri_net_layout(
        disc.net,
        disc.initial_marking,
        disc.final_marking,
        activity_frequencies=disc.activity_frequencies,
    )
    ev = evaluate_model(sepsis_context, disc, soundness_timeout_seconds=30.0)

    sim = PetriNetSimulator(disc.net, disc.initial_marking, disc.final_marking)
    step = sim.step_auto()

    print(
        f"\n=== Sepsis: {disc.algorithm_label} ==="
        f"\n  PM4Py version       : {disc.pm4py_version}"
        f"\n  Cases / Events      : {disc.evaluated_case_count} / {disc.evaluated_event_count}"
        f"\n  Discovery time (s)  : {disc.discovery_time_seconds:.4f}"
        f"\n  Structure           : places={disc.place_count}, transitions={disc.transition_count} "
        f"(silent_tau={disc.silent_transition_count}), arcs={disc.arc_count}"
        f"\n  Graphviz layout     : used_graphviz={layout.used_graphviz}, warning={layout.warning}"
        f"\n  Soundness           : {ev.soundness.status} | {ev.soundness.diagnostics_summary}"
        f"\n  Fitness (TBR)       : {_format_metric(ev.fitness)}"
        f"\n  Precision (TBR)     : {_format_metric(ev.precision)}"
        f"\n  Generalization (TBR): {_format_metric(ev.generalization)}"
        f"\n  Simplicity          : {_format_metric(ev.simplicity)}"
        f"\n  Evaluation time (s) : {ev.evaluation_time_seconds:.4f}"
    )

    assert disc.evaluated_case_count == 1050
    assert disc.evaluated_event_count == 15214
    assert len(layout.nodes) == disc.place_count + disc.transition_count
    assert len(layout.edges) == disc.arc_count
    assert ev.soundness.status == "Not Sound"
    assert ev.fitness.status == "OK" and ev.fitness.value is not None
    assert ev.precision.status == "OK" and ev.precision.value is not None
    assert ev.generalization.status == "OK" and ev.generalization.value is not None
    assert ev.simplicity.status == "OK" and ev.simplicity.value is not None
    assert step is not None


def test_sepsis_inductive_miner_discovery_layout_and_evaluation(sepsis_context: LogContext) -> None:
    disc = discover_inductive(sepsis_context, noise_threshold=0.0)
    layout = compute_petri_net_layout(
        disc.net,
        disc.initial_marking,
        disc.final_marking,
        activity_frequencies=disc.activity_frequencies,
    )
    ev = evaluate_model(sepsis_context, disc, soundness_timeout_seconds=30.0)

    sim = PetriNetSimulator(disc.net, disc.initial_marking, disc.final_marking)
    step = sim.step_auto()

    print(
        f"\n=== Sepsis: {disc.algorithm_label} ==="
        f"\n  PM4Py version       : {disc.pm4py_version}"
        f"\n  Cases / Events      : {disc.evaluated_case_count} / {disc.evaluated_event_count}"
        f"\n  Discovery time (s)  : {disc.discovery_time_seconds:.4f}"
        f"\n  Structure           : places={disc.place_count}, transitions={disc.transition_count} "
        f"(silent_tau={disc.silent_transition_count}), arcs={disc.arc_count}"
        f"\n  Graphviz layout     : used_graphviz={layout.used_graphviz}, warning={layout.warning}"
        f"\n  Soundness           : {ev.soundness.status} | {ev.soundness.diagnostics_summary}"
        f"\n  Fitness (TBR)       : {_format_metric(ev.fitness)}"
        f"\n  Precision (TBR)     : {_format_metric(ev.precision)}"
        f"\n  Generalization (TBR): {_format_metric(ev.generalization)}"
        f"\n  Simplicity          : {_format_metric(ev.simplicity)}"
        f"\n  Evaluation time (s) : {ev.evaluation_time_seconds:.4f}"
    )

    assert disc.evaluated_case_count == 1050
    assert disc.evaluated_event_count == 15214
    assert len(layout.nodes) == disc.place_count + disc.transition_count
    assert len(layout.edges) == disc.arc_count
    assert ev.soundness.status in ("Sound", "Not Sound", "N/A")
    assert ev.fitness.status == "OK" and ev.fitness.value == pytest.approx(1.0)
    assert ev.precision.status == "OK" and ev.precision.value is not None
    assert ev.generalization.status == "OK" and ev.generalization.value is not None
    assert ev.simplicity.status == "OK" and ev.simplicity.value is not None
    assert step is not None


def test_sepsis_filter_pipeline_and_subset_discovery(sepsis_context: LogContext) -> None:
    rule = FilterRule(
        rule_id="sepsis_rel_a",
        rule_type="activity_contains",
        params={"values": ["Release A"], "attribute": "concept:name", "match_mode": "any"},
    )
    filtered_ctx, summary = apply_filter_pipeline(sepsis_context, [rule])
    assert 0 < summary.retained_case_count < 1050

    disc_alpha = discover_alpha(filtered_ctx, is_filtered=True, filter_desc="Contains Release A")
    disc_ind = discover_inductive(filtered_ctx, is_filtered=True, filter_desc="Contains Release A")
    assert disc_alpha.evaluated_case_count == summary.retained_case_count
    assert disc_ind.evaluated_case_count == summary.retained_case_count
    assert disc_alpha.is_filtered_subset is True
    assert disc_ind.is_filtered_subset is True
