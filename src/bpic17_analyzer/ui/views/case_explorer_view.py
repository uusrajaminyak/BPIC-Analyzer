"""Case Explorer view (F07): O(1) trace inspection with dynamic log-driven activity filtering."""

from __future__ import annotations

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QLabel,
    QLineEdit,
    QSplitter,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from bpic17_analyzer.core.constants import ACTIVITY_COL, CASE_ID_COL
from bpic17_analyzer.core.explorer import build_trace_display_df, get_case_metadata
from bpic17_analyzer.core.models import AnalysisResult, LogContext
from bpic17_analyzer.ui.models.dataframe_model import CaseFilterProxyModel, DataFrameTableModel
from bpic17_analyzer.ui.views import bind_case_table, configure_table_view, extract_selected_case_id

# Display labels used ONLY when an optional FBPM Ch.11 preset has actually been executed
_PRESET_LABELS: dict[str, str] = {
    "11.7_C": "Preset 11.7 C - Successful",
    "11.7_D": "Preset 11.7 D - Unsuccessful",
    "11.7_E": "Preset 11.7 E - Canceled",
    "11.15": "Preset 11.15 - Repeated Activity",
    "11.18": "Preset 11.18 - Same-Resource",
    "11.22": "Preset 11.22 - Sequence Match",
}


class CaseExplorerView(QWidget):
    """Split-pane Case Explorer with dynamic activity filtering and chronological trace inspection."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._log_ctx: LogContext | None = None
        self._results: dict[str, AnalysisResult] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        title = QLabel("Case Explorer")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left Panel (~310px): dynamic activity filter, optional preset subset, search, case list
        left_panel = QWidget()
        left_panel.setMinimumWidth(280)
        left_panel.setMaximumWidth(400)
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 8, 0)
        left_layout.setSpacing(8)

        act_lbl = QLabel("Filter by Activity")
        act_lbl.setObjectName("KpiTitle")
        left_layout.addWidget(act_lbl)

        self._activity_combo = QComboBox()
        self._activity_combo.addItem("All Activities", userData="")
        self._activity_combo.currentIndexChanged.connect(self._reload_case_list)
        left_layout.addWidget(self._activity_combo)

        # Dynamic Preset Subset filter (hidden unless user has run a Ch.11 preset)
        self._source_label = QLabel("Preset Evidence Subset")
        self._source_label.setObjectName("KpiTitle")
        self._source_label.setVisible(False)
        left_layout.addWidget(self._source_label)

        self._source_combo = QComboBox()
        self._source_combo.addItem("All Active Cases", userData="all")
        self._source_combo.currentIndexChanged.connect(self._reload_case_list)
        self._source_combo.setVisible(False)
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
        self._meta_context = self._add_meta_field(meta_grid, 1, 2, "Filter Context")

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
        self._rebuild_activity_options(log_ctx)
        self._rebuild_preset_options()
        self._reload_case_list()

    def update_results(self, results: dict[str, AnalysisResult]) -> None:
        self._results = dict(results)
        self._rebuild_preset_options()
        self._reload_case_list()

    def focus_case(self, case_id: str, source_code: str = "all") -> None:
        """Select the requested subset (if available) and highlight case_id in the trace panel."""
        # Reset activity filter so the target case is always visible
        self._activity_combo.blockSignals(True)
        self._activity_combo.setCurrentIndex(0)
        self._activity_combo.blockSignals(False)

        self._source_combo.blockSignals(True)
        idx = self._source_combo.findData(source_code)
        self._source_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self._source_combo.blockSignals(False)

        self._search_input.setText("")
        self._reload_case_list()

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

    def _rebuild_activity_options(self, log_ctx: LogContext) -> None:
        self._activity_combo.blockSignals(True)
        self._activity_combo.clear()
        self._activity_combo.addItem("All Activities", userData="")
        if not log_ctx.events_df.empty and ACTIVITY_COL in log_ctx.events_df.columns:
            activities = sorted(
                log_ctx.events_df[ACTIVITY_COL].dropna().astype(str).unique().tolist()
            )
            for act in activities:
                self._activity_combo.addItem(act, userData=act)
        self._activity_combo.setCurrentIndex(0)
        self._activity_combo.blockSignals(False)

    def _rebuild_preset_options(self) -> None:
        prev_code = str(self._source_combo.currentData() or "all")
        available_codes = [
            code for code in _PRESET_LABELS if code in self._results
        ]
        for code in sorted(self._results):
            if code not in available_codes and code not in ("11.7_A", "11.7_B"):
                available_codes.append(code)

        self._source_combo.blockSignals(True)
        self._source_combo.clear()
        self._source_combo.addItem("All Active Cases", userData="all")
        for code in available_codes:
            label = _PRESET_LABELS.get(code, f"Preset {code}")
            self._source_combo.addItem(label, userData=code)

        has_presets = len(available_codes) > 0
        self._source_label.setVisible(has_presets)
        self._source_combo.setVisible(has_presets)

        idx = self._source_combo.findData(prev_code)
        self._source_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self._source_combo.blockSignals(False)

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

        source_code = str(self._source_combo.currentData() or "all")
        selected_activity = str(self._activity_combo.currentData() or "")
        summary_df = self._log_ctx.case_summary_df
        total_active = len(summary_df)

        if source_code == "all" or source_code not in self._results:
            list_df = summary_df[["case_id", "event_count", "duration_days"]].copy()
        else:
            res = self._results[source_code]
            matched_ids = (
                set(res.matched_cases_df["case_id"].astype(str))
                if not res.matched_cases_df.empty
                else set()
            )
            list_df = summary_df[summary_df["case_id"].isin(matched_ids)][
                ["case_id", "event_count", "duration_days"]
            ].copy()

        if selected_activity and not list_df.empty:
            events_df = self._log_ctx.events_df
            act_case_ids = set(
                events_df.loc[
                    events_df[ACTIVITY_COL].astype(str) == selected_activity, CASE_ID_COL
                ]
                .astype(str)
                .unique()
            )
            list_df = list_df[list_df["case_id"].isin(act_case_ids)].copy()

        self._case_list_model.set_dataframe(list_df)
        self._case_list_table.resizeColumnsToContents()
        if selected_activity or (source_code != "all" and source_code in self._results):
            self._case_count_label.setText(f"{len(list_df):,} of {total_active:,} case(s)")
        else:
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

        source_code = str(self._source_combo.currentData() or "all")
        selected_activity = str(self._activity_combo.currentData() or "")
        evidence_orders: list[int] | None = None
        if source_code != "all" and source_code in self._results:
            res = self._results[source_code]
            evidence_orders = res.evidence_map.get(case_id)
            ev_len = len(evidence_orders) if evidence_orders else 0
            context_text = f"Preset {source_code} ({ev_len} evidence event(s))"
        elif selected_activity:
            context_text = f"Contains '{selected_activity}'"
        else:
            context_text = "Active Log"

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
