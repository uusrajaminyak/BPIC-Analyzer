"""Explicit data contracts shared across core, services, and UI layers."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd


@dataclass(frozen=True)
class LogValidationReport:
    """Validation and schema detection summary for an imported XES event log."""

    file_path: Path
    is_valid: bool
    has_lifecycle: bool
    has_resource: bool
    available_columns: list[str]
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class LogContext:
    """Read-only canonical representation of an imported event log."""

    file_path: Path
    events_df: pd.DataFrame
    case_summary_df: pd.DataFrame
    case_row_slices: dict[str, tuple[int, int]]
    validation: LogValidationReport


@dataclass(frozen=True)
class OverviewResult:
    """Summary metrics, activity frequencies, and process variants computed from a LogContext."""

    total_cases: int
    total_events: int
    min_timestamp: pd.Timestamp
    max_timestamp: pd.Timestamp
    mean_cycle_time_days: float
    median_cycle_time_days: float
    activity_frequency_df: pd.DataFrame
    variant_count: int = 0
    variants_df: pd.DataFrame = field(default_factory=pd.DataFrame)


@dataclass(frozen=True)
class AnalysisResult:
    """Uniform output contract for Exercises 11.7, 11.15, 11.18, and 11.22."""

    exercise_code: str
    title: str
    rule_description: str
    total_cases: int
    matched_case_count: int
    metrics: dict[str, Any]
    matched_cases_df: pd.DataFrame
    evidence_map: dict[str, list[int]]
    warnings: list[str] = field(default_factory=list)
