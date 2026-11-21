"""Exercise 11.22 view (F06): trace-level O_Cancelled eventually followed by O_Accepted."""

from __future__ import annotations

import pandas as pd
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from bpic17_analyzer.core.models import AnalysisResult
from bpic17_analyzer.ui.models.dataframe_model import CaseFilterProxyModel, DataFrameTableModel
from bpic17_analyzer.ui.views import bind_case_table, extract_selected_case_id
from bpic17_analyzer.ui.widgets.audit_panel import AuditPanel
from bpic17_analyzer.ui.widgets.kpi_card import KpiCard


class Exercise1122View(QWidget):
    """Exercise 11.22 workspace verifying case-level eventually follows ordering."""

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
        title = QLabel("Exercise 11.22 - O_Cancelled Eventually Followed By O_Accepted")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Trace-level ordering (i < j, non-adjacent allowed, not an endpoint filter) "
            "with explicit active-log denominator and evidence event pairs."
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

        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)
        self._kpi_matched = KpiCard("Matched Cases", "-", tag="EVENTUALLY FOLLOWS")
        self._kpi_pct = KpiCard("Percentage of Active Log", "-", tag="SHARE")
        self._kpi_denom = KpiCard("Total Active Cases (Denominator)", "-", tag="DENOMINATOR")
        for card in (self._kpi_matched, self._kpi_pct, self._kpi_denom):
            kpi_row.addWidget(card, 1)
        layout.addLayout(kpi_row)

        self._audit_panel = AuditPanel()
        layout.addWidget(self._audit_panel)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Search Case ID...")
        self._search_input.textChanged.connect(self._proxy_search)
        self._inspect_btn = QPushButton("Inspect Timeline in Case Explorer")
        self._inspect_btn.setObjectName("PrimaryButton")
        self._inspect_btn.setEnabled(False)
        self._inspect_btn.clicked.connect(self._inspect_selected)
        bar.addWidget(self._search_input, 1)
        bar.addWidget(self._inspect_btn)
        layout.addLayout(bar)

        self._model = DataFrameTableModel(
            column_headers={
                "case_id": "Case ID",
                "first_cancel_time": "First O_Cancelled Time (UTC)",
                "following_accept_time": "Following O_Accepted Time (UTC)",
                "events_between": "Events Between",
                "same_timestamp_tie": "Same-Timestamp Tie",
                "duration_days": "Case Duration (days)",
            },
            monospace_columns=("case_id", "first_cancel_time", "following_accept_time"),
        )
        self._proxy = CaseFilterProxyModel(search_column_name="case_id")
        self._table = QTableView()
        bind_case_table(self._table, self._proxy, self._model)
        self._table.doubleClicked.connect(lambda _idx: self._inspect_selected())
        self._table.selectionModel().selectionChanged.connect(self._update_inspect_state)
        layout.addWidget(self._table, 1)

    def set_result(self, result: AnalysisResult) -> None:
        self._run_btn.setText("Re-run")
        self._reset_btn.setEnabled(True)
        self._export_btn.setEnabled(True)

        pct = float(result.metrics.get("percentage", 0.0))
        denom = int(result.metrics.get("denominator", result.total_cases))
        self._kpi_matched.set_value(f"{result.matched_case_count:,} cases", subtext="trace-level match")
        self._kpi_pct.set_value(
            f"{pct:.2f}%",
            subtext=f"{result.matched_case_count:,} / {denom:,} cases",
            tooltip=f"Exact percentage: {pct:.6f}%",
        )
        self._kpi_denom.set_value(f"{denom:,}", subtext="active log cases")

        self._audit_panel.set_audit_info(
            rule_description=result.rule_description,
            matched_count=result.matched_case_count,
            denominator=denom,
            warnings=result.warnings,
        )
        self._model.set_dataframe(result.matched_cases_df)
        self._table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self._table.resizeColumnsToContents()
        self._update_inspect_state()

    def reset(self) -> None:
        self._run_btn.setText("Run Analysis")
        self._reset_btn.setEnabled(False)
        self._export_btn.setEnabled(False)
        self._kpi_matched.set_value("-", subtext="")
        self._kpi_pct.set_value("-", subtext="")
        self._kpi_denom.set_value("-", subtext="")
        self._audit_panel.reset(
            "Trace-level EVENTUALLY FOLLOWS: exists (i < j) with O_Cancelled at i "
            "and O_Accepted at j (non-adjacent allowed)."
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
            self.inspectCaseRequested.emit(cid, "11.22")
