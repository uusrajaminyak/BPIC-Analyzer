"""Exercise 11.15 view (F04): >= 2 complete occurrences of W_Assess Potential Fraud."""

from __future__ import annotations

import pandas as pd
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from bpic17_analyzer.core.models import AnalysisResult, LogContext
from bpic17_analyzer.ui.models.dataframe_model import CaseFilterProxyModel, DataFrameTableModel
from bpic17_analyzer.ui.views import bind_case_table, extract_selected_case_id
from bpic17_analyzer.ui.widgets.audit_panel import AuditPanel
from bpic17_analyzer.ui.widgets.kpi_card import KpiCard


class Exercise1115View(QWidget):
    """Exercise 11.15 workspace enforcing complete-only lifecycle filtering."""

    runRequested = Signal()
    resetRequested = Signal()
    exportCasesRequested = Signal()
    inspectCaseRequested = Signal(str, str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._has_lifecycle = True

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        top_row = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("Exercise 11.15 - Repeated Fraud Assessment (Complete-Only)")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Cases where 'W_Assess Potential Fraud' (case-insensitive exact match) "
            "has >= 2 occurrences with lifecycle:transition == 'complete'."
        )
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        top_row.addLayout(title_box, 1)

        self._export_btn = QPushButton("Export Cases CSV")
        self._export_btn.setEnabled(False)
        self._export_btn.clicked.connect(self.exportCasesRequested.emit)
        self._reset_btn = QPushButton("Reset")
        self._reset_btn.setEnabled(False)
        self._reset_btn.clicked.connect(self.resetRequested.emit)
        self._run_btn = QPushButton("Run Analysis")
        self._run_btn.setObjectName("PrimaryButton")
        self._run_btn.clicked.connect(self.runRequested.emit)

        for btn in (self._export_btn, self._reset_btn, self._run_btn):
            top_row.addWidget(btn)
        layout.addLayout(top_row)

        # Schema warning banner if lifecycle:transition is missing
        self._schema_banner = QFrame()
        self._schema_banner.setObjectName("WarningBanner")
        sb_layout = QVBoxLayout(self._schema_banner)
        sb_layout.setContentsMargins(12, 8, 12, 8)
        self._schema_banner_label = QLabel("")
        self._schema_banner_label.setObjectName("WarningBannerText")
        self._schema_banner_label.setWordWrap(True)
        sb_layout.addWidget(self._schema_banner_label)
        self._schema_banner.setVisible(False)
        layout.addWidget(self._schema_banner)

        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)
        self._kpi_matched = KpiCard("Matched Cases", "-", tag="COMPLETE >= 2")
        self._kpi_total = KpiCard("Total Active Cases", "-", tag="DENOMINATOR")
        self._kpi_events = KpiCard("Qualifying Complete Events", "-", tag="EVIDENCE")
        for card in (self._kpi_matched, self._kpi_total, self._kpi_events):
            kpi_row.addWidget(card, 1)
        layout.addLayout(kpi_row)

        self._audit_panel = AuditPanel()
        layout.addWidget(self._audit_panel)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Search Case ID...")
        self._search_input.textChanged.connect(self._proxy_search)
        self._inspect_btn = QPushButton("Inspect Selected Case")
        self._inspect_btn.setObjectName("PrimaryButton")
        self._inspect_btn.setEnabled(False)
        self._inspect_btn.clicked.connect(self._inspect_selected)
        bar.addWidget(self._search_input, 1)
        bar.addWidget(self._inspect_btn)
        layout.addLayout(bar)

        self._model = DataFrameTableModel(
            column_headers={
                "case_id": "Case ID",
                "complete_count": "Complete Occurrences",
                "duration_days": "Case Duration (days)",
                "completed_timestamps_summary": "Completed Event Timestamps (UTC)",
            },
            monospace_columns=("case_id", "completed_timestamps_summary"),
        )
        self._proxy = CaseFilterProxyModel(search_column_name="case_id")
        self._table = QTableView()
        bind_case_table(self._table, self._proxy, self._model)
        self._table.doubleClicked.connect(lambda _idx: self._inspect_selected())
        self._table.selectionModel().selectionChanged.connect(self._update_inspect_state)
        layout.addWidget(self._table, 1)

    def configure_for_log(self, log_ctx: LogContext) -> None:
        self._has_lifecycle = log_ctx.validation.has_lifecycle
        if not self._has_lifecycle:
            self._schema_banner_label.setText(
                "Warning: 'lifecycle:transition' column was not detected in the imported log. "
                "Complete-only filtering for Exercise 11.15 cannot be verified and will return 0 cases."
            )
            self._schema_banner.setVisible(True)
        else:
            self._schema_banner.setVisible(False)
        self.reset()

    def set_result(self, result: AnalysisResult) -> None:
        self._run_btn.setText("Re-run")
        self._reset_btn.setEnabled(True)
        self._export_btn.setEnabled(True)

        self._kpi_matched.set_value(f"{result.matched_case_count:,}", subtext="unique cases")
        self._kpi_total.set_value(f"{result.total_cases:,}", subtext="active log cases")
        ev_count = int(result.metrics.get("total_qualifying_complete_events", 0))
        self._kpi_events.set_value(f"{ev_count:,}", subtext="complete events")

        self._audit_panel.set_audit_info(
            rule_description=result.rule_description,
            matched_count=result.matched_case_count,
            denominator=result.total_cases,
            warnings=result.warnings,
        )
        self._model.set_dataframe(result.matched_cases_df)
        self._table.sortByColumn(1, Qt.SortOrder.DescendingOrder)
        self._table.resizeColumnsToContents()
        self._update_inspect_state()

    def reset(self) -> None:
        self._run_btn.setText("Run Analysis")
        self._reset_btn.setEnabled(False)
        self._export_btn.setEnabled(False)
        self._kpi_matched.set_value("-", subtext="")
        self._kpi_total.set_value("-", subtext="")
        self._kpi_events.set_value("-", subtext="")
        self._audit_panel.reset(
            "concept:name == 'W_Assess Potential Fraud' (case-insensitive) AND "
            "lifecycle:transition == 'complete' (>= 2 occurrences per case)."
        )
        self._model.set_dataframe(pd.DataFrame())
        self._inspect_btn.setEnabled(False)

    def _proxy_search(self, text: str) -> None:
        self._proxy.set_search_text(text)

    def _update_inspect_state(self) -> None:
        cid = extract_selected_case_id(self._table, self._proxy, self._model)
        self._inspect_btn.setEnabled(cid is not None)

    def _inspect_selected(self) -> None:
        cid = extract_selected_case_id(self._table, self._proxy, self._model)
        if cid:
            self.inspectCaseRequested.emit(cid, "11.15")
