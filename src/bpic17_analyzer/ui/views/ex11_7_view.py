"""Exercise 11.7 (A-E) view (F03): 5 answer cards, category selector, audit panel, case table."""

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


class Exercise117View(QWidget):
    """Exercise 11.7 A-E analytical workspace."""

    runRequested = Signal()
    resetRequested = Signal()
    exportSummaryRequested = Signal()
    exportCategoryRequested = Signal(str)  # active category code: "11.7_C", "11.7_D", or "11.7_E"
    inspectCaseRequested = Signal(str, str)  # (case_id, exercise_code)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._results: dict[str, AnalysisResult] = {}
        self._active_category = "11.7_C"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        # Header + action buttons
        top_row = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("Exercise 11.7 (A - E) - Case Outcomes & Cycle Times")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Compare total cases, overall cycle time, contains(O_Accepted / O_Refused), "
            "and endpoint(O_Cancelled) using pre-filter full-trace durations."
        )
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        top_row.addLayout(title_box, 1)

        self._export_cat_btn = QPushButton("Export Active Category CSV")
        self._export_cat_btn.setEnabled(False)
        self._export_cat_btn.clicked.connect(
            lambda: self.exportCategoryRequested.emit(self._active_category)
        )
        self._export_sum_btn = QPushButton("Export Summary CSV")
        self._export_sum_btn.setEnabled(False)
        self._export_sum_btn.clicked.connect(self.exportSummaryRequested.emit)
        self._reset_btn = QPushButton("Reset")
        self._reset_btn.setEnabled(False)
        self._reset_btn.clicked.connect(self.resetRequested.emit)
        self._run_btn = QPushButton("Run Analysis")
        self._run_btn.setObjectName("PrimaryButton")
        self._run_btn.clicked.connect(self.runRequested.emit)

        for btn in (self._export_cat_btn, self._export_sum_btn, self._reset_btn, self._run_btn):
            top_row.addWidget(btn)
        layout.addLayout(top_row)

        # 5 Result Cards (A - E)
        cards_row = QHBoxLayout()
        cards_row.setSpacing(10)
        self._card_a = KpiCard("11.7 A - Total Cases", "-", tag="ALL CASES")
        self._card_b = KpiCard("11.7 B - Mean Cycle Time", "-", tag="ALL CASES")
        self._card_c = KpiCard("11.7 C - Successful", "-", tag="CONTAINS: O_Accepted")
        self._card_d = KpiCard("11.7 D - Unsuccessful", "-", tag="CONTAINS: O_Refused")
        self._card_e = KpiCard("11.7 E - Canceled", "-", tag="ENDPOINT: O_Cancelled")
        for card in (self._card_a, self._card_b, self._card_c, self._card_d, self._card_e):
            cards_row.addWidget(card, 1)
        layout.addLayout(cards_row)

        # Segmented category selector
        seg_row = QHBoxLayout()
        seg_row.setSpacing(8)
        seg_lbl = QLabel("Inspect Category:")
        seg_lbl.setObjectName("SectionTitle")
        seg_row.addWidget(seg_lbl)

        self._seg_buttons: dict[str, QPushButton] = {}
        for code, label in (
            ("11.7_C", "11.7 C - Successful"),
            ("11.7_D", "11.7 D - Unsuccessful"),
            ("11.7_E", "11.7 E - Canceled"),
        ):
            btn = QPushButton(label)
            btn.setObjectName("SegmentedButton")
            btn.clicked.connect(lambda _chk=False, c=code: self._select_category(c))
            self._seg_buttons[code] = btn
            seg_row.addWidget(btn)
        seg_row.addStretch(1)
        layout.addLayout(seg_row)

        # Audit Metadata panel
        self._audit_panel = AuditPanel()
        layout.addWidget(self._audit_panel)

        # Search + Inspect row
        table_bar = QHBoxLayout()
        table_bar.setSpacing(8)
        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Search Case ID in active category...")
        self._search_input.textChanged.connect(self._on_search_changed)
        self._inspect_btn = QPushButton("Inspect Selected Case")
        self._inspect_btn.setObjectName("PrimaryButton")
        self._inspect_btn.setEnabled(False)
        self._inspect_btn.clicked.connect(self._inspect_selected)
        table_bar.addWidget(self._search_input, 1)
        table_bar.addWidget(self._inspect_btn)
        layout.addLayout(table_bar)

        # Virtualized matched-cases table
        self._model = DataFrameTableModel(
            column_headers={
                "case_id": "Case ID",
                "target_occurrences": "Target Occurrences",
                "end_activity": "End Activity",
                "event_count": "Event Count",
                "start_time": "Start Time (UTC)",
                "end_time": "End Time (UTC)",
                "duration_days": "Duration (days)",
            },
            monospace_columns=("case_id", "start_time", "end_time"),
        )
        self._proxy = CaseFilterProxyModel(search_column_name="case_id")
        self._table = QTableView()
        bind_case_table(self._table, self._proxy, self._model)
        self._table.doubleClicked.connect(lambda _idx: self._inspect_selected())
        self._table.selectionModel().selectionChanged.connect(self._update_inspect_state)
        layout.addWidget(self._table, 1)

        self._refresh_segmented_styles()

    def set_results(self, results: dict[str, AnalysisResult]) -> None:
        self._results = dict(results)
        self._run_btn.setText("Re-run")
        self._reset_btn.setEnabled(True)
        self._export_sum_btn.setEnabled(True)

        res_a = self._results.get("11.7_A")
        res_b = self._results.get("11.7_B")
        res_c = self._results.get("11.7_C")
        res_d = self._results.get("11.7_D")
        res_e = self._results.get("11.7_E")

        if res_a:
            self._card_a.set_value(f"{res_a.matched_case_count:,}", subtext="unique cases")
        if res_b:
            mean_b = res_b.metrics.get("mean_cycle_time_days")
            self._card_b.set_value(
                f"{mean_b:.2f} days" if mean_b is not None else "-",
                subtext=f"{res_b.total_cases:,} cases in denominator",
                tooltip=f"Exact mean: {mean_b:.6f} days" if mean_b is not None else "",
            )

        self._update_subset_card(self._card_c, res_c)
        self._update_subset_card(self._card_d, res_d)
        self._update_subset_card(self._card_e, res_e)

        self._render_active_category()

    def reset(self) -> None:
        self._results.clear()
        self._run_btn.setText("Run Analysis")
        self._reset_btn.setEnabled(False)
        self._export_sum_btn.setEnabled(False)
        self._export_cat_btn.setEnabled(False)
        for card in (self._card_a, self._card_b, self._card_c, self._card_d, self._card_e):
            card.set_value("-", subtext="")
        self._audit_panel.reset(
            "Run Exercise 11.7 to view A-E answers and filter audit metadata."
        )
        self._model.set_dataframe(pd.DataFrame())
        self._inspect_btn.setEnabled(False)

    def _update_subset_card(self, card: KpiCard, res: AnalysisResult | None) -> None:
        if res is None:
            card.set_value("-", subtext="")
            return
        mean_days = res.metrics.get("mean_cycle_time_days")
        mean_str = f"Mean: {mean_days:.2f} days" if mean_days is not None else "Mean: N/A (0 cases)"
        tooltip = f"Exact mean: {mean_days:.6f} days" if mean_days is not None else ""
        card.set_value(f"{res.matched_case_count:,} cases", subtext=mean_str, tooltip=tooltip)

    def _select_category(self, code: str) -> None:
        self._active_category = code
        self._refresh_segmented_styles()
        self._render_active_category()

    def _refresh_segmented_styles(self) -> None:
        for code, btn in self._seg_buttons.items():
            btn.setProperty("active", code == self._active_category)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _render_active_category(self) -> None:
        res = self._results.get(self._active_category)
        if res is None:
            self._export_cat_btn.setEnabled(False)
            self._model.set_dataframe(pd.DataFrame())
            self._update_inspect_state()
            return

        self._export_cat_btn.setEnabled(True)
        self._audit_panel.set_audit_info(
            rule_description=res.rule_description,
            matched_count=res.matched_case_count,
            denominator=res.total_cases,
            warnings=res.warnings,
        )
        self._model.set_dataframe(res.matched_cases_df)
        self._table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self._table.resizeColumnsToContents()
        self._update_inspect_state()

    def _on_search_changed(self, text: str) -> None:
        self._proxy.set_search_text(text)

    def _update_inspect_state(self) -> None:
        cid = extract_selected_case_id(self._table, self._proxy, self._model)
        self._inspect_btn.setEnabled(cid is not None)

    def _inspect_selected(self) -> None:
        cid = extract_selected_case_id(self._table, self._proxy, self._model)
        if cid:
            self.inspectCaseRequested.emit(cid, self._active_category)
