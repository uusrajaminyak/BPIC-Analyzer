"""Exercise 11.18 view (F05): same-resource >= 2 complete occurrences."""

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


class Exercise1118View(QWidget):
    """Exercise 11.18 workspace enforcing same-resource complete-only filtering."""

    runRequested = Signal()
    resetRequested = Signal()
    exportCasesRequested = Signal()
    inspectCaseRequested = Signal(str, str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        top_row = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("Exercise 11.18 - Same-Resource Repeated Fraud Assessment")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Unique cases where 'W_Assess Potential Fraud' has >= 2 complete events "
            "performed by the same identified org:resource (NaN, empty, and 'UNKNOWN' excluded)."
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
        self._kpi_cases = KpiCard("Matched Unique Cases", "-", tag="UNIQUE CASES")
        self._kpi_pairs = KpiCard("Qualifying (Case, Resource) Pairs", "-", tag="PAIRS")
        self._kpi_excluded = KpiCard("Excluded Missing-Resource Events", "-", tag="DATA HYGIENE")
        for card in (self._kpi_cases, self._kpi_pairs, self._kpi_excluded):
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
                "resource_id": "Resource ID",
                "complete_count": "Complete Count by Resource",
                "duration_days": "Case Duration (days)",
                "completed_timestamps_summary": "Completed Event Timestamps (UTC)",
            },
            monospace_columns=("case_id", "resource_id", "completed_timestamps_summary"),
        )
        self._proxy = CaseFilterProxyModel(search_column_name="case_id")
        self._table = QTableView()
        bind_case_table(self._table, self._proxy, self._model)
        self._table.doubleClicked.connect(lambda _idx: self._inspect_selected())
        self._table.selectionModel().selectionChanged.connect(self._update_inspect_state)
        layout.addWidget(self._table, 1)

    def configure_for_log(self, log_ctx: LogContext) -> None:
        missing: list[str] = []
        if not log_ctx.validation.has_lifecycle:
            missing.append("lifecycle:transition")
        if not log_ctx.validation.has_resource:
            missing.append("org:resource")

        if missing:
            self._schema_banner_label.setText(
                "Warning: Missing optional column(s) "
                + ", ".join(missing)
                + ". Same-resource complete verification in Exercise 11.18 cannot be performed."
            )
            self._schema_banner.setVisible(True)
        else:
            self._schema_banner.setVisible(False)
        self.reset()

    def set_result(self, result: AnalysisResult) -> None:
        self._run_btn.setText("Re-run")
        self._reset_btn.setEnabled(True)
        self._export_btn.setEnabled(True)

        self._kpi_cases.set_value(f"{result.matched_case_count:,}", subtext="unique cases")
        pair_count = int(result.metrics.get("qualifying_pair_count", 0))
        excl_count = int(result.metrics.get("excluded_missing_resource_events", 0))
        self._kpi_pairs.set_value(f"{pair_count:,}", subtext="qualifying resource pairs")
        self._kpi_excluded.set_value(f"{excl_count:,}", subtext="excluded NaN/empty/UNKNOWN")

        self._audit_panel.set_audit_info(
            rule_description=result.rule_description,
            matched_count=result.matched_case_count,
            denominator=result.total_cases,
            warnings=result.warnings,
        )
        self._model.set_dataframe(result.matched_cases_df)
        self._table.sortByColumn(2, Qt.SortOrder.DescendingOrder)
        self._table.resizeColumnsToContents()
        self._update_inspect_state()

    def reset(self) -> None:
        self._run_btn.setText("Run Analysis")
        self._reset_btn.setEnabled(False)
        self._export_btn.setEnabled(False)
        self._kpi_cases.set_value("-", subtext="")
        self._kpi_pairs.set_value("-", subtext="")
        self._kpi_excluded.set_value("-", subtext="")
        self._audit_panel.reset(
            "Within one case: >= 2 complete 'W_Assess Potential Fraud' occurrences "
            "by the same identified org:resource."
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
            self.inspectCaseRequested.emit(cid, "11.18")
