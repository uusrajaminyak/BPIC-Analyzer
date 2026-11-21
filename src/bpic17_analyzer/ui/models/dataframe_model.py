"""Virtualized QAbstractTableModel and QSortFilterProxyModel backed by pandas DataFrames."""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt
from PySide6.QtGui import QColor, QFont

from bpic17_analyzer.ui.theme import EVIDENCE_ROW_BG, EVIDENCE_ROW_FG, FONT_MONO_FAMILY


class DataFrameTableModel(QAbstractTableModel):
    """High-performance read-only table model wrapping a pandas DataFrame."""

    def __init__(
        self,
        df: pd.DataFrame | None = None,
        *,
        column_headers: dict[str, str] | None = None,
        hidden_columns: Iterable[str] = (),
        evidence_flag_column: str | None = None,
        monospace_columns: Iterable[str] = (),
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._full_df = pd.DataFrame()
        self._visible_columns: list[str] = []
        self._column_headers = dict(column_headers or {})
        self._hidden_columns = set(hidden_columns)
        self._evidence_flag_column = evidence_flag_column
        self._monospace_columns = set(monospace_columns)
        self._mono_font = QFont(FONT_MONO_FAMILY, 9)
        self._bold_font = QFont()
        self._bold_font.setBold(True)
        self._evidence_bg = QColor(EVIDENCE_ROW_BG)
        self._evidence_fg = QColor(EVIDENCE_ROW_FG)
        if df is not None:
            self.set_dataframe(df)

    def set_dataframe(
        self,
        df: pd.DataFrame,
        *,
        column_headers: dict[str, str] | None = None,
    ) -> None:
        self.beginResetModel()
        if column_headers is not None:
            self._column_headers = dict(column_headers)
        self._full_df = df.reset_index(drop=True) if df is not None else pd.DataFrame()
        self._visible_columns = [
            str(col) for col in self._full_df.columns if str(col) not in self._hidden_columns
        ]
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return int(len(self._full_df))

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._visible_columns)

    def column_name(self, col_idx: int) -> str | None:
        if 0 <= col_idx < len(self._visible_columns):
            return self._visible_columns[col_idx]
        return None

    def column_index(self, col_name: str) -> int:
        try:
            return self._visible_columns.index(col_name)
        except ValueError:
            return -1

    def cell_raw_value(self, row: int, col_name: str):
        if 0 <= row < len(self._full_df) and col_name in self._full_df.columns:
            return self._full_df.iloc[row][col_name]
        return None

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ):
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal and 0 <= section < len(self._visible_columns):
            col_name = self._visible_columns[section]
            return self._column_headers.get(col_name, col_name)
        if orientation == Qt.Orientation.Vertical:
            return section + 1
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row = index.row()
        col = index.column()
        if not (0 <= row < len(self._full_df) and 0 <= col < len(self._visible_columns)):
            return None

        col_name = self._visible_columns[col]
        value = self._full_df.iat[row, self._full_df.columns.get_loc(col_name)]

        is_evidence = False
        if (
            self._evidence_flag_column
            and self._evidence_flag_column in self._full_df.columns
        ):
            flag_val = self._full_df.iat[
                row, self._full_df.columns.get_loc(self._evidence_flag_column)
            ]
            is_evidence = bool(flag_val)

        if role == Qt.ItemDataRole.DisplayRole:
            return _format_display_value(col_name, value)

        if role == Qt.ItemDataRole.UserRole:
            return _sort_key_value(value)

        if role == Qt.ItemDataRole.ToolTipRole:
            return _format_tooltip_value(value)

        if role == Qt.ItemDataRole.TextAlignmentRole:
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        if role == Qt.ItemDataRole.BackgroundRole and is_evidence:
            return self._evidence_bg

        if role == Qt.ItemDataRole.ForegroundRole and is_evidence:
            return self._evidence_fg

        if role == Qt.ItemDataRole.FontRole:
            if col_name in self._monospace_columns:
                font = QFont(self._mono_font)
                if is_evidence:
                    font.setBold(True)
                return font
            if is_evidence:
                return self._bold_font

        return None


class CaseFilterProxyModel(QSortFilterProxyModel):
    """Numeric/timestamp-aware sort proxy with case-insensitive Case ID substring filtering."""

    def __init__(self, search_column_name: str = "case_id", parent=None) -> None:
        super().__init__(parent)
        self._search_column_name = search_column_name
        self._search_text = ""
        self.setSortRole(Qt.ItemDataRole.UserRole)
        self.setDynamicSortFilter(True)

    def set_search_text(self, text: str) -> None:
        self._search_text = text.strip().lower()
        self.invalidateFilter()

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        if not self._search_text:
            return True
        model = self.sourceModel()
        if not isinstance(model, DataFrameTableModel):
            return True
        val = model.cell_raw_value(source_row, self._search_column_name)
        if val is None:
            return False
        return self._search_text in str(val).lower()


def _format_display_value(col_name: str, value) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)) or value is pd.NaT:
        return "-"
    if isinstance(value, pd.Timestamp):
        ts_utc = value.tz_convert("UTC") if value.tzinfo else value.tz_localize("UTC")
        return ts_utc.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3] + "Z"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, float):
        if "percentage" in col_name:
            return f"{value:.2f}%"
        if "days" in col_name or "duration" in col_name:
            return f"{value:.2f}"
        return f"{value:,.4f}"
    if isinstance(value, int) or hasattr(value, "item") and isinstance(value.item(), int):
        int_val = int(value)
        if "count" in col_name or "occurrences" in col_name or "between" in col_name:
            return f"{int_val:,}"
        return str(int_val)
    return str(value)


def _format_tooltip_value(value) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)) or value is pd.NaT:
        return ""
    if isinstance(value, pd.Timestamp):
        ts_utc = value.tz_convert("UTC") if value.tzinfo else value.tz_localize("UTC")
        return ts_utc.isoformat()
    if isinstance(value, float):
        return f"{value:.6f}"
    return str(value)


def _sort_key_value(value):
    if value is None or value is pd.NaT:
        return ""
    if isinstance(value, float) and pd.isna(value):
        return float("-inf")
    if isinstance(value, pd.Timestamp):
        ts_utc = value.tz_convert("UTC") if value.tzinfo else value.tz_localize("UTC")
        return int(ts_utc.value)
    if hasattr(value, "item"):
        return value.item()
    return value
