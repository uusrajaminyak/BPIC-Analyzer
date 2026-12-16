"""Unit tests for Process Discovery (core/discovery.py) and Evaluation (core/evaluation.py)."""

from __future__ import annotations

import pm4py
import pytest

from bpic17_analyzer.core.discovery import discover_alpha, discover_inductive
from bpic17_analyzer.core.evaluation import evaluate_model, evaluate_soundness
from bpic17_analyzer.core.filters import FilterRule, apply_filter_pipeline
from tests.conftest import make_log_context


def _clean_sequential_log():
    return make_log_context(
        [
            {"case_id": "C1", "activity": "Start", "timestamp": "2024-01-01T00:00:00Z"},
            {"case_id": "C1", "activity": "Review", "timestamp": "2024-01-01T01:00:00Z"},
            {"case_id": "C1", "activity": "End", "timestamp": "2024-01-01T02:00:00Z"},
            {"case_id": "C2", "activity": "Start", "timestamp": "2024-01-02T00:00:00Z"},
            {"case_id": "C2", "activity": "Review", "timestamp": "2024-01-02T01:00:00Z"},
            {"case_id": "C2", "activity": "End", "timestamp": "2024-01-02T02:00:00Z"},
        ]
    )


def test_discover_alpha_and_inductive_return_consistent_metadata() -> None:
    ctx = _clean_sequential_log()

    alpha = discover_alpha(ctx)
    assert alpha.algorithm == "alpha"
    assert alpha.parameters == {}
    assert alpha.discovery_time_seconds >= 0.0
    assert alpha.evaluated_case_count == 2
    assert alpha.evaluated_event_count == 6
    assert alpha.place_count > 0
    assert alpha.transition_count == 3
    assert alpha.silent_transition_count == 0
    assert alpha.arc_count > 0
    assert alpha.activity_frequencies == {"Start": 2, "Review": 2, "End": 2}

    ind = discover_inductive(ctx, noise_threshold=0.0)
    assert ind.algorithm == "inductive"
    assert ind.parameters == {"noise_threshold": 0.0}
    assert ind.discovery_time_seconds >= 0.0
    assert ind.evaluated_case_count == 2
    assert ind.evaluated_event_count == 6
    assert ind.place_count > 0
    assert ind.transition_count >= 3
    assert ind.visible_transition_count == ind.transition_count - ind.silent_transition_count
    assert ind.arc_count > 0

    from bpic17_analyzer.core.discovery import discover_heuristics

    heur = discover_heuristics(ctx)
    assert heur.algorithm == "heuristics"
    assert heur.parameters["dependency_threshold"] == pytest.approx(0.5)
    assert heur.place_count > 0
    assert heur.visible_transition_count >= 3
    assert heur.arc_count > 0


def test_discovery_rejects_empty_filtered_log() -> None:
    ctx = _clean_sequential_log()
    empty_ctx, _ = apply_filter_pipeline(
        ctx,
        [FilterRule(rule_id="r0", rule_type="activity_contains", params={"values": ["Missing"]})],
    )
    with pytest.raises(ValueError, match="empty event log"):
        discover_alpha(empty_ctx)
    with pytest.raises(ValueError, match="empty event log"):
        discover_inductive(empty_ctx)


def test_check_soundness_tuple_unpacking_never_treats_false_tuple_as_true(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Critical guardrail: (False, {...}) must unpack to 'Not Sound', never truthy 'Sound'."""
    ctx = _clean_sequential_log()
    disc = discover_alpha(ctx)

    monkeypatch.setattr(
        pm4py,
        "check_soundness",
        lambda net, im, fm: (False, {"diagnostic_messages": ["Deadlock detected"]}),
    )
    res_false = evaluate_soundness(disc.net, disc.initial_marking, disc.final_marking)
    assert res_false.status == "Not Sound"
    assert "Deadlock detected" in res_false.diagnostics_summary
    assert res_false.error_message is None

    monkeypatch.setattr(
        pm4py,
        "check_soundness",
        lambda net, im, fm: (True, {"diagnostic_messages": ["WF-net is sound"]}),
    )
    res_true = evaluate_soundness(disc.net, disc.initial_marking, disc.final_marking)
    assert res_true.status == "Sound"
    assert "WF-net is sound" in res_true.diagnostics_summary


def test_evaluate_model_isolates_failures_and_returns_na_not_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Failing precision or soundness must yield N/A + error message, never 0, without blocking others."""
    ctx = _clean_sequential_log()
    disc = discover_inductive(ctx, noise_threshold=0.0)

    def _boom_precision(*args, **kwargs):
        raise RuntimeError("Simulated precision replay failure")

    def _boom_soundness(*args, **kwargs):
        raise ValueError("Simulated WOFLAN error")

    monkeypatch.setattr(pm4py, "precision_token_based_replay", _boom_precision)
    monkeypatch.setattr(pm4py, "check_soundness", _boom_soundness)

    ev = evaluate_model(ctx, disc, soundness_timeout_seconds=None)

    assert ev.soundness.status == "N/A"
    assert ev.soundness.error_message is not None
    assert "Simulated WOFLAN error" in ev.soundness.error_message

    assert ev.precision.status == "N/A"
    assert ev.precision.value is None  # Must NEVER be 0 or 0.0
    assert ev.precision.error_message is not None
    assert "Simulated precision replay failure" in ev.precision.error_message

    # Other 3 metrics must still succeed cleanly
    assert ev.fitness.status == "OK"
    assert ev.fitness.value == pytest.approx(1.0)
    assert ev.generalization.status == "OK"
    assert ev.generalization.value is not None
    assert ev.simplicity.status == "OK"
    assert ev.simplicity.value is not None


def test_evaluate_model_nan_metric_reported_as_na(monkeypatch: pytest.MonkeyPatch) -> None:
    ctx = _clean_sequential_log()
    disc = discover_alpha(ctx)

    monkeypatch.setattr(pm4py, "generalization_tbr", lambda *a, **k: float("nan"))
    ev = evaluate_model(ctx, disc, soundness_timeout_seconds=None)

    assert ev.generalization.status == "N/A"
    assert ev.generalization.value is None
    assert ev.generalization.error_message is not None


def test_evaluate_model_parallel_soundness_overlaps_metrics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Option A: positive soundness_timeout_seconds runs soundness concurrently with quality metrics."""
    import time

    from bpic17_analyzer.core import evaluation as eval_mod
    from bpic17_analyzer.core.evaluation import SoundnessResult

    ctx = _clean_sequential_log()
    disc = discover_alpha(ctx)

    def _slow_soundness(*args, **kwargs):
        time.sleep(0.25)
        return SoundnessResult(status="Sound", diagnostics_summary="OK")

    def _slow_precision(*args, **kwargs):
        time.sleep(0.25)
        return 0.95

    monkeypatch.setattr(eval_mod, "evaluate_soundness", _slow_soundness)
    monkeypatch.setattr(pm4py, "precision_token_based_replay", _slow_precision)

    ev = evaluate_model(ctx, disc, soundness_timeout_seconds=10.0)
    assert ev.soundness.status == "Sound"
    assert ev.precision.value == pytest.approx(0.95)
    assert ev.fitness.status == "OK"
    # Overlap check: two 0.25s tasks running concurrently should finish well under 0.45s
    assert ev.evaluation_time_seconds < 0.45


def test_evaluate_model_metrics_subprocess_mode_returns_exact_scores() -> None:
    """Out-of-process quality metrics mode (GIL-free GUI) produces exact valid scores."""
    ctx = _clean_sequential_log()
    disc = discover_inductive(ctx, noise_threshold=0.0)
    ev = evaluate_model(
        ctx,
        disc,
        soundness_timeout_seconds=None,
        use_subprocess_for_metrics=True,
    )
    assert ev.soundness.status == "Sound"
    assert ev.fitness.status == "OK" and ev.fitness.value == pytest.approx(1.0)
    assert ev.precision.status == "OK" and ev.precision.value is not None
    assert ev.generalization.status == "OK" and ev.generalization.value is not None
    assert ev.simplicity.status == "OK" and ev.simplicity.value is not None
