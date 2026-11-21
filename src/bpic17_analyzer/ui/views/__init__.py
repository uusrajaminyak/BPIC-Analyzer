"""PySide6 view modules and shared table-configuration helpers."""

from __future__ import annotations

from PySide6.QtCore import QAbstractItemModel, QSortFilterProxyModel, Qt
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableView

from bpic17_analyzer.ui.models.dataframe_model import DataFrameTableModel
from bpic17_analyzer.ui.theme import TABLE_ROW_HEIGHT


def configure_table_view(table: QTableView) -> None:
    """Apply consistent enterprise styling and virtualized performance settings to QTableView."""
    table.setAlternatingRowColors(True)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSortingEnabled(True)
    table.setWordWrap(False)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(TABLE_ROW_HEIGHT)
    header = table.horizontalHeader()
    header.setStretchLastSection(True)
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    header.setSortIndicatorShown(True)


def extract_selected_case_id(
    table: QTableView,
    proxy: QSortFilterProxyModel,
    model: DataFrameTableModel,
    case_col: str = "case_id",
) -> str | None:
    """Resolve the underlying case_id for the currently selected proxy row."""
    selection = table.selectionModel()
    if selection is None:
        return None
    indexes = selection.selectedRows()
    if not indexes:
        idx = table.currentIndex()
        if not idx.isValid():
            return None
        proxy_row = idx.row()
    else:
        proxy_row = indexes[0].row()

    proxy_index = proxy.index(proxy_row, 0)
    if not proxy_index.isValid():
        return None
    source_index = proxy.mapToSource(proxy_index)
    val = model.cell_raw_value(source_index.row(), case_col)
    return str(val) if val is not None else None


def bind_case_table(
    table: QTableView,
    proxy: QSortFilterProxyModel,
    model: DataFrameTableModel,
) -> None:
    """Connect model -> proxy -> table and apply standard column configuration."""
    proxy.setSourceModel(model)
    table.setModel(proxy)
    configure_table_view(table)
    table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
