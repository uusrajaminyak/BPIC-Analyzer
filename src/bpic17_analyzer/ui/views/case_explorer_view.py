"""Case Explorer view (F07): O(1) trace inspection and visual evidence highlighting."""

from __future__ import annotations

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSplitter,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from bpic17_analyzer.core.explorer import build_trace_display_df, get_case_metadata
from bpic17_analyzer.core.models import AnalysisResult, LogContext
from bpic17_analyzer.ui.models.dataframe_model import CaseFilterProxyModel, DataFrameTableModel
from bpic17_analyzer.ui.views import bind_case_table, configure_table_view, extract_selected_case_id

SOURCE_OPTIONS: list[tuple[str, str]] = [
    ("all", "All Cases"),
    ("11.7_C", "11.7 C - Successful (O_Accepted)"),
    ("11.7_D", "11.7 D - Unsuccessful (O_Refused)"),
    ("11.7_E", "11.7 E - Canceled (Endpoint O_Cancelled)"),
    ("11.15", "11.15 - Repeated Fraud Complete"),
    ("11.18", "11.18 - Same-Resource Fraud Complete"),
    ("11.22", "11.22 - O_Cancelled -> O_Accepted"),
]


class CaseExplorerView(QWidget):
    """Split-pane Case Explorer for searching cases and inspecting chronological event traces."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._log_ctx: LogContext | None = None
        self._results: dict[str, AnalysisResult] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        header = QVBoxLayout()
        header.setSpacing(2)
        title = QLabel("Case Explorer")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Inspect full chronological traces with O(1) slice lookup and highlighted "
            "evidence events from any exercise."
        )
        subtitle.setObjectName("PageSubtitle")
        header.addWidget(title)
        header.addWidget(subtitle)
        layout.addLayout(header)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left Panel (~310px): source selector, search box, case list
        left_panel = QWidget()
        left_panel.setMinimumWidth(280)
        left_panel.setMaximumWidth(400)
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 8, 0)
        left_layout.setSpacing(8)

        src_lbl = QLabel("Case Source Filter")
        src_lbl.setObjectName("KpiTitle")
        left_layout.addWidget(src_lbl)

        self._source_combo = QComboBox()
        for code, label in SOURCE_OPTIONS:
            self._source_combo.addItem(label, userData=code)
        self._source_combo.currentIndexChanged.connect(self._reload_case_list)
        left_layout.addWidget(self._source_combo)

        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Search Case ID...")
        self._search_input.textChanged.connect(self._on_search_changed)
        left_layout.addWidget(self._search_input)

        self._case_count_label = QLabel("0 cases")
        self._case_count_label.setObjectName("KpiSubtext")
        left_layout.addWidget(self._case_count_label)

        self._case_list_model = DataFrameTableModel(
            column_headers={
                "case_id": "Case ID",
                "event_count": "Events",
                "duration_days": "Days",
            },
            monospace_columns=("case_id",),
        )
        self._case_list_proxy = CaseFilterProxyModel(search_column_name="case_id")
        self._case_list_table = QTableView()
        bind_case_table(self._case_list_table, self._case_list_proxy, self._case_list_model)
        self._case_list_table.selectionModel().selectionChanged.connect(
            self._on_case_selection_changed
        )
        left_layout.addWidget(self._case_list_table, 1)

        # Right Panel: case metadata card + chronological trace table
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(8, 0, 0, 0)
        right_layout.setSpacing(10)

        meta_card = QFrame()
        meta_card.setObjectName("Card")
        meta_grid = QGridLayout(meta_card)
        meta_grid.setContentsMargins(14, 12, 14, 12)
        meta_grid.setHorizontalSpacing(20)
        meta_grid.setVerticalSpacing(6)

        self._meta_case_id = self._add_meta_field(meta_grid, 0, 0, "Case ID")
        self._meta_events = self._add_meta_field(meta_grid, 0, 1, "Event Count")
        self._meta_duration = self._add_meta_field(meta_grid, 0, 2, "Duration (days)")
        self._meta_start = self._add_meta_field(meta_grid, 1, 0, "Start Time (UTC)")
        self._meta_end = self._add_meta_field(meta_grid, 1, 1, "End Time (UTC)")
        self._meta_context = self._add_meta_field(meta_grid, 1, 2, "Evidence Context")

        right_layout.addWidget(meta_card)

        self._trace_model = DataFrameTableModel(
            column_headers={
                "event_index": "#",
                "timestamp_utc": "Timestamp (UTC)",
                "activity": "Activity",
                "lifecycle": "Lifecycle",
                "resource": "Resource",
                "evidence": "Evidence",
            },
            hidden_columns=("is_evidence",),
            evidence_flag_column="is_evidence",
            monospace_columns=("timestamp_utc", "activity", "resource"),
        )
        self._trace_table = QTableView()
        self._trace_table.setModel(self._trace_model)
        configure_table_view(self._trace_table)
        self._trace_table.setSortingEnabled(False)
        right_layout.addWidget(self._trace_table, 1)

        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([310, 800])

        layout.addWidget(splitter, 1)

    def set_log_context(self, log_ctx: LogContext) -> None:
        self._log_ctx = log_ctx
        self._results.clear()
        self._source_combo.setCurrentIndex(0)
        self._reload_case_list()

    def update_results(self, results: dict[str, AnalysisResult]) -> None:
        self._results = dict(results)
        self._reload_case_list()

    def focus_case(self, case_id: str, source_code: str = "all") -> None:
        """Select the requested source filter and highlight case_id in the trace panel."""
        idx = self._source_combo.findData(source_code)
        if idx >= 0:
            self._source_combo.setCurrentIndex(idx)
        self._search_input.setText("")

        # Find case_id inside proxy model
        col_idx = self._case_list_model.column_index("case_id")
        if col_idx >= 0:
            for proxy_row in range(self._case_list_proxy.rowCount()):
                p_idx = self._case_list_proxy.index(proxy_row, col_idx)
                s_idx = self._case_list_proxy.mapToSource(p_idx)
                if str(self._case_list_model.cell_raw_value(s_idx.row(), "case_id")) == case_id:
                    self._case_list_table.selectRow(proxy_row)
                    self._case_list_table.scrollTo(p_idx)
                    break

        self._render_case_trace(case_id)

    def _add_meta_field(self, grid: QGridLayout, row: int, col: int, label_text: str) -> QLabel:
        box = QVBoxLayout()
        box.setSpacing(2)
        title = QLabel(label_text)
        title.setObjectName("KpiSubtext")
        val = QLabel("-")
        val.setObjectName("KpiTitle")
        val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box.addWidget(title)
        box.addWidget(val)
        grid.addLayout(box, row, col)
        return val

    def _reload_case_list(self) -> None:
        if self._log_ctx is None:
            self._case_list_model.set_dataframe(pd.DataFrame())
            self._case_count_label.setText("0 cases")
            self._clear_trace()
            return

        source_code = str(self._source_combo.currentData())
        summary_df = self._log_ctx.case_summary_df

        if source_code == "all":
            list_df = summary_df[["case_id", "event_count", "duration_days"]].copy()
        else:
            res = self._results.get(source_code)
            if res is None:
                list_df = pd.DataFrame(columns=["case_id", "event_count", "duration_days"])
                self._case_count_label.setText(
                    f"Exercise {source_code} not run yet"
                )
                self._case_list_model.set_dataframe(list_df)
                self._clear_trace()
                return
            matched_ids = set(res.matched_cases_df["case_id"].astype(str)) if not res.matched_cases_df.empty else set()
            list_df = summary_df[summary_df["case_id"].isin(matched_ids)][
                ["case_id", "event_count", "duration_days"]
            ].copy()

        self._case_list_model.set_dataframe(list_df)
        self._case_list_table.resizeColumnsToContents()
        self._case_count_label.setText(f"{len(list_df):,} case(s)")

        if self._case_list_proxy.rowCount() > 0:
            self._case_list_table.selectRow(0)
            cid = extract_selected_case_id(
                self._case_list_table, self._case_list_proxy, self._case_list_model
            )
            if cid:
                self._render_case_trace(cid)
        else:
            self._clear_trace()

    def _on_search_changed(self, text: str) -> None:
        self._case_list_proxy.set_search_text(text)

    def _on_case_selection_changed(self) -> None:
        cid = extract_selected_case_id(
            self._case_list_table, self._case_list_proxy, self._case_list_model
        )
        if cid:
            self._render_case_trace(cid)

    def _render_case_trace(self, case_id: str) -> None:
        if self._log_ctx is None or case_id not in self._log_ctx.case_row_slices:
            self._clear_trace()
            return

        source_code = str(self._source_combo.currentData())
        evidence_orders: list[int] | None = None
        context_text = "Full Trace (No Exercise Highlight)"
        if source_code != "all" and source_code in self._results:
            res = self._results[source_code]
            evidence_orders = res.evidence_map.get(case_id)
            ev_len = len(evidence_orders) if evidence_orders else 0
            context_text = f"{source_code} ({ev_len} evidence event(s))"

        meta = get_case_metadata(self._log_ctx, case_id)
        self._meta_case_id.setText(meta["case_id"])
        self._meta_events.setText(f"{meta['event_count']:,}")
        self._meta_duration.setText(f"{meta['duration_days']:.4f} days")
        self._meta_start.setText(meta["start_time"].strftime("%Y-%m-%d %H:%M:%S.%f")[:-3] + "Z")
        self._meta_end.setText(meta["end_time"].strftime("%Y-%m-%d %H:%M:%S.%f")[:-3] + "Z")
        self._meta_context.setText(context_text)

        trace_df = build_trace_display_df(self._log_ctx, case_id, evidence_orders=evidence_orders)
        self._trace_model.set_dataframe(trace_df)
        self._trace_table.resizeColumnsToContents()

    def _clear_trace(self) -> None:
        for lbl in (
            self._meta_case_id,
            self._meta_events,
            self._meta_duration,
            self._meta_start,
            self._meta_end,
            self._meta_context,
        ):
            lbl.setText("-")
        self._trace_model.set_dataframe(pd.DataFrame())
