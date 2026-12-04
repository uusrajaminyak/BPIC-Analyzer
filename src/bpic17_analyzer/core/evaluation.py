"""Petri net correctness (soundness) and 4-dimension quality evaluation engine (F11 & F12)."""

from __future__ import annotations

import math
import multiprocessing
import threading
import time
import warnings
from dataclasses import dataclass
from typing import Any, Literal

import pm4py

from bpic17_analyzer.core.constants import ACTIVITY_COL, CASE_ID_COL, TIMESTAMP_COL
from bpic17_analyzer.core.discovery import DiscoveryResult
from bpic17_analyzer.core.models import LogContext

MetricStatus = Literal["OK", "N/A"]
SoundnessStatus = Literal["Sound", "Not Sound", "N/A"]


@dataclass(frozen=True)
class MetricValue:
    """Single quality dimension measurement with explicit OK / N/A status (never fake 0)."""

    name: str
    value: float | None
    status: MetricStatus
    detail: str
    error_message: str | None = None


@dataclass(frozen=True)
class SoundnessResult:
    """Soundness check outcome with safe tuple unpacking and technical diagnostics."""

    status: SoundnessStatus
    diagnostics_summary: str
    raw_diagnostics: Any = None
    error_message: str | None = None


@dataclass(frozen=True)
class EvaluationResult:
    """Complete F11 soundness and F12 4-dimension quality evaluation for one discovered model."""

    algorithm_label: str
    pm4py_version: str
    evaluated_case_count: int
    evaluated_event_count: int
    soundness: SoundnessResult
    fitness: MetricValue
    precision: MetricValue
    generalization: MetricValue
    simplicity: MetricValue
    evaluation_time_seconds: float


def _soundness_worker_entry(net: Any, im: Any, fm: Any, result_queue: Any) -> None:
    """Subprocess entry point for bounded-time pm4py.check_soundness execution."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            raw_res = pm4py.check_soundness(net, im, fm)
        if isinstance(raw_res, tuple):
            is_sound = bool(raw_res[0])
            diag = raw_res[1] if len(raw_res) > 1 else None
            diag_summary = _format_soundness_diagnostics(is_sound, diag)
            result_queue.put(("ok", is_sound, diag_summary))
        elif isinstance(raw_res, bool):
            result_queue.put(("ok", raw_res, _format_soundness_diagnostics(raw_res, None)))
        else:
            result_queue.put(
                ("err", f"Unexpected return type from check_soundness: {type(raw_res).__name__}")
            )
    except Exception as exc:
        result_queue.put(("err", f"{type(exc).__name__}: {exc}"))


def _metrics_worker_entry(
    slim_events_df: Any,
    net: Any,
    im: Any,
    fm: Any,
    result_queue: Any,
) -> None:
    """Subprocess entry point for GIL-free F12 quality metrics evaluation."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fitness = _evaluate_fitness(slim_events_df, net, im, fm)
            precision = _evaluate_precision(slim_events_df, net, im, fm)
            generalization = _evaluate_generalization(slim_events_df, net, im, fm)
            simplicity = _evaluate_simplicity(net, im, fm)
        result_queue.put(("ok", fitness, precision, generalization, simplicity))
    except Exception as exc:
        result_queue.put(("err", f"{type(exc).__name__}: {exc}"))


def _evaluate_quality_metrics_subprocess(
    events_df: Any,
    net: Any,
    im: Any,
    fm: Any,
) -> tuple[MetricValue, MetricValue, MetricValue, MetricValue]:
    """Run all 4 quality metrics in an isolated OS process so PySide6 GUI never suffers GIL lag."""
    slim_cols = [c for c in (CASE_ID_COL, ACTIVITY_COL, TIMESTAMP_COL) if c in events_df.columns]
    slim_df = events_df[slim_cols].copy() if slim_cols else events_df

    ctx = multiprocessing.get_context("spawn")
    queue = ctx.Queue()
    proc = ctx.Process(
        target=_metrics_worker_entry,
        args=(slim_df, net, im, fm, queue),
        daemon=True,
    )
    proc.start()
    proc.join()

    if not queue.empty():
        payload = queue.get_nowait()
        if payload[0] == "ok":
            return payload[1], payload[2], payload[3], payload[4]
        err_msg = str(payload[1])
    else:
        err_msg = "Quality metrics worker process exited without returning a result."

    def _na(name: str, detail: str) -> MetricValue:
        return MetricValue(
            name=name,
            value=None,
            status="N/A",
            detail=detail,
            error_message=err_msg,
        )

    return (
        _na("Fitness (Token-Based Replay)", "Replay fidelity (log_fitness)"),
        _na("Precision (Token-Based Replay)", "Avoids unobserved behavior"),
        _na("Generalization (TBR)", "Reliability on unseen traces"),
        _na("Simplicity (Petri Net)", "Inverse arc-degree compactness"),
    )


def evaluate_soundness(
    net: Any,
    initial_marking: Any,
    final_marking: Any,
    *,
    timeout_seconds: float | None = None,
) -> SoundnessResult:
    """Run official pm4py.check_soundness with defensive tuple unpacking and optional timeout."""
    if timeout_seconds is not None and timeout_seconds > 0:
        return _evaluate_soundness_subprocess(net, initial_marking, final_marking, timeout_seconds)

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            raw_res = pm4py.check_soundness(net, initial_marking, final_marking)
        return _unpack_soundness_response(raw_res)
    except Exception as exc:
        err_msg = f"{type(exc).__name__}: {exc}"
        return SoundnessResult(
            status="N/A",
            diagnostics_summary=f"Soundness check failed: {err_msg}",
            raw_diagnostics=None,
            error_message=err_msg,
        )


def evaluate_model(
    log_ctx: LogContext,
    discovery: DiscoveryResult,
    *,
    soundness_timeout_seconds: float | None = None,
    use_subprocess_for_metrics: bool = False,
) -> EvaluationResult:
    """Evaluate soundness (F11) and all 4 quality dimensions (F12) in isolated try/except blocks.

    When ``soundness_timeout_seconds`` is positive, the isolated WOFLAN subprocess runs
    concurrently with the 4 quality dimensions. When ``use_subprocess_for_metrics`` is True,
    the 4 quality dimensions also execute in an isolated OS process so the desktop GUI thread
    never experiences Python GIL lag while evaluating large Petri nets.
    """
    t0 = time.perf_counter()
    events_df = log_ctx.events_df
    net = discovery.net
    im = discovery.initial_marking
    fm = discovery.final_marking

    soundness_holder: list[SoundnessResult] = []
    soundness_thread: threading.Thread | None = None

    if soundness_timeout_seconds is not None and soundness_timeout_seconds > 0:

        def _run_soundness_bg() -> None:
            soundness_holder.append(
                evaluate_soundness(
                    net,
                    im,
                    fm,
                    timeout_seconds=soundness_timeout_seconds,
                )
            )

        soundness_thread = threading.Thread(target=_run_soundness_bg, daemon=True)
        soundness_thread.start()
        soundness: SoundnessResult | None = None
    else:
        soundness = evaluate_soundness(net, im, fm, timeout_seconds=None)

    if use_subprocess_for_metrics:
        fitness, precision, generalization, simplicity = _evaluate_quality_metrics_subprocess(
            events_df, net, im, fm
        )
    else:
        fitness = _evaluate_fitness(events_df, net, im, fm)
        precision = _evaluate_precision(events_df, net, im, fm)
        generalization = _evaluate_generalization(events_df, net, im, fm)
        simplicity = _evaluate_simplicity(net, im, fm)

    if soundness_thread is not None:
        soundness_thread.join()
        if soundness_holder:
            soundness = soundness_holder[0]
        else:
            err_msg = "Soundness worker thread exited without returning a result."
            soundness = SoundnessResult(
                status="N/A",
                diagnostics_summary=err_msg,
                raw_diagnostics=None,
                error_message=err_msg,
            )

    assert soundness is not None
    elapsed = time.perf_counter() - t0
    return EvaluationResult(
        algorithm_label=discovery.algorithm_label,
        pm4py_version=str(pm4py.__version__),
        evaluated_case_count=int(len(log_ctx.case_summary_df)),
        evaluated_event_count=int(len(events_df)),
        soundness=soundness,
        fitness=fitness,
        precision=precision,
        generalization=generalization,
        simplicity=simplicity,
        evaluation_time_seconds=float(elapsed),
    )


def _evaluate_soundness_subprocess(
    net: Any,
    im: Any,
    fm: Any,
    timeout_seconds: float,
) -> SoundnessResult:
    ctx = multiprocessing.get_context("spawn")
    queue = ctx.Queue()
    proc = ctx.Process(
        target=_soundness_worker_entry,
        args=(net, im, fm, queue),
        daemon=True,
    )
    proc.start()
    proc.join(timeout=timeout_seconds)

    if proc.is_alive():
        proc.terminate()
        proc.join(timeout=2.0)
        err_msg = (
            f"TimeoutError: pm4py.check_soundness (WOFLAN) exceeded {timeout_seconds:.0f}s "
            "due to state-space / invariant complexity on this Petri net."
        )
        return SoundnessResult(
            status="N/A",
            diagnostics_summary=err_msg,
            raw_diagnostics=None,
            error_message=err_msg,
        )

    if not queue.empty():
        tag = queue.get_nowait()
        if tag[0] == "ok":
            is_sound = bool(tag[1])
            diag_summary = str(tag[2])
            return SoundnessResult(
                status="Sound" if is_sound else "Not Sound",
                diagnostics_summary=diag_summary,
                raw_diagnostics=None,
                error_message=None,
            )
        err_msg = str(tag[1])
        return SoundnessResult(
            status="N/A",
            diagnostics_summary=f"Soundness check failed: {err_msg}",
            raw_diagnostics=None,
            error_message=err_msg,
        )

    err_msg = "Soundness worker exited without returning a result."
    return SoundnessResult(
        status="N/A",
        diagnostics_summary=err_msg,
        raw_diagnostics=None,
        error_message=err_msg,
    )


def _unpack_soundness_response(raw_res: Any) -> SoundnessResult:
    if isinstance(raw_res, tuple):
        if len(raw_res) == 0:
            raise ValueError("pm4py.check_soundness returned an empty tuple.")
        is_sound = bool(raw_res[0])
        diag = raw_res[1] if len(raw_res) > 1 else None
    elif isinstance(raw_res, bool):
        is_sound = raw_res
        diag = None
    else:
        raise TypeError(
            f"Unexpected return type from pm4py.check_soundness: {type(raw_res).__name__}"
        )

    status: SoundnessStatus = "Sound" if is_sound else "Not Sound"
    summary = _format_soundness_diagnostics(is_sound, diag)
    return SoundnessResult(
        status=status,
        diagnostics_summary=summary,
        raw_diagnostics=diag,
        error_message=None,
    )


def _format_soundness_diagnostics(is_sound: bool, diag: Any) -> str:
    if diag is None:
        return (
            "Model verified as a sound workflow net by WOFLAN."
            if is_sound
            else "Model is not a sound workflow net according to WOFLAN."
        )

    if isinstance(diag, dict):
        messages: list[str] = []
        for key, val in diag.items():
            key_name = str(getattr(key, "value", key))
            if key_name == "diagnostic_messages":
                if isinstance(val, (list, tuple, set)):
                    messages.extend(str(item) for item in val if str(item).strip())
                elif val:
                    messages.append(str(val))
            elif key_name == "dead_tasks" and val:
                messages.append(f"Dead tasks: {len(val)}")
            elif key_name == "uncovered_places_s_component" and val:
                messages.append(f"Uncovered places in S-components: {len(val)}")

        if messages:
            return " | ".join(messages)

        key_names = [str(getattr(k, "value", k)) for k in diag.keys()]
        prefix = "Sound WF-net" if is_sound else "Not Sound WF-net"
        return f"{prefix}. WOFLAN diagnostic keys: {', '.join(key_names)}."

    return str(diag)


def _validate_numeric_metric(name: str, raw_val: Any, detail: str) -> MetricValue:
    if raw_val is None:
        return MetricValue(
            name=name,
            value=None,
            status="N/A",
            detail=detail,
            error_message="PM4Py returned None.",
        )
    num = float(raw_val)
    if math.isnan(num) or math.isinf(num):
        return MetricValue(
            name=name,
            value=None,
            status="N/A",
            detail=detail,
            error_message=f"PM4Py returned non-finite value ({num}).",
        )
    return MetricValue(
        name=name,
        value=num,
        status="OK",
        detail=detail,
        error_message=None,
    )


def _evaluate_fitness(events_df: Any, net: Any, im: Any, fm: Any) -> MetricValue:
    name = "Fitness (Token-Based Replay)"
    try:
        res = pm4py.fitness_token_based_replay(events_df, net, im, fm)
        if isinstance(res, dict):
            log_fitness = res.get("log_fitness")
            avg_trace = res.get("average_trace_fitness")
            perc_fit = res.get("percentage_of_fitting_traces", res.get("perc_fit_traces"))
            parts: list[str] = ["log_fitness"]
            if avg_trace is not None:
                parts.append(f"avg_trace_fitness={float(avg_trace):.4f}")
            if perc_fit is not None:
                parts.append(f"fitting_traces={float(perc_fit):.2f}%")
            return _validate_numeric_metric(name, log_fitness, ", ".join(parts))
        return _validate_numeric_metric(name, res, "Token-based replay fitness")
    except Exception as exc:
        return MetricValue(
            name=name,
            value=None,
            status="N/A",
            detail="Measures how well the model reproduces observed traces in the event log.",
            error_message=f"{type(exc).__name__}: {exc}",
        )


def _evaluate_precision(events_df: Any, net: Any, im: Any, fm: Any) -> MetricValue:
    name = "Precision (Token-Based Replay)"
    detail = "Measures how well the model avoids allowing unobserved behavior."
    try:
        val = pm4py.precision_token_based_replay(events_df, net, im, fm)
        return _validate_numeric_metric(name, val, detail)
    except Exception as exc:
        return MetricValue(
            name=name,
            value=None,
            status="N/A",
            detail=detail,
            error_message=f"{type(exc).__name__}: {exc}",
        )


def _evaluate_generalization(events_df: Any, net: Any, im: Any, fm: Any) -> MetricValue:
    name = "Generalization (TBR)"
    detail = "Measures how reliably the model generalizes beyond the observed sample traces."
    try:
        val = pm4py.generalization_tbr(events_df, net, im, fm)
        return _validate_numeric_metric(name, val, detail)
    except Exception as exc:
        return MetricValue(
            name=name,
            value=None,
            status="N/A",
            detail=detail,
            error_message=f"{type(exc).__name__}: {exc}",
        )


def _evaluate_simplicity(net: Any, im: Any, fm: Any) -> MetricValue:
    name = "Simplicity (Petri Net)"
    detail = "Measures structural compactness based on inverse arc degree of the Petri net."
    try:
        val = pm4py.simplicity_petri_net(net, im, fm)
        return _validate_numeric_metric(name, val, detail)
    except Exception as exc:
        return MetricValue(
            name=name,
            value=None,
            status="N/A",
            detail=detail,
            error_message=f"{type(exc).__name__}: {exc}",
        )
