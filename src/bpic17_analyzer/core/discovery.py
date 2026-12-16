"""Process discovery engine (F09) using official PM4Py Alpha and Inductive miners."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Literal

import pm4py

from bpic17_analyzer.core.constants import ACTIVITY_COL
from bpic17_analyzer.core.models import LogContext

DiscoveryAlgorithm = Literal["alpha", "heuristics", "inductive"]


@dataclass(frozen=True)
class DiscoveryResult:
    """Discovered Petri net model, markings, structure counts, and exclusive runtime metadata."""

    algorithm: DiscoveryAlgorithm
    algorithm_label: str
    parameters: dict[str, Any]
    net: Any
    initial_marking: Any
    final_marking: Any
    discovery_time_seconds: float
    evaluated_case_count: int
    evaluated_event_count: int
    is_filtered_subset: bool
    filter_description: str
    pm4py_version: str
    place_count: int
    transition_count: int
    silent_transition_count: int
    arc_count: int
    activity_frequencies: dict[str, int] = field(default_factory=dict)

    @property
    def visible_transition_count(self) -> int:
        return max(0, int(self.transition_count) - int(self.silent_transition_count))


def discover_alpha(
    log_ctx: LogContext,
    *,
    is_filtered: bool = False,
    filter_desc: str = "Full Log",
) -> DiscoveryResult:
    """Discover a Petri net using PM4Py default Alpha Miner on log_ctx.events_df."""
    _validate_non_empty_log(log_ctx)
    events_df = log_ctx.events_df

    t0 = time.perf_counter()
    net, initial_marking, final_marking = pm4py.discover_petri_net_alpha(events_df)
    discovery_time = time.perf_counter() - t0

    return _build_discovery_result(
        algorithm="alpha",
        algorithm_label="Alpha Miner (Default)",
        parameters={},
        net=net,
        initial_marking=initial_marking,
        final_marking=final_marking,
        discovery_time_seconds=discovery_time,
        log_ctx=log_ctx,
        is_filtered=is_filtered,
        filter_desc=filter_desc,
    )


def discover_heuristics(
    log_ctx: LogContext,
    *,
    is_filtered: bool = False,
    filter_desc: str = "Full Log",
    dependency_threshold: float = 0.5,
    and_threshold: float = 0.65,
    loop_two_threshold: float = 0.5,
) -> DiscoveryResult:
    """Discover a Petri net using PM4Py Heuristics Miner with default parameters."""
    _validate_non_empty_log(log_ctx)
    events_df = log_ctx.events_df

    t0 = time.perf_counter()
    net, initial_marking, final_marking = pm4py.discover_petri_net_heuristics(
        events_df,
        dependency_threshold=dependency_threshold,
        and_threshold=and_threshold,
        loop_two_threshold=loop_two_threshold,
    )
    discovery_time = time.perf_counter() - t0

    return _build_discovery_result(
        algorithm="heuristics",
        algorithm_label="Heuristics Miner (Default)",
        parameters={
            "dependency_threshold": float(dependency_threshold),
            "and_threshold": float(and_threshold),
            "loop_two_threshold": float(loop_two_threshold),
        },
        net=net,
        initial_marking=initial_marking,
        final_marking=final_marking,
        discovery_time_seconds=discovery_time,
        log_ctx=log_ctx,
        is_filtered=is_filtered,
        filter_desc=filter_desc,
    )


def discover_inductive(
    log_ctx: LogContext,
    *,
    is_filtered: bool = False,
    filter_desc: str = "Full Log",
    noise_threshold: float = 0.0,
) -> DiscoveryResult:
    """Discover a Petri net using PM4Py Inductive Miner (default baseline noise_threshold=0.0)."""
    _validate_non_empty_log(log_ctx)
    events_df = log_ctx.events_df

    t0 = time.perf_counter()
    net, initial_marking, final_marking = pm4py.discover_petri_net_inductive(
        events_df,
        noise_threshold=noise_threshold,
    )
    discovery_time = time.perf_counter() - t0

    return _build_discovery_result(
        algorithm="inductive",
        algorithm_label=f"Inductive Miner (noise_threshold={noise_threshold})",
        parameters={"noise_threshold": float(noise_threshold)},
        net=net,
        initial_marking=initial_marking,
        final_marking=final_marking,
        discovery_time_seconds=discovery_time,
        log_ctx=log_ctx,
        is_filtered=is_filtered,
        filter_desc=filter_desc,
    )


def _validate_non_empty_log(log_ctx: LogContext) -> None:
    if log_ctx.events_df.empty or log_ctx.case_summary_df.empty:
        raise ValueError(
            "Cannot run process discovery on an empty event log (0 retained cases)."
        )


def _build_discovery_result(
    *,
    algorithm: DiscoveryAlgorithm,
    algorithm_label: str,
    parameters: dict[str, Any],
    net: Any,
    initial_marking: Any,
    final_marking: Any,
    discovery_time_seconds: float,
    log_ctx: LogContext,
    is_filtered: bool,
    filter_desc: str,
) -> DiscoveryResult:
    vc = log_ctx.events_df[ACTIVITY_COL].value_counts(dropna=False)
    activity_freqs = {str(act): int(cnt) for act, cnt in vc.items()}

    silent_count = sum(1 for t in net.transitions if t.label is None)

    return DiscoveryResult(
        algorithm=algorithm,
        algorithm_label=algorithm_label,
        parameters=dict(parameters),
        net=net,
        initial_marking=initial_marking,
        final_marking=final_marking,
        discovery_time_seconds=float(discovery_time_seconds),
        evaluated_case_count=int(len(log_ctx.case_summary_df)),
        evaluated_event_count=int(len(log_ctx.events_df)),
        is_filtered_subset=bool(is_filtered),
        filter_description=filter_desc if filter_desc.strip() else "Full Log",
        pm4py_version=str(pm4py.__version__),
        place_count=int(len(net.places)),
        transition_count=int(len(net.transitions)),
        silent_transition_count=int(silent_count),
        arc_count=int(len(net.arcs)),
        activity_frequencies=activity_freqs,
    )
