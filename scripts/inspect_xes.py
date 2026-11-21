"""Preflight inspection script for the local BPIC17 XES event log."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pm4py


DEFAULT_XES_PATH = Path(r"E:\Semester 5\Datmin\BPI Challenge 2017.xes.gz")


def inspect_xes(xes_path: Path) -> None:
    if not xes_path.exists():
        print(f"ERROR: File not found: {xes_path}", file=sys.stderr)
        sys.exit(1)

    print(f"Inspecting XES file: {xes_path}")
    raw_df = pm4py.read_xes(str(xes_path))
    if not isinstance(raw_df, pd.DataFrame):
        raw_df = pm4py.convert_to_dataframe(raw_df)

    print(f"\n--- Basic Dimensions ---")
    print(f"Total events (rows): {len(raw_df):,}")
    if "case:concept:name" in raw_df.columns:
        print(f"Total unique cases: {raw_df['case:concept:name'].nunique(dropna=False):,}")

    print(f"\n--- Columns and Dtypes ---")
    for col in raw_df.columns:
        print(f"  {col}: {raw_df[col].dtype}")

    ts_col = "time:timestamp"
    print(f"\n--- Timestamp Column ({ts_col}) ---")
    if ts_col in raw_df.columns:
        print(f"Raw dtype: {raw_df[ts_col].dtype}")
        ts_utc = pd.to_datetime(raw_df[ts_col], utc=True, format="mixed")
        print(f"Normalized UTC dtype: {ts_utc.dtype}")
        print(f"Null timestamps: {int(ts_utc.isna().sum())}")
        print(f"Min timestamp (UTC): {ts_utc.min()}")
        print(f"Max timestamp (UTC): {ts_utc.max()}")
    else:
        print("MISSING time:timestamp column!")
        ts_utc = pd.Series(dtype="datetime64[ns, UTC]")

    print(f"\n--- Unique concept:name Values ---")
    if "concept:name" in raw_df.columns:
        vc = raw_df["concept:name"].value_counts(dropna=False)
        print(f"Count of unique values: {len(vc)}")
        for val, cnt in vc.items():
            print(f"  {val!r}: {int(cnt):,}")
    else:
        print("MISSING concept:name column!")

    print(f"\n--- Unique lifecycle:transition Values ---")
    if "lifecycle:transition" in raw_df.columns:
        vc = raw_df["lifecycle:transition"].value_counts(dropna=False)
        print(f"Count of unique values: {len(vc)}")
        for val, cnt in vc.items():
            print(f"  {val!r}: {int(cnt):,}")
    else:
        print("MISSING lifecycle:transition column!")

    print(f"\n--- org:resource Quality & Cardinality ---")
    if "org:resource" in raw_df.columns:
        res = raw_df["org:resource"]
        na_count = int(res.isna().sum())
        non_na = res.dropna().astype(str)
        empty_ws_count = int((non_na.str.strip() == "").sum())
        unknown_exact_count = int((non_na == "UNKNOWN").sum())
        unknown_ci_count = int((non_na.str.strip().str.lower() == "unknown").sum())
        unique_total = int(res.nunique(dropna=False))
        valid_mask = res.notna() & (res.astype(str).str.strip() != "") & (
            res.astype(str).str.strip().str.lower() != "unknown"
        )
        print(f"Unique org:resource values (including NaN/UNKNOWN if present): {unique_total}")
        print(f"Missing (NaN/None) count: {na_count:,}")
        print(f"Empty/whitespace string count: {empty_ws_count:,}")
        print(f'Exact "UNKNOWN" count: {unknown_exact_count:,}')
        print(f'Case-insensitive "unknown" (trimmed) count: {unknown_ci_count:,}')
        print(f"Valid identified resource events: {int(valid_mask.sum()):,}")
    else:
        print("MISSING org:resource column!")

    print(f"\n--- Identical-Timestamp Tie Analysis ---")
    if {"case:concept:name", "concept:name", "time:timestamp"}.issubset(raw_df.columns):
        df = pd.DataFrame(
            {
                "case_id": raw_df["case:concept:name"].astype(str).str.strip(),
                "activity": raw_df["concept:name"].astype(str).str.strip(),
                "ts": ts_utc,
                "_original_order": np.arange(len(raw_df), dtype=np.int64),
            }
        )
        df = df.sort_values(
            by=["case_id", "ts", "_original_order"],
            kind="mergesort",
        ).reset_index(drop=True)

        # 1. Endpoint timestamp ties
        max_ts_per_case = df.groupby("case_id", sort=False)["ts"].transform("max")
        at_end_mask = df["ts"] == max_ts_per_case
        end_ties_counts = df[at_end_mask].groupby("case_id", sort=False).size()
        tied_end_cases = end_ties_counts[end_ties_counts > 1]
        print(f"Cases with >= 2 events sharing the max (end) timestamp: {len(tied_end_cases):,}")

        if len(tied_end_cases) > 0:
            tied_end_rows = df[at_end_mask & df["case_id"].isin(tied_end_cases.index)]
            distinct_end_acts = tied_end_rows.groupby("case_id", sort=False)["activity"].nunique()
            diff_act_end_cases = distinct_end_acts[distinct_end_acts > 1]
            print(
                f"Cases with end-timestamp tie AND different activities at max timestamp: "
                f"{len(diff_act_end_cases):,}"
            )
            has_cancel_at_tie = tied_end_rows[
                tied_end_rows["activity"].str.lower() == "o_cancelled"
            ]["case_id"].nunique()
            last_per_case = df.groupby("case_id", sort=False).tail(1)
            cancel_as_canonical_end = (
                last_per_case["activity"].str.lower() == "o_cancelled"
            ).sum()
            print(
                f"End-tied cases where O_Cancelled is among tied max-timestamp events: "
                f"{int(has_cancel_at_tie):,}"
            )
            print(
                f"Cases where canonical last event is O_Cancelled: "
                f"{int(cancel_as_canonical_end):,}"
            )

        # 2. Ties between O_Cancelled and O_Accepted
        act_lower = df["activity"].str.lower()
        cancels = df[act_lower == "o_cancelled"][["case_id", "ts", "_original_order"]]
        accepts = df[act_lower == "o_accepted"][["case_id", "ts", "_original_order"]]
        same_ts_pairs = cancels.merge(
            accepts,
            on=["case_id", "ts"],
            suffixes=("_cancel", "_accept"),
        )
        print(
            f"Events where O_Cancelled and O_Accepted share identical timestamp in same case: "
            f"{len(same_ts_pairs):,} pairs across {same_ts_pairs['case_id'].nunique():,} cases"
        )
        if len(same_ts_pairs) > 0:
            cancel_before_accept = (
                same_ts_pairs["_original_order_cancel"]
                < same_ts_pairs["_original_order_accept"]
            ).sum()
            accept_before_cancel = (
                same_ts_pairs["_original_order_accept"]
                < same_ts_pairs["_original_order_cancel"]
            ).sum()
            print(
                f"  Among same-timestamp pairs: O_Cancelled before O_Accepted = {int(cancel_before_accept)}, "
                f"O_Accepted before O_Cancelled = {int(accept_before_cancel)}"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect a local XES event log.")
    parser.add_argument(
        "xes_path",
        nargs="?",
        default=str(DEFAULT_XES_PATH),
        help="Path to the .xes or .xes.gz file.",
    )
    args = parser.parse_args()
    inspect_xes(Path(args.xes_path))


if __name__ == "__main__":
    main()
