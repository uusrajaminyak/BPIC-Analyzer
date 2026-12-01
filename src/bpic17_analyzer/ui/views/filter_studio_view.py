"""Filter Studio view (Disco-style general-purpose case-level filter pipeline)."""

from __future__ import annotations

import uuid
from typing import Any

import pandas as pd
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from bpic17_analyzer.core.constants import ACTIVITY_COL, RESOURCE_COL
from bpic17_analyzer.core.filters import (
    FilterExecutionSummary,
    FilterRule,
    FilterRuleType,
    describe_filter_rule,
    get_filter_options,
)
from bpic17_analyzer.core.models import LogContext
from bpic17_analyzer.ui.models.dataframe_model import CaseFilterProxyModel, DataFrameTableModel
from bpic17_analyzer.ui.views import bind_case_table, extract_selected_case_id
from bpic17_analyzer.ui.widgets.kpi_card import KpiCard

_RULE_TYPES: list[tuple[FilterRuleType, str]] = [
    ("activity_contains", "Activity / Resource Contains"),
    ("activity_exclude", "Activity / Resource Exclude"),
    ("endpoints", "Endpoints (Start / End Activity)"),
    ("follower", "Follower Relation (Eventually / Directly)"),
    ("rework", "Rework & Optional Same-Resource"),
    ("duration", "Case Duration Range (days)"),
]


class FilterStudioView(QWidget):
    """Dynamic general-purpose case filter builder with live impact preview."""

    applyFiltersRequested = Signal(list)  # list[FilterRule]
    resetFiltersRequested = Signal()
    inspectCaseRequested = Signal(str, str)  # (case_id, source_code)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._options: dict[str, Any] = {}
        self._rules: list[FilterRule] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        header = QVBoxLayout()
        header.setSpacing(2)
        title = QLabel("Filter Studio")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Compose dynamic case-level filters on any XES event log without cutting traces. "
            "The resulting Active Working Log feeds Overview, Case Explorer, and Process Discovery."
        )
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        header.addWidget(title)
        header.addWidget(subtitle)
        layout.addLayout(header)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left Panel (~380px): Filter Builder & Pipeline
        left_panel = QFrame()
        left_panel.setObjectName("Card")
        left_panel.setMinimumWidth(340)
        left_panel.setMaximumWidth(460)
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(14, 14, 14, 14)
        left_layout.setSpacing(10)

        builder_lbl = QLabel("Add Filter Rule")
        builder_lbl.setObjectName("SectionTitle")
        left_layout.addWidget(builder_lbl)

        self._type_combo = QComboBox()
        for rtype, label in _RULE_TYPES:
            self._type_combo.addItem(label, userData=rtype)
        self._type_combo.currentIndexChanged.connect(self._on_rule_type_changed)
        left_layout.addWidget(self._type_combo)

        self._form_stack = QStackedWidget()
        self._build_rule_forms()
        left_layout.addWidget(self._form_stack)

        self._add_rule_btn = QPushButton("Add Rule to Pipeline")
        self._add_rule_btn.clicked.connect(self._add_current_rule)
        left_layout.addWidget(self._add_rule_btn)

        pipe_lbl = QLabel("Active Filter Pipeline (AND Logic)")
        pipe_lbl.setObjectName("SectionTitle")
        left_layout.addWidget(pipe_lbl)

        self._rules_list = QListWidget()
        self._rules_list.itemChanged.connect(self._on_rule_item_toggled)
        left_layout.addWidget(self._rules_list, 1)

        remove_row = QHBoxLayout()
        self._remove_rule_btn = QPushButton("Remove Selected")
        self._remove_rule_btn.clicked.connect(self._remove_selected_rule)
        self._clear_btn = QPushButton("Clear All Filters")
        self._clear_btn.clicked.connect(self._clear_all_filters)
        remove_row.addWidget(self._remove_rule_btn)
        remove_row.addWidget(self._clear_btn)
        left_layout.addLayout(remove_row)

        self._apply_btn = QPushButton("Apply Filters")
        self._apply_btn.setObjectName("PrimaryButton")
        self._apply_btn.clicked.connect(self._emit_apply_filters)
        left_layout.addWidget(self._apply_btn)

        # Right Panel: Live Filter Impact Preview
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(10, 0, 0, 0)
        right_layout.setSpacing(10)

        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self._kpi_cases = KpiCard("Retained Cases", "-", tag="SUBSET")
        self._kpi_events = KpiCard("Retained Events", "-", tag="EVENTS")
        self._kpi_duration = KpiCard("Filtered Mean Duration (days)", "-", tag="UNFILTERED TRACE")
        for card in (self._kpi_cases, self._kpi_events, self._kpi_duration):
            kpi_row.addWidget(card, 1)
        right_layout.addLayout(kpi_row)

        self._warn_banner = QFrame()
        self._warn_banner.setObjectName("WarningBanner")
        wb_layout = QVBoxLayout(self._warn_banner)
        wb_layout.setContentsMargins(10, 8, 10, 8)
        self._warn_label = QLabel("")
        self._warn_label.setObjectName("WarningBannerText")
        self._warn_label.setWordWrap(True)
        wb_layout.addWidget(self._warn_label)
        self._warn_banner.setVisible(False)
        right_layout.addWidget(self._warn_banner)

        self._summary_label = QLabel("Active Scope: Full Log (no filters applied).")
        self._summary_label.setObjectName("PageSubtitle")
        self._summary_label.setWordWrap(True)
        right_layout.addWidget(self._summary_label)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Search retained Case ID...")
        self._search_input.textChanged.connect(self._on_search_changed)
        self._inspect_btn = QPushButton("Inspect in Case Explorer")
        self._inspect_btn.setObjectName("PrimaryButton")
        self._inspect_btn.setEnabled(False)
        self._inspect_btn.clicked.connect(self._inspect_selected)
        bar.addWidget(self._search_input, 1)
        bar.addWidget(self._inspect_btn)
        right_layout.addLayout(bar)

        self._preview_model = DataFrameTableModel(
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
        self._preview_proxy = CaseFilterProxyModel(search_column_name="case_id")
        self._preview_table = QTableView()
        bind_case_table(self._preview_table, self._preview_proxy, self._preview_model)
        self._preview_table.doubleClicked.connect(lambda _idx: self._inspect_selected())
        self._preview_table.selectionModel().selectionChanged.connect(self._update_inspect_state)
        right_layout.addWidget(self._preview_table, 1)

        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([380, 740])

        layout.addWidget(splitter, 1)

    def _build_rule_forms(self) -> None:
        # 0: activity_contains
        w_contains = QWidget()
        f_contains = QFormLayout(w_contains)
        f_contains.setContentsMargins(0, 4, 0, 4)
        self._contains_attr = QComboBox()
        self._contains_attr.addItem("Activity (concept:name)", userData=ACTIVITY_COL)
        self._contains_attr.addItem("Resource (org:resource)", userData=RESOURCE_COL)
        self._contains_attr.currentIndexChanged.connect(self._refresh_contains_values)
        self._contains_value = QComboBox()
        f_contains.addRow("Attribute:", self._contains_attr)
        f_contains.addRow("Value:", self._contains_value)
        self._form_stack.addWidget(w_contains)

        # 1: activity_exclude
        w_exclude = QWidget()
        f_exclude = QFormLayout(w_exclude)
        f_exclude.setContentsMargins(0, 4, 0, 4)
        self._exclude_attr = QComboBox()
        self._exclude_attr.addItem("Activity (concept:name)", userData=ACTIVITY_COL)
        self._exclude_attr.addItem("Resource (org:resource)", userData=RESOURCE_COL)
        self._exclude_attr.currentIndexChanged.connect(self._refresh_exclude_values)
        self._exclude_value = QComboBox()
        f_exclude.addRow("Attribute:", self._exclude_attr)
        f_exclude.addRow("Exclude Value:", self._exclude_value)
        self._form_stack.addWidget(w_exclude)

        # 2: endpoints
        w_ep = QWidget()
        f_ep = QFormLayout(w_ep)
        f_ep.setContentsMargins(0, 4, 0, 4)
        self._ep_start = QComboBox()
        self._ep_end = QComboBox()
        f_ep.addRow("Start Activity:", self._ep_start)
        f_ep.addRow("End Activity:", self._ep_end)
        self._form_stack.addWidget(w_ep)

        # 3: follower
        w_fol = QWidget()
        f_fol = QFormLayout(w_fol)
        f_fol.setContentsMargins(0, 4, 0, 4)
        self._fol_first = QComboBox()
        self._fol_relation = QComboBox()
        self._fol_relation.addItem("Eventually Follows (i < j)", userData="eventually")
        self._fol_relation.addItem("Directly Follows (j = i + 1)", userData="directly")
        self._fol_second = QComboBox()
        f_fol.addRow("First Activity:", self._fol_first)
        f_fol.addRow("Relation:", self._fol_relation)
        f_fol.addRow("Second Activity:", self._fol_second)
        self._form_stack.addWidget(w_fol)

        # 4: rework
        w_rw = QWidget()
        f_rw = QFormLayout(w_rw)
        f_rw.setContentsMargins(0, 4, 0, 4)
        self._rw_activity = QComboBox()
        self._rw_min_count = QSpinBox()
        self._rw_min_count.setRange(2, 1000)
        self._rw_min_count.setValue(2)
        self._rw_lifecycle = QComboBox()
        self._rw_same_res = QCheckBox("Same identified org:resource (excludes UNKNOWN)")
        f_rw.addRow("Activity:", self._rw_activity)
        f_rw.addRow("Min Count:", self._rw_min_count)
        f_rw.addRow("Lifecycle:", self._rw_lifecycle)
        f_rw.addRow("", self._rw_same_res)
        self._form_stack.addWidget(w_rw)

        # 5: duration
        w_dur = QWidget()
        f_dur = QFormLayout(w_dur)
        f_dur.setContentsMargins(0, 4, 0, 4)
        self._dur_min = QDoubleSpinBox()
        self._dur_min.setRange(0.0, 100000.0)
        self._dur_min.setDecimals(2)
        self._dur_max = QDoubleSpinBox()
        self._dur_max.setRange(0.0, 100000.0)
        self._dur_max.setDecimals(2)
        self._dur_max.setValue(365.0)
        f_dur.addRow("Min Duration (days):", self._dur_min)
        f_dur.addRow("Max Duration (days):", self._dur_max)
        self._form_stack.addWidget(w_dur)

    def configure_for_raw_log(self, raw_ctx: LogContext) -> None:
        """Populate all dynamic filter dropdowns from raw_ctx and clear prior pipeline."""
        self._options = get_filter_options(raw_ctx)
        self._rules.clear()
        self._rules_list.clear()

        activities: list[str] = self._options["activities"]
        lifecycles: list[str] = self._options["lifecycles"]

        self._refresh_contains_values()
        self._refresh_exclude_values()

        for combo in (self._ep_start, self._ep_end):
            combo.clear()
            combo.addItem("(Any)", userData="")
            for act in activities:
                combo.addItem(act, userData=act)

        for combo in (self._fol_first, self._fol_second, self._rw_activity):
            combo.clear()
            for act in activities:
                combo.addItem(act, userData=act)

        self._rw_lifecycle.clear()
        self._rw_lifecycle.addItem("ALL (Any Lifecycle)", userData="ALL")
        for lc in lifecycles:
            self._rw_lifecycle.addItem(lc, userData=lc)
        self._rw_same_res.setChecked(False)
        self._rw_same_res.setEnabled(bool(self._options["has_resource"]))

        max_d = max(0.01, float(self._options["max_duration_days"]))
        self._dur_min.setValue(0.0)
        self._dur_max.setValue(round(max_d + 0.01, 2))

        self.set_active_log_preview(raw_ctx, None, raw_ctx)

    def set_active_log_preview(
        self,
        active_ctx: LogContext,
        summary: FilterExecutionSummary | None,
        raw_ctx: LogContext | None = None,
    ) -> None:
        """Update right-side KPI cards, warnings, and retained case preview table."""
        orig_cases = (
            summary.original_case_count
            if summary is not None
            else (len(raw_ctx.case_summary_df) if raw_ctx is not None else len(active_ctx.case_summary_df))
        )
        orig_events = (
            summary.original_event_count
            if summary is not None
            else (len(raw_ctx.events_df) if raw_ctx is not None else len(active_ctx.events_df))
        )
        ret_cases = len(active_ctx.case_summary_df)
        ret_events = len(active_ctx.events_df)
        pct = (ret_cases / orig_cases * 100.0) if orig_cases > 0 else 0.0
        mean_d = (
            summary.filtered_mean_duration_days
            if summary is not None
            else (float(active_ctx.case_summary_df["duration_days"].mean()) if ret_cases > 0 else None)
        )

        self._kpi_cases.set_value(
            f"{ret_cases:,} / {orig_cases:,}",
            subtext=f"{pct:.1f}% retained",
        )
        self._kpi_events.set_value(
            f"{ret_events:,}",
            subtext=f"of {orig_events:,} total events",
        )
        self._kpi_duration.set_value(
            f"{mean_d:.2f} days" if mean_d is not None else "N/A",
            subtext="from full unfiltered traces" if mean_d is not None else "0 retained cases",
            tooltip=f"Exact mean: {mean_d:.6f} days" if mean_d is not None else "",
        )

        if summary is not None and summary.applied_rule_count > 0:
            self._summary_label.setText(
                f"Active Filtered Subset ({summary.applied_rule_count} rule(s)): "
                + " AND ".join(summary.active_rule_summaries)
            )
            if summary.warnings:
                self._warn_label.setText(" | ".join(summary.warnings))
                self._warn_banner.setVisible(True)
            else:
                self._warn_banner.setVisible(False)
        else:
            self._summary_label.setText("Active Scope: Full Log (no filters applied).")
            self._warn_banner.setVisible(False)

        self._preview_model.set_dataframe(active_ctx.case_summary_df)
        self._preview_table.resizeColumnsToContents()
        self._update_inspect_state()

    def _on_rule_type_changed(self, index: int) -> None:
        self._form_stack.setCurrentIndex(index)

    def _refresh_contains_values(self) -> None:
        attr = str(self._contains_attr.currentData())
        vals = (
            self._options.get("resources", [])
            if attr == RESOURCE_COL
            else self._options.get("activities", [])
        )
        self._contains_value.clear()
        for v in vals:
            self._contains_value.addItem(v, userData=v)

    def _refresh_exclude_values(self) -> None:
        attr = str(self._exclude_attr.currentData())
        vals = (
            self._options.get("resources", [])
            if attr == RESOURCE_COL
            else self._options.get("activities", [])
        )
        self._exclude_value.clear()
        for v in vals:
            self._exclude_value.addItem(v, userData=v)

    def _add_current_rule(self) -> None:
        rtype: FilterRuleType = self._type_combo.currentData()
        rule_id = uuid.uuid4().hex[:8]
        params: dict[str, Any] = {}

        if rtype == "activity_contains":
            val = self._contains_value.currentData()
            if not val:
                return
            params = {
                "attribute": str(self._contains_attr.currentData()),
                "values": [str(val)],
                "match_mode": "any",
            }
        elif rtype == "activity_exclude":
            val = self._exclude_value.currentData()
            if not val:
                return
            params = {
                "attribute": str(self._exclude_attr.currentData()),
                "values": [str(val)],
            }
        elif rtype == "endpoints":
            start_v = str(self._ep_start.currentData() or "")
            end_v = str(self._ep_end.currentData() or "")
            if not start_v and not end_v:
                return
            params = {
                "start_activities": [start_v] if start_v else [],
                "end_activities": [end_v] if end_v else [],
            }
        elif rtype == "follower":
            first_v = str(self._fol_first.currentData() or "")
            second_v = str(self._fol_second.currentData() or "")
            if not first_v or not second_v:
                return
            params = {
                "first_activity": first_v,
                "second_activity": second_v,
                "relation": str(self._fol_relation.currentData()),
            }
        elif rtype == "rework":
            act_v = str(self._rw_activity.currentData() or "")
            if not act_v:
                return
            lc_v = str(self._rw_lifecycle.currentData() or "ALL")
            params = {
                "activity": act_v,
                "min_count": int(self._rw_min_count.value()),
                "lifecycle": None if lc_v == "ALL" else lc_v,
                "same_resource": bool(self._rw_same_res.isChecked()),
            }
        elif rtype == "duration":
            lo = float(self._dur_min.value())
            hi = float(self._dur_max.value())
            if hi < lo:
                lo, hi = hi, lo
            params = {"min_days": lo, "max_days": hi}

        rule = FilterRule(rule_id=rule_id, rule_type=rtype, enabled=True, params=params)
        summary_text = describe_filter_rule(rule)
        rule = FilterRule(
            rule_id=rule_id,
            rule_type=rtype,
            enabled=True,
            params=params,
            summary=summary_text,
        )
        self._rules.append(rule)
        self._rebuild_rules_list()

    def _rebuild_rules_list(self) -> None:
        self._rules_list.blockSignals(True)
        self._rules_list.clear()
        for rule in self._rules:
            item = QListWidgetItem(describe_filter_rule(rule))
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked if rule.enabled else Qt.CheckState.Unchecked
            )
            item.setData(Qt.ItemDataRole.UserRole, rule.rule_id)
            self._rules_list.addItem(item)
        self._rules_list.blockSignals(False)

    def _on_rule_item_toggled(self, item: QListWidgetItem) -> None:
        rid = str(item.data(Qt.ItemDataRole.UserRole))
        enabled = item.checkState() == Qt.CheckState.Checked
        self._rules = [
            FilterRule(
                rule_id=r.rule_id,
                rule_type=r.rule_type,
                enabled=enabled if r.rule_id == rid else r.enabled,
                params=r.params,
                summary=r.summary,
            )
            for r in self._rules
        ]

    def _remove_selected_rule(self) -> None:
        row = self._rules_list.currentRow()
        if 0 <= row < len(self._rules):
            self._rules.pop(row)
            self._rebuild_rules_list()

    def _clear_all_filters(self) -> None:
        self._rules.clear()
        self._rules_list.clear()
        self.resetFiltersRequested.emit()

    def _emit_apply_filters(self) -> None:
        self.applyFiltersRequested.emit(list(self._rules))

    def _on_search_changed(self, text: str) -> None:
        self._preview_proxy.set_search_text(text)

    def _update_inspect_state(self) -> None:
        cid = extract_selected_case_id(
            self._preview_table, self._preview_proxy, self._preview_model
        )
        self._inspect_btn.setEnabled(cid is not None)

    def _inspect_selected(self) -> None:
        cid = extract_selected_case_id(
            self._preview_table, self._preview_proxy, self._preview_model
        )
        if cid:
            self.inspectCaseRequested.emit(cid, "all")
