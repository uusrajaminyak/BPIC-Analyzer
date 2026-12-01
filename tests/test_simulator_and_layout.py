"""Unit tests for Graphviz Petri net layout (core/petri_layout.py) and Simulator (core/simulator.py)."""

from __future__ import annotations

from copy import copy

import pytest

from bpic17_analyzer.core.discovery import discover_alpha, discover_inductive
from bpic17_analyzer.core.petri_layout import compute_petri_net_layout, find_graphviz_dot
from bpic17_analyzer.core.simulator import PetriNetSimulator
from tests.conftest import make_log_context


def _branching_log():
    return make_log_context(
        [
            {"case_id": "C1", "activity": "A", "timestamp": "2024-01-01T00:00:00Z"},
            {"case_id": "C1", "activity": "B", "timestamp": "2024-01-01T01:00:00Z"},
            {"case_id": "C1", "activity": "D", "timestamp": "2024-01-01T02:00:00Z"},
            {"case_id": "C2", "activity": "A", "timestamp": "2024-01-02T00:00:00Z"},
            {"case_id": "C2", "activity": "C", "timestamp": "2024-01-02T01:00:00Z"},
            {"case_id": "C2", "activity": "D", "timestamp": "2024-01-02T02:00:00Z"},
        ]
    )


def test_petri_layout_with_graphviz_and_fallback() -> None:
    ctx = _branching_log()
    disc = discover_inductive(ctx, noise_threshold=0.0)

    # 1. With Graphviz (if installed locally)
    dot_bin = find_graphviz_dot()
    if dot_bin is not None:
        layout = compute_petri_net_layout(
            disc.net,
            disc.initial_marking,
            disc.final_marking,
            activity_frequencies=disc.activity_frequencies,
            dot_executable=dot_bin,
        )
        assert layout.used_graphviz is True
        assert layout.warning is None
        assert len(layout.nodes) == disc.place_count + disc.transition_count
        assert len(layout.edges) == disc.arc_count
        # Deterministic across runs
        layout_2 = compute_petri_net_layout(
            disc.net,
            disc.initial_marking,
            disc.final_marking,
            activity_frequencies=disc.activity_frequencies,
            dot_executable=dot_bin,
        )
        assert [(n.node_id, n.x, n.y) for n in layout.nodes] == [
            (n.node_id, n.x, n.y) for n in layout_2.nodes
        ]

    # 2. Explicit fallback test when dot is unavailable
    fallback = compute_petri_net_layout(
        disc.net,
        disc.initial_marking,
        disc.final_marking,
        activity_frequencies=disc.activity_frequencies,
        dot_executable="",
    )
    assert fallback.used_graphviz is False
    assert fallback.warning is not None
    assert "fallback" in fallback.warning.lower()
    assert len(fallback.nodes) == disc.place_count + disc.transition_count
    assert len(fallback.edges) == disc.arc_count


def test_simulator_fires_to_final_marking_without_mutating_model() -> None:
    ctx = _branching_log()
    disc = discover_alpha(ctx)

    im_snapshot = copy(disc.initial_marking)
    fm_snapshot = copy(disc.final_marking)

    sim = PetriNetSimulator(disc.net, disc.initial_marking, disc.final_marking)
    assert sim.is_final_marking_reached() is False
    assert sim.is_deadlock() is False

    enabled_start = sim.get_enabled_transition_names()
    assert len(enabled_start) >= 1

    # Invalid firing must raise ValueError
    with pytest.raises(ValueError, match="not found"):
        sim.fire_transition("NON_EXISTENT_TRANSITION")

    # Auto-step to final marking (bounded steps)
    steps = 0
    while not sim.is_final_marking_reached() and steps < 15:
        step = sim.step_auto()
        assert step is not None
        steps += 1

    assert sim.is_final_marking_reached() is True
    assert len(sim.firing_history) == steps

    # Original model markings must remain 100% untouched
    assert disc.initial_marking == im_snapshot
    assert disc.final_marking == fm_snapshot

    # Reset restores initial marking and clears history
    sim.reset()
    assert sim.current_marking == im_snapshot
    assert sim.firing_history == []
    assert sim.is_final_marking_reached() is False
