"""Event Log Overview view (F02): clean KPI cards, schema badges, activity frequencies, all cases."""

from __future__ import annotations

import pandas as pd
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QTabWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from bpic17_analyzer.core.constants import (
    ACTIVITY_COL,
    CASE_ID_COL,
    LIFECYCLE_COL,
    RESOURCE_COL,
    TIMESTAMP_COL,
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
    """Clean overview screen presenting key log statistics and searchable case list."""

    inspectCaseRequested = Signal(str, str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._log_ctx: LogContext | None = None
        self._available_columns: list[str] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        # Compact page header with schema badges inline
        header_row = QHBoxLayout()
        header_row.setSpacing(8)
        title = QLabel("Overview")
        title.setObjectName("PageTitle")
        header_row.addWidget(title)
        header_row.addStretch(1)

        self._lc_badge = QLabel("Lifecycle: -")
        self._lc_badge.setStyleSheet(badge_stylesheet("info"))
        self._res_badge = QLabel("Resource: -")
        self._res_badge.setStyleSheet(badge_stylesheet("info"))
        self._view_attrs_btn = QPushButton("Attributes")
        self._view_attrs_btn.setToolTip(
            "View mapped Case ID / Activity / Timestamp columns and all detected XES attributes"
        )
        self._view_attrs_btn.setEnabled(False)
        self._view_attrs_btn.clicked.connect(self._show_attributes_dialog)

        header_row.addWidget(self._lc_badge)
        header_row.addWidget(self._res_badge)
        header_row.addWidget(self._view_attrs_btn)
        layout.addLayout(header_row)

        # KPI Row (4 clean cards, no decorative tag pills)
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)
        self._kpi_cases = KpiCard("Cases", "-")
        self._kpi_events = KpiCard("Events", "-")
        self._kpi_mean_ct = KpiCard("Mean Cycle Time", "-")
        self._kpi_timespan = KpiCard("Time Span (UTC)", "-")
        for card in (self._kpi_cases, self._kpi_events, self._kpi_mean_ct, self._kpi_timespan):
            kpi_row.addWidget(card, 1)
        layout.addLayout(kpi_row)

        # Tabs: Activity Frequencies | All Cases
        self._tabs = QTabWidget()

        freq_tab = QWidget()
        freq_layout = QVBoxLayout(freq_tab)
        freq_layout.setContentsMargins(6, 6, 6, 6)
        self._freq_model = DataFrameTableModel(
            column_headers={
                "activity": "Activity",
                "event_count": "Events",
                "percentage_of_events": "Share (%)",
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

        cases_tab = QWidget()
        cases_layout = QVBoxLayout(cases_tab)
        cases_layout.setContentsMargins(6, 6, 6, 6)
        cases_layout.setSpacing(8)

        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        self._case_search = QLineEdit()
        self._case_search.setPlaceholderText("Search Case ID...")
        self._case_search.textChanged.connect(self._on_case_search_changed)
        self._inspect_btn = QPushButton("Inspect Case")
        self._inspect_btn.setObjectName("PrimaryButton")
        self._inspect_btn.setEnabled(False)
        self._inspect_btn.clicked.connect(self._inspect_selected_case)
        search_row.addWidget(self._case_search, 1)
        search_row.addWidget(self._inspect_btn)
        cases_layout.addLayout(search_row)

        self._cases_model = DataFrameTableModel(
            column_headers={
                "case_id": "Case ID",
                "event_count": "Events",
                "start_time": "Start (UTC)",
                "end_time": "End (UTC)",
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

        self._tabs.addTab(cases_tab, "All Cases")

        variants_tab = QWidget()
        var_layout = QVBoxLayout(variants_tab)
        var_layout.setContentsMargins(6, 6, 6, 6)
        self._variants_model = DataFrameTableModel(
            column_headers={
                "rank": "#",
                "variant": "Process Variant (Activity Sequence)",
                "case_count": "Cases",
                "percentage_of_cases": "% of Cases",
                "sample_case_id": "Sample Case",
            },
            monospace_columns=("sample_case_id",),
        )
        self._variants_table = QTableView()
        self._variants_table.setModel(self._variants_model)
        configure_table_view(self._variants_table)
        self._variants_table.setSortingEnabled(False)
        var_layout.addWidget(self._variants_table)
        self._tabs.addTab(variants_tab, "Process Variants")

        layout.addWidget(self._tabs, 1)

    def set_data(self, log_ctx: LogContext, overview: OverviewResult) -> None:
        self._log_ctx = log_ctx
        self._available_columns = list(log_ctx.validation.available_columns)
        self._view_attrs_btn.setEnabled(bool(self._available_columns))
        self._view_attrs_btn.setText(f"Attributes ({len(self._available_columns)})")

        self._kpi_cases.set_value(
            f"{overview.total_cases:,}",
            subtext=f"{overview.variant_count:,} process variants",
        )
        self._kpi_events.set_value(
            f"{overview.total_events:,}",
            subtext=f"{len(overview.activity_frequency_df)} activities",
        )
        self._kpi_mean_ct.set_value(
            f"{overview.mean_cycle_time_days:.2f} days" if overview.total_cases > 0 else "N/A",
            subtext=(
                f"Median {overview.median_cycle_time_days:.2f} days"
                if overview.total_cases > 0
                else ""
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
                min_str,
                subtext=f"to {max_str}",
                tooltip=f"{overview.min_timestamp.isoformat()} to {overview.max_timestamp.isoformat()}",
            )
        else:
            self._kpi_timespan.set_value("-", subtext="", tooltip="")

        if log_ctx.validation.has_lifecycle:
            self._lc_badge.setText("Lifecycle: OK")
            self._lc_badge.setStyleSheet(badge_stylesheet("success"))
            self._lc_badge.setToolTip("Column 'lifecycle:transition' detected.")
        else:
            self._lc_badge.setText("Lifecycle: Missing")
            self._lc_badge.setStyleSheet(badge_stylesheet("warn"))
            self._lc_badge.setToolTip(
                "Optional column 'lifecycle:transition' is missing (required only for complete-only checks)."
            )

        if log_ctx.validation.has_resource:
            self._res_badge.setText("Resource: OK")
            self._res_badge.setStyleSheet(badge_stylesheet("success"))
            self._res_badge.setToolTip("Column 'org:resource' detected.")
        else:
            self._res_badge.setText("Resource: Missing")
            self._res_badge.setStyleSheet(badge_stylesheet("warn"))
            self._res_badge.setToolTip(
                "Optional column 'org:resource' is missing (required only for same-resource checks)."
            )

        self._freq_model.set_dataframe(overview.activity_frequency_df)
        self._freq_table.sortByColumn(1, Qt.SortOrder.DescendingOrder)
        hdr = self._freq_table.horizontalHeader()
        hdr.setStretchLastSection(False)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self._freq_table.setColumnWidth(1, 130)
        self._freq_table.setColumnWidth(2, 130)

        self._cases_model.set_dataframe(log_ctx.case_summary_df)
        self._cases_table.resizeColumnsToContents()

        self._variants_model.set_dataframe(overview.variants_df)
        self._variants_table.resizeColumnsToContents()
        vhdr = self._variants_table.horizontalHeader()
        if vhdr.count() >= 5:
            vhdr.setStretchLastSection(False)
            vhdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
            vhdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
            vhdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
            vhdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
            vhdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
            self._variants_table.setColumnWidth(0, 56)
            self._variants_table.setColumnWidth(2, 95)
            self._variants_table.setColumnWidth(3, 110)
            self._variants_table.setColumnWidth(4, 125)

        self._update_inspect_state()

    def clear(self) -> None:
        self._log_ctx = None
        self._available_columns = []
        self._view_attrs_btn.setEnabled(False)
        self._view_attrs_btn.setText("Attributes")
        self._kpi_cases.set_value("-", subtext="")
        self._kpi_events.set_value("-", subtext="")
        self._kpi_mean_ct.set_value("-", subtext="")
        self._kpi_timespan.set_value("-", subtext="")
        self._freq_model.set_dataframe(pd.DataFrame())
        self._cases_model.set_dataframe(pd.DataFrame())
        self._variants_model.set_dataframe(pd.DataFrame())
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
        dlg.setWindowTitle("Key Attribute Mapping & Detected XES Columns")
        dlg.setMinimumSize(480, 440)
        v = QVBoxLayout(dlg)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(10)

        map_title = QLabel("Key Attribute Mapping")
        map_title.setObjectName("SectionTitle")
        v.addWidget(map_title)

        map_card = QFrame()
        map_card.setObjectName("Card")
        form = QFormLayout(map_card)
        form.setContentsMargins(12, 10, 12, 10)
        form.setSpacing(6)

        has_lc = self._log_ctx.validation.has_lifecycle if self._log_ctx is not None else False
        has_res = self._log_ctx.validation.has_resource if self._log_ctx is not None else False
        res_text = (
            f"{RESOURCE_COL} (Detected)"
            if has_res
            else f"{RESOURCE_COL} (Not present - optional)"
        )
        lc_text = (
            f"{LIFECYCLE_COL} (Detected)"
            if has_lc
            else f"{LIFECYCLE_COL} (Not present - optional)"
        )

        mapping_rows = [
            ("Case ID:", f"{CASE_ID_COL} (Required - Mapped)"),
            ("Activity:", f"{ACTIVITY_COL} (Required - Mapped)"),
            ("Timestamp:", f"{TIMESTAMP_COL} (Required - UTC Normalized)"),
            ("Lifecycle:", lc_text),
            ("Resource:", res_text),
        ]
        for label_text, val_text in mapping_rows:
            val_lbl = QLabel(val_text)
            val_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            form.addRow(QLabel(label_text), val_lbl)
        v.addWidget(map_card)

        lbl = QLabel(f"All Detected Columns ({len(self._available_columns)})")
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
