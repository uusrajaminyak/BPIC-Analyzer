"""Domain constants, XES attribute names, and target activity identifiers."""

from __future__ import annotations

# Mandatory XES event-log columns
CASE_ID_COL = "case:concept:name"
ACTIVITY_COL = "concept:name"
TIMESTAMP_COL = "time:timestamp"
REQUIRED_COLUMNS: tuple[str, ...] = (CASE_ID_COL, ACTIVITY_COL, TIMESTAMP_COL)

# Optional XES event-log columns used by Exercises 11.15 and 11.18
LIFECYCLE_COL = "lifecycle:transition"
RESOURCE_COL = "org:resource"
OPTIONAL_COLUMNS: tuple[str, ...] = (LIFECYCLE_COL, RESOURCE_COL)

# Internal deterministic physical-order tie-breaker & original-timezone preservation columns
ORIGINAL_ORDER_COL = "_original_order"
LOCAL_TIMESTAMP_COL = "_local_timestamp"
TZ_OFFSET_COL = "_tz_offset"
INTERNAL_COLUMNS: tuple[str, ...] = (
    ORIGINAL_ORDER_COL,
    LOCAL_TIMESTAMP_COL,
    TZ_OFFSET_COL,
)

# Time unit conversion
SECONDS_PER_DAY = 86400.0

# Target activity and lifecycle names (matched case-insensitively with trimming)
ACT_O_ACCEPTED = "O_Accepted"
ACT_O_REFUSED = "O_Refused"
ACT_O_CANCELLED = "O_Cancelled"
ACT_W_ASSESS_FRAUD = "W_Assess Potential Fraud"
LIFECYCLE_COMPLETE = "complete"

# Resource values explicitly treated as missing/unidentified in Exercise 11.18
INVALID_RESOURCE_TOKENS: frozenset[str] = frozenset({"", "unknown"})

# Supported XES extensions
SUPPORTED_EXTENSIONS: tuple[str, ...] = (".xes", ".xes.gz")
