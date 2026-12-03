"""Step 0 Preflight script: inspect Sepsis Cases XES log and PM4Py discovery/evaluation APIs."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pm4py

# Ensure src/ is importable even if launched directly
_REPO_ROOT = Path(__file__).resolve().parent.parent
_SRC_DIR = _REPO_ROOT / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from bpic17_analyzer.core.constants import (
    ACTIVITY_COL,
    CASE_ID_COL,
    ORIGINAL_ORDER_COL,
    TIMESTAMP_COL,
)


def _check_graphviz() -> None:
    print("--- Graphviz Check ---")
    dot_path = shutil.which("dot")
    if dot_path is None:
        win_default = Path(r"C:\Program Files\Graphviz\bin\dot.exe")
        if win_default.exists():
            dot_path = str(win_default)
            print(f"dot not in PATH, found at: {dot_path}")
        else:
            print("dot NOT found in PATH or C:\\Program Files\\Graphviz\\bin\\dot.exe")
            return
    else:
        print(f"dot found in PATH: {dot_path}")

    proc = subprocess.run([dot_path, "-V"], capture_output=True, text=True, check=False)
    ver = (proc.stderr or proc.stdout).strip()
    print(f"dot -V output: {ver}")


def _inspect_model_and_evaluation(
    label: str,
    events_df: pd.DataFrame,
    discover_fn,
) -> None:
    print(f"\n=== Discovery & Evaluation Smoke Test: {label} ===")
    t0 = time.perf_counter()
    net, im, fm = discover_fn(events_df)
    disc_sec = time.perf_counter() - t0

    places = len(net.places)
    transitions = len(net.transitions)
    silent = sum(1 for t in net.transitions if t.label is None)
    arcs = len(net.arcs)
    print(f"discovery_time_seconds: {disc_sec:.4f}s")
    print(
        f"Structure: places={places}, transitions={transitions} "
        f"(labeled={transitions - silent}, silent_tau={silent}), arcs={arcs}"
    )
    print(f"Initial marking: {dict(im)} | Final marking: {dict(fm)}")

    # 1. check_soundness
    print("\n[pm4py.check_soundness]")
    try:
        t_s = time.perf_counter()
        raw_sound = pm4py.check_soundness(net, im, fm)
        dur_s = time.perf_counter() - t_s
        print(f"  return type: {type(raw_sound).__name__} (elapsed {dur_s:.4f}s)")
        if isinstance(raw_sound, tuple):
            is_sound = bool(raw_sound[0])
            diag = raw_sound[1] if len(raw_sound) > 1 else None
            diag_keys = list(diag.keys()) if isinstance(diag, dict) else type(diag).__name__
            print(f"  unpacked[0] (is_sound): {is_sound}")
            print(f"  unpacked[1] type/keys: {type(diag).__name__} / {diag_keys}")
        else:
            print(f"  value: {raw_sound!r}")
    except Exception as exc:
        print(f"  N/A (Exception {type(exc).__name__}: {exc})")

    # 2. fitness_token_based_replay
    print("\n[pm4py.fitness_token_based_replay]")
    try:
        t_f = time.perf_counter()
        res_fit = pm4py.fitness_token_based_replay(events_df, net, im, fm)
        dur_f = time.perf_counter() - t_f
        print(f"  return type: {type(res_fit).__name__} (elapsed {dur_f:.4f}s)")
        print(f"  value: {res_fit}")
    except Exception as exc:
        print(f"  N/A (Exception {type(exc).__name__}: {exc})")

    # 3. precision_token_based_replay
    print("\n[pm4py.precision_token_based_replay]")
    try:
        t_p = time.perf_counter()
        res_prec = pm4py.precision_token_based_replay(events_df, net, im, fm)
        dur_p = time.perf_counter() - t_p
        print(f"  return type: {type(res_prec).__name__} (elapsed {dur_p:.4f}s)")
        print(f"  value: {res_prec!r}")
    except Exception as exc:
        print(f"  N/A (Exception {type(exc).__name__}: {exc})")

    # 4. generalization_tbr
    print("\n[pm4py.generalization_tbr]")
    try:
        t_g = time.perf_counter()
        res_gen = pm4py.generalization_tbr(events_df, net, im, fm)
        dur_g = time.perf_counter() - t_g
        print(f"  return type: {type(res_gen).__name__} (elapsed {dur_g:.4f}s)")
        print(f"  value: {res_gen!r}")
    except Exception as exc:
        print(f"  N/A (Exception {type(exc).__name__}: {exc})")

    # 5. simplicity_petri_net
    print("\n[pm4py.simplicity_petri_net]")
    try:
        t_sim = time.perf_counter()
        res_sim = pm4py.simplicity_petri_net(net, im, fm)
        dur_sim = time.perf_counter() - t_sim
        print(f"  return type: {type(res_sim).__name__} (elapsed {dur_sim:.4f}s)")
        print(f"  value: {res_sim!r}")
    except Exception as exc:
        print(f"  N/A (Exception {type(exc).__name__}: {exc})")


def inspect_sepsis_and_pm4py(xes_path: Path) -> None:
    print(f"PM4Py version: {pm4py.__version__}")
    print(f"pandas version: {pd.__version__}")
    print(f"numpy version: {np.__version__}")
    _check_graphviz()

    if not xes_path.exists():
        print(f"\nERROR: XES file not found: {xes_path}", file=sys.stderr)
        sys.exit(1)

    print(f"\n--- Reading XES Log: {xes_path} ---")
    t_load = time.perf_counter()
    raw_obj = pm4py.read_xes(str(xes_path))
    raw_df = raw_obj if isinstance(raw_obj, pd.DataFrame) else pm4py.convert_to_dataframe(raw_obj)
    print(f"Read time: {time.perf_counter() - t_load:.4f}s")

    print(f"\n--- Basic Dimensions ---")
    print(f"Total events: {len(raw_df):,}")
    if CASE_ID_COL in raw_df.columns:
        print(f"Total unique cases: {raw_df[CASE_ID_COL].nunique(dropna=False):,}")

    print(f"\n--- Available Columns and Dtypes ({len(raw_df.columns)} columns) ---")
    for col in raw_df.columns:
        print(f"  {col}: {raw_df[col].dtype}")

    print(f"\n--- Timestamp Inspection ({TIMESTAMP_COL}) ---")
    print(f"Raw dtype: {raw_df[TIMESTAMP_COL].dtype}")
    ts_utc = pd.to_datetime(raw_df[TIMESTAMP_COL], utc=True, format="mixed")
    print(f"Normalized UTC dtype: {ts_utc.dtype}")
    print(f"Null timestamps: {int(ts_utc.isna().sum())}")
    print(f"Min timestamp (UTC): {ts_utc.min()}")
    print(f"Max timestamp (UTC): {ts_utc.max()}")

    print(f"\n--- Unique Activities ({ACTIVITY_COL}) ---")
    vc = raw_df[ACTIVITY_COL].value_counts(dropna=False)
    print(f"Unique activity count: {len(vc)}")
    for act, cnt in vc.items():
        print(f"  {act!r}: {int(cnt):,}")

    # Canonical preprocessing identical to core/loader.py
    events_df = raw_df.copy()
    events_df[CASE_ID_COL] = events_df[CASE_ID_COL].astype(str).str.strip()
    events_df[ACTIVITY_COL] = events_df[ACTIVITY_COL].astype(str).str.strip()
    events_df[TIMESTAMP_COL] = ts_utc
    events_df[ORIGINAL_ORDER_COL] = np.arange(len(events_df), dtype=np.int64)
    events_df = events_df.sort_values(
        by=[CASE_ID_COL, TIMESTAMP_COL, ORIGINAL_ORDER_COL],
        kind="mergesort",
    ).reset_index(drop=True)

    _inspect_model_and_evaluation(
        "Alpha Miner (Default)",
        events_df,
        lambda df: pm4py.discover_petri_net_alpha(df),
    )
    _inspect_model_and_evaluation(
        "Inductive Miner (noise_threshold=0.0)",
        events_df,
        lambda df: pm4py.discover_petri_net_inductive(df, noise_threshold=0.0),
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inspect Sepsis Cases XES log and PM4Py discovery/evaluation API return types."
    )
    parser.add_argument(
        "xes_path",
        nargs="?",
        default=os.environ.get("SEPSIS_XES_PATH", ""),
        help="Path to Sepsis Cases .xes or .xes.gz file (or set SEPSIS_XES_PATH).",
    )
    args = parser.parse_args()
    if not args.xes_path:
        print(
            "Usage: python scripts/inspect_sepsis_and_pm4py.py <path_to_sepsis.xes[.gz]>",
            file=sys.stderr,
        )
        sys.exit(2)
    inspect_sepsis_and_pm4py(Path(args.xes_path))


if __name__ == "__main__":
    main()
