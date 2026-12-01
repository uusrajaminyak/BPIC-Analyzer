"""Event Log Overview view (F02): KPI cards, attribute status, activity frequencies, all cases."""

from __future__ import annotations

import pandas as pd
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QTabWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from bpic17_analyzer.core.models import LogContext, OverviewResult
from bpic17_analyzer.ui.models.dataframe_model import CaseFilterProxyModel, DataFrameTableModel
from bpic17_analyzer.ui.theme import badge_stylesheet
from bpic17_analyzer.ui.views import (
    bind_case_table,
    configure_table_view,
    extract_selected_case_id,
)
from bpic17_analyzer.ui.widgets.kpi_card import KpiCard


class OverviewView(QWidget):
    """Overview screen presenting basic log statistics, schema status, and searchable cases."""

    inspectCaseRequested = Signal(str, str)  # (case_id, source_code)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._log_ctx: LogContext | None = None
        self._available_columns: list[str] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        # Page header
        header = QVBoxLayout()
        header.setSpacing(2)
        title = QLabel("Event Log Overview")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Dataset-level metrics computed dynamically from the canonical unfiltered event log."
        )
        subtitle.setObjectName("PageSubtitle")
        header.addWidget(title)
        header.addWidget(subtitle)
        layout.addLayout(header)

        # KPI Row (4 cards)
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)
        self._kpi_cases = KpiCard("Total Unique Cases", "-", tag="ALL CASES")
        self._kpi_events = KpiCard("Total Events", "-", tag="LOG SIZE")
        self._kpi_mean_ct = KpiCard("Mean Cycle Time (days)", "-", tag="UNFILTERED")
        self._kpi_timespan = KpiCard("Log Time Span (UTC)", "-", tag="RANGE")
        for card in (self._kpi_cases, self._kpi_events, self._kpi_mean_ct, self._kpi_timespan):
            kpi_row.addWidget(card, 1)
        layout.addLayout(kpi_row)

        # Attribute status bar
        attr_bar = QHBoxLayout()
        attr_bar.setSpacing(8)
        self._lc_badge = QLabel("Lifecycle: -")
        self._lc_badge.setStyleSheet(badge_stylesheet("info"))
        self._res_badge = QLabel("Resource: -")
        self._res_badge.setStyleSheet(badge_stylesheet("info"))
        self._cols_summary = QLabel("")
        self._cols_summary.setObjectName("KpiSubtext")
        self._view_attrs_btn = QPushButton("View Attributes")
        self._view_attrs_btn.setEnabled(False)
        self._view_attrs_btn.clicked.connect(self._show_attributes_dialog)

        attr_bar.addWidget(self._lc_badge)
        attr_bar.addWidget(self._res_badge)
        attr_bar.addWidget(self._cols_summary, 1)
        attr_bar.addWidget(self._view_attrs_btn)
        layout.addLayout(attr_bar)

        # Internal Tabs: Activity Frequencies | All Cases & Durations
        self._tabs = QTabWidget()

        # Tab 1: Activity Frequencies
        freq_tab = QWidget()
        freq_layout = QVBoxLayout(freq_tab)
        freq_layout.setContentsMargins(8, 8, 8, 8)
        self._freq_model = DataFrameTableModel(
            column_headers={
                "activity": "Activity Name",
                "event_count": "Event Count",
                "percentage_of_events": "% of Total Events",
            },
            monospace_columns=("activity",),
        )
        self._freq_proxy = CaseFilterProxyModel(search_column_name="activity")
        self._freq_proxy.setSourceModel(self._freq_model)
        self._freq_table = QTableView()
        self._freq_table.setModel(self._freq_proxy)
        configure_table_view(self._freq_table)
        freq_layout.addWidget(self._freq_table)
        self._tabs.addTab(freq_tab, "Activity Frequencies")

        # Tab 2: All Cases & Durations
        cases_tab = QWidget()
        cases_layout = QVBoxLayout(cases_tab)
        cases_layout.setContentsMargins(8, 8, 8, 8)
        cases_layout.setSpacing(8)

        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        self._case_search = QLineEdit()
        self._case_search.setPlaceholderText("Search Case ID...")
        self._case_search.textChanged.connect(self._on_case_search_changed)
        self._inspect_btn = QPushButton("Inspect Selected Case")
        self._inspect_btn.setObjectName("PrimaryButton")
        self._inspect_btn.setEnabled(False)
        self._inspect_btn.clicked.connect(self._inspect_selected_case)
        search_row.addWidget(self._case_search, 1)
        search_row.addWidget(self._inspect_btn)
        cases_layout.addLayout(search_row)

        self._cases_model = DataFrameTableModel(
            column_headers={
                "case_id": "Case ID",
                "event_count": "Event Count",
                "start_time": "Start Time (UTC)",
                "end_time": "End Time (UTC)",
                "duration_days": "Duration (days)",
            },
            hidden_columns=("duration_seconds", "end_activity", "end_event_order"),
            monospace_columns=("case_id", "start_time", "end_time"),
        )
        self._cases_proxy = CaseFilterProxyModel(search_column_name="case_id")
        self._cases_table = QTableView()
        bind_case_table(self._cases_table, self._cases_proxy, self._cases_model)
        self._cases_table.doubleClicked.connect(lambda _idx: self._inspect_selected_case())
        self._cases_table.selectionModel().selectionChanged.connect(self._update_inspect_state)
        cases_layout.addWidget(self._cases_table)

        self._tabs.addTab(cases_tab, "All Cases & Durations")
        layout.addWidget(self._tabs, 1)

    def set_data(self, log_ctx: LogContext, overview: OverviewResult) -> None:
        self._log_ctx = log_ctx
        self._available_columns = list(log_ctx.validation.available_columns)
        self._view_attrs_btn.setEnabled(bool(self._available_columns))

        self._kpi_cases.set_value(
            f"{overview.total_cases:,}",
            subtext="unique cases",
        )
        self._kpi_events.set_value(
            f"{overview.total_events:,}",
            subtext=f"{len(overview.activity_frequency_df)} unique activities",
        )
        self._kpi_mean_ct.set_value(
            f"{overview.mean_cycle_time_days:.2f} days" if overview.total_cases > 0 else "N/A",
            subtext=(
                f"Median: {overview.median_cycle_time_days:.2f} days"
                if overview.total_cases > 0
                else "0 retained cases"
            ),
            tooltip=(
                f"Exact mean: {overview.mean_cycle_time_days:.6f} days"
                if overview.total_cases > 0
                else ""
            ),
        )
        if pd.notna(overview.min_timestamp) and pd.notna(overview.max_timestamp):
            min_str = overview.min_timestamp.strftime("%Y-%m-%d")
            max_str = overview.max_timestamp.strftime("%Y-%m-%d")
            self._kpi_timespan.set_value(
                f"{min_str} to {max_str}",
                subtext="UTC normalized",
                tooltip=f"{overview.min_timestamp.isoformat()} to {overview.max_timestamp.isoformat()}",
            )
        else:
            self._kpi_timespan.set_value("-", subtext="No events in active log", tooltip="")

        if log_ctx.validation.has_lifecycle:
            self._lc_badge.setText("Lifecycle: Detected")
            self._lc_badge.setStyleSheet(badge_stylesheet("success"))
        else:
            self._lc_badge.setText("Lifecycle: Missing")
            self._lc_badge.setStyleSheet(badge_stylesheet("warn"))

        if log_ctx.validation.has_resource:
            self._res_badge.setText("Resource: Detected")
            self._res_badge.setStyleSheet(badge_stylesheet("success"))
        else:
            self._res_badge.setText("Resource: Missing")
            self._res_badge.setStyleSheet(badge_stylesheet("warn"))

        self._cols_summary.setText(
            f"Detected columns: {len(self._available_columns)}"
        )

        self._freq_model.set_dataframe(overview.activity_frequency_df)
        self._freq_table.sortByColumn(1, Qt.SortOrder.DescendingOrder)
        self._freq_table.resizeColumnsToContents()

        self._cases_model.set_dataframe(log_ctx.case_summary_df)
        self._cases_table.resizeColumnsToContents()
        self._update_inspect_state()

    def clear(self) -> None:
        self._log_ctx = None
        self._available_columns = []
        self._view_attrs_btn.setEnabled(False)
        self._kpi_cases.set_value("-", subtext="")
        self._kpi_events.set_value("-", subtext="")
        self._kpi_mean_ct.set_value("-", subtext="")
        self._kpi_timespan.set_value("-", subtext="")
        self._freq_model.set_dataframe(pd.DataFrame())
        self._cases_model.set_dataframe(pd.DataFrame())
        self._inspect_btn.setEnabled(False)

    def _on_case_search_changed(self, text: str) -> None:
        self._cases_proxy.set_search_text(text)

    def _update_inspect_state(self) -> None:
        cid = extract_selected_case_id(self._cases_table, self._cases_proxy, self._cases_model)
        self._inspect_btn.setEnabled(cid is not None)

    def _inspect_selected_case(self) -> None:
        cid = extract_selected_case_id(self._cases_table, self._cases_proxy, self._cases_model)
        if cid:
            self.inspectCaseRequested.emit(cid, "all")

    def _show_attributes_dialog(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Detected XES Attributes")
        dlg.setMinimumSize(420, 380)
        v = QVBoxLayout(dlg)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(10)
        lbl = QLabel(f"Columns detected in active log ({len(self._available_columns)} total):")
        lbl.setObjectName("SectionTitle")
        v.addWidget(lbl)
        lst = QListWidget()
        lst.addItems(self._available_columns)
        v.addWidget(lst)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        btns.rejected.connect(dlg.reject)
        btns.accepted.connect(dlg.accept)
        v.addWidget(btns)
        dlg.exec()
