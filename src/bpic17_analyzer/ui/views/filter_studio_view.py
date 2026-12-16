"""Filter Studio view: general-purpose event-level & case-level filter pipeline with XES export."""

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
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTableView,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from bpic17_analyzer.core.constants import (
    ACTIVITY_COL,
    CASE_ID_COL,
    INTERNAL_COLUMNS,
    LIFECYCLE_COL,
    LOCAL_TIMESTAMP_COL,
    RESOURCE_COL,
    TIMESTAMP_COL,
    TZ_OFFSET_COL,
)
from bpic17_analyzer.core.filters import (
    FilterExecutionSummary,
    FilterRule,
    FilterRuleType,
    describe_filter_rule,
    get_filter_options,
)
from bpic17_analyzer.core.models import LogContext
from bpic17_analyzer.core.overview import compute_activity_case_stats, compute_process_variants
from bpic17_analyzer.ui.models.dataframe_model import CaseFilterProxyModel, DataFrameTableModel
from bpic17_analyzer.ui.views import bind_case_table, configure_table_view, extract_selected_case_id
from bpic17_analyzer.ui.widgets.kpi_card import KpiCard

_MAX_EVENT_PREVIEW_ROWS = 5000

_RULE_TYPES: list[tuple[FilterRuleType, str]] = [
    ("event_activity", "[Event] Activity Filter (Prefix / Exact)"),
    ("event_lifecycle", "[Event] Lifecycle Filter"),
    ("case_attribute_numeric", "[Case] Attribute Numeric Range"),
    ("activity_contains", "[Case] Activity / Resource Contains"),
    ("activity_exclude", "[Case] Activity / Resource Exclude"),
    ("endpoints", "[Case] Endpoints (Start / End Activity)"),
    ("time_window", "[Case] Time Filter (Original TZ / UTC)"),
    ("variant_top_k", "[Case] Top-K Process Variants"),
    ("follower", "[Case] Follower Relation"),
    ("rework", "[Case] Rework & Optional Same-Resource"),
    ("duration", "[Case] Duration Range (days)"),
]


class FilterStudioView(QWidget):
    """Dynamic general-purpose event/case filter builder with live stats, preview, and XES export."""

    applyFiltersRequested = Signal(list)  # list[FilterRule]
    resetFiltersRequested = Signal()
    inspectCaseRequested = Signal(str, str)  # (case_id, source_code)
    exportXesRequested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._options: dict[str, Any] = {}
        self._rules: list[FilterRule] = []
        self._has_events = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel("Filter Studio")
        title.setObjectName("PageTitle")
        self._export_xes_btn = QPushButton("Export Sublog (.xes)")
        self._export_xes_btn.setEnabled(False)
        self._export_xes_btn.setToolTip("Save the active filtered event log in standard XES format")
        self._export_xes_btn.clicked.connect(self.exportXesRequested.emit)
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self._export_xes_btn)
        layout.addLayout(header)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left Panel (~390px): Dynamic Filter Builder & Pipeline
        left_panel = QFrame()
        left_panel.setObjectName("Card")
        left_panel.setMinimumWidth(350)
        left_panel.setMaximumWidth(470)
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(14, 12, 14, 12)
        left_layout.setSpacing(8)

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

        # Right Panel: Live Filter Impact KPIs + Multi-Tab Preview
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(10, 0, 0, 0)
        right_layout.setSpacing(8)

        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(8)
        self._kpi_cases = KpiCard("Cases", "-")
        self._kpi_events = KpiCard("Events", "-")
        self._kpi_activities = KpiCard("Unique Activities", "-")
        self._kpi_variants = KpiCard("Process Variants", "-")
        for card in (
            self._kpi_cases,
            self._kpi_events,
            self._kpi_activities,
            self._kpi_variants,
        ):
            kpi_row.addWidget(card, 1)
        right_layout.addLayout(kpi_row)

        self._warn_banner = QFrame()
        self._warn_banner.setObjectName("WarningBanner")
        wb_layout = QVBoxLayout(self._warn_banner)
        wb_layout.setContentsMargins(10, 6, 10, 6)
        self._warn_label = QLabel("")
        self._warn_label.setObjectName("WarningBannerText")
        self._warn_label.setWordWrap(True)
        wb_layout.addWidget(self._warn_label)
        self._warn_banner.setVisible(False)
        right_layout.addWidget(self._warn_banner)

        self._summary_label = QLabel("Active Scope: Full Log (no filters applied).")
        self._summary_label.setObjectName("KpiSubtext")
        self._summary_label.setWordWrap(True)
        right_layout.addWidget(self._summary_label)

        # 4-Tab Preview: Retained Cases | Filtered Event Log | Activities & Stats | Process Variants
        self._preview_tabs = QTabWidget()

        # Tab 0: Retained Cases
        cases_tab = QWidget()
        cases_layout = QVBoxLayout(cases_tab)
        cases_layout.setContentsMargins(6, 6, 6, 6)
        cases_layout.setSpacing(6)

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
        cases_layout.addLayout(bar)

        self._preview_model = DataFrameTableModel(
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
        self._preview_proxy = CaseFilterProxyModel(search_column_name="case_id")
        self._preview_table = QTableView()
        bind_case_table(self._preview_table, self._preview_proxy, self._preview_model)
        self._preview_table.doubleClicked.connect(lambda _idx: self._inspect_selected())
        self._preview_table.selectionModel().selectionChanged.connect(self._update_inspect_state)
        cases_layout.addWidget(self._preview_table, 1)
        self._preview_tabs.addTab(cases_tab, "Retained Cases")

        # Tab 1: Filtered Event Log
        events_tab = QWidget()
        events_layout = QVBoxLayout(events_tab)
        events_layout.setContentsMargins(6, 6, 6, 6)
        events_layout.setSpacing(6)

        self._event_preview_note = QLabel("")
        self._event_preview_note.setObjectName("KpiSubtext")
        events_layout.addWidget(self._event_preview_note)

        self._events_preview_model = DataFrameTableModel(
            monospace_columns=(CASE_ID_COL, ACTIVITY_COL, "Timestamp (Original)", TIMESTAMP_COL),
        )
        self._events_preview_table = QTableView()
        self._events_preview_table.setModel(self._events_preview_model)
        configure_table_view(self._events_preview_table)
        self._events_preview_table.setSortingEnabled(False)
        events_layout.addWidget(self._events_preview_table, 1)
        self._preview_tabs.addTab(events_tab, "Filtered Event Log")

        # Tab 2: Activities & Stats (plus Removed Activities notice)
        act_tab = QWidget()
        act_layout = QVBoxLayout(act_tab)
        act_layout.setContentsMargins(6, 6, 6, 6)
        act_layout.setSpacing(6)

        self._removed_act_label = QLabel("")
        self._removed_act_label.setObjectName("WarningBannerText")
        self._removed_act_label.setWordWrap(True)
        self._removed_act_label.setVisible(False)
        act_layout.addWidget(self._removed_act_label)

        self._act_stats_model = DataFrameTableModel(
            column_headers={
                "activity": "Activity",
                "event_count": "Events",
                "case_count": "Cases",
                "percentage_of_cases": "% of Retained Cases",
            },
            monospace_columns=("activity",),
        )
        self._act_stats_proxy = CaseFilterProxyModel(search_column_name="activity")
        self._act_stats_proxy.setSourceModel(self._act_stats_model)
        self._act_stats_table = QTableView()
        self._act_stats_table.setModel(self._act_stats_proxy)
        configure_table_view(self._act_stats_table)
        act_layout.addWidget(self._act_stats_table, 1)
        self._preview_tabs.addTab(act_tab, "Activities & Stats")

        # Tab 3: Process Variants
        var_tab = QWidget()
        var_layout = QVBoxLayout(var_tab)
        var_layout.setContentsMargins(6, 6, 6, 6)
        var_layout.setSpacing(6)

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
        var_layout.addWidget(self._variants_table, 1)
        self._preview_tabs.addTab(var_tab, "Process Variants")

        right_layout.addWidget(self._preview_tabs, 1)

        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([390, 750])

        layout.addWidget(splitter, 1)

    def _build_rule_forms(self) -> None:
        # 0: event_activity
        w_ev_act = QWidget()
        f_ev_act = QFormLayout(w_ev_act)
        f_ev_act.setContentsMargins(0, 4, 0, 4)
        self._ev_act_mode = QComboBox()
        self._ev_act_mode.addItem("Keep matching events", userData="keep")
        self._ev_act_mode.addItem("Exclude matching events", userData="exclude")
        self._ev_act_prefix = QLineEdit()
        self._ev_act_prefix.setPlaceholderText("Prefix (e.g. A_ ) or leave empty to use dropdown")
        self._ev_act_exact = QComboBox()
        f_ev_act.addRow("Mode:", self._ev_act_mode)
        f_ev_act.addRow("Prefix:", self._ev_act_prefix)
        f_ev_act.addRow("Or Activity:", self._ev_act_exact)
        self._form_stack.addWidget(w_ev_act)

        # 1: event_lifecycle
        w_ev_lc = QWidget()
        f_ev_lc = QFormLayout(w_ev_lc)
        f_ev_lc.setContentsMargins(0, 4, 0, 4)
        self._ev_lc_mode = QComboBox()
        self._ev_lc_mode.addItem("Keep matching events", userData="keep")
        self._ev_lc_mode.addItem("Exclude matching events", userData="exclude")
        self._ev_lc_val = QComboBox()
        f_ev_lc.addRow("Mode:", self._ev_lc_mode)
        f_ev_lc.addRow("Lifecycle:", self._ev_lc_val)
        self._form_stack.addWidget(w_ev_lc)

        # 2: case_attribute_numeric
        w_attr_num = QWidget()
        f_attr_num = QFormLayout(w_attr_num)
        f_attr_num.setContentsMargins(0, 4, 0, 4)
        self._num_attr_combo = QComboBox()
        self._num_attr_combo.currentIndexChanged.connect(self._on_numeric_attr_changed)
        self._num_min = QDoubleSpinBox()
        self._num_min.setRange(-1e12, 1e12)
        self._num_min.setDecimals(2)
        self._num_max = QDoubleSpinBox()
        self._num_max.setRange(-1e12, 1e12)
        self._num_max.setDecimals(2)
        f_attr_num.addRow("Attribute:", self._num_attr_combo)
        f_attr_num.addRow("Min (inclusive):", self._num_min)
        f_attr_num.addRow("Max (inclusive):", self._num_max)
        self._form_stack.addWidget(w_attr_num)

        # 3: activity_contains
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

        # 4: activity_exclude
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

        # 5: endpoints
        w_ep = QWidget()
        f_ep = QFormLayout(w_ep)
        f_ep.setContentsMargins(0, 4, 0, 4)
        self._ep_start = QComboBox()
        self._ep_end = QComboBox()
        f_ep.addRow("Start Activity:", self._ep_start)
        f_ep.addRow("End Activity:", self._ep_end)
        self._form_stack.addWidget(w_ep)

        # 6: time_window
        w_time = QWidget()
        f_time = QFormLayout(w_time)
        f_time.setContentsMargins(0, 4, 0, 4)
        self._time_scope = QComboBox()
        self._time_scope.addItem("Case Start (first event)", userData="case_start")
        self._time_scope.addItem("Case End (last event)", userData="case_end")
        self._time_scope.addItem("Any Event in range", userData="any_event")
        self._time_scope.addItem("Has Event After (Start >)", userData="has_event_after")
        self._time_scope.addItem("Has Event Before (End <)", userData="has_event_before")
        self._time_tz = QComboBox()
        self._time_tz.addItem("Original Timezone (XES)", userData="original")
        self._time_tz.addItem("UTC", userData="utc")
        self._time_start = QLineEdit()
        self._time_start.setPlaceholderText("YYYY-MM-DD or YYYY-MM-DD HH:MM:SS")
        self._time_end = QLineEdit()
        self._time_end.setPlaceholderText("YYYY-MM-DD or YYYY-MM-DD HH:MM:SS")
        f_time.addRow("Scope:", self._time_scope)
        f_time.addRow("Timezone:", self._time_tz)
        f_time.addRow("Start (incl.):", self._time_start)
        f_time.addRow("End (incl.):", self._time_end)
        self._form_stack.addWidget(w_time)

        # 7: variant_top_k
        w_var = QWidget()
        f_var = QFormLayout(w_var)
        f_var.setContentsMargins(0, 4, 0, 4)
        self._var_top_k = QSpinBox()
        self._var_top_k.setRange(1, 100000)
        self._var_top_k.setValue(5)
        f_var.addRow("Top K Variants:", self._var_top_k)
        self._form_stack.addWidget(w_var)

        # 8: follower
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

        # 9: rework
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

        # 10: duration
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
        num_attrs: list[dict[str, Any]] = self._options.get("numeric_attributes", [])

        # Event activity form
        self._ev_act_prefix.clear()
        self._ev_act_exact.clear()
        for act in activities:
            self._ev_act_exact.addItem(act, userData=act)

        # Event lifecycle form
        self._ev_lc_val.clear()
        for lc in lifecycles:
            self._ev_lc_val.addItem(lc, userData=lc)

        # Numeric case attributes form
        self._num_attr_combo.blockSignals(True)
        self._num_attr_combo.clear()
        for item in num_attrs:
            self._num_attr_combo.addItem(item["column"], userData=item)
        self._num_attr_combo.blockSignals(False)
        self._on_numeric_attr_changed()

        # Time window defaults from original local bounds
        min_loc = self._options.get("min_local_timestamp")
        max_loc = self._options.get("max_local_timestamp")
        if pd.notna(min_loc):
            self._time_start.setText(pd.Timestamp(min_loc).strftime("%Y-%m-%d %H:%M:%S"))
        else:
            self._time_start.clear()
        if pd.notna(max_loc):
            self._time_end.setText(pd.Timestamp(max_loc).strftime("%Y-%m-%d %H:%M:%S"))
        else:
            self._time_end.clear()

        # Variants top-k max
        total_vars = max(1, int(self._options.get("variant_count", 1)))
        self._var_top_k.setRange(1, total_vars)
        self._var_top_k.setValue(min(5, total_vars))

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
        """Update KPI cards, warnings, retained cases, filtered events, activities, and variants."""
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

        self._has_events = ret_events > 0
        self._export_xes_btn.setEnabled(self._has_events)

        if summary is not None:
            orig_acts = summary.original_unique_activities
            ret_acts = summary.retained_unique_activities
            removed_acts = summary.removed_activities
            act_stats_df = summary.activity_stats_df
            variants_df = summary.variants_df
            ret_variants = summary.retained_variant_count
            mean_d = summary.filtered_mean_duration_days
        else:
            orig_acts = (
                int(raw_ctx.events_df[ACTIVITY_COL].nunique())
                if raw_ctx is not None and not raw_ctx.events_df.empty
                else int(active_ctx.events_df[ACTIVITY_COL].nunique())
            )
            ret_acts = int(active_ctx.events_df[ACTIVITY_COL].nunique()) if ret_events > 0 else 0
            removed_acts = []
            act_stats_df = compute_activity_case_stats(active_ctx.events_df, ret_cases)
            variants_df = compute_process_variants(active_ctx.events_df)
            ret_variants = int(len(variants_df))
            mean_d = (
                float(active_ctx.case_summary_df["duration_days"].mean()) if ret_cases > 0 else None
            )

        self._kpi_cases.set_value(
            f"{ret_cases:,}",
            subtext=f"{pct:.2f}% of {orig_cases:,}",
        )
        self._kpi_events.set_value(
            f"{ret_events:,}",
            subtext=f"of {orig_events:,} events",
        )
        self._kpi_activities.set_value(
            f"{ret_acts:,}",
            subtext=f"of {orig_acts:,} unique",
        )
        self._kpi_variants.set_value(
            f"{ret_variants:,}",
            subtext=f"Mean {mean_d:.2f}d" if mean_d is not None else "0 cases",
        )

        if summary is not None and summary.applied_rule_count > 0:
            self._summary_label.setText(
                f"Active Subset ({summary.applied_rule_count} rule(s)): "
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

        # Tab 0: Retained Cases
        self._preview_model.set_dataframe(active_ctx.case_summary_df)
        self._preview_table.resizeColumnsToContents()
        self._update_inspect_state()

        # Tab 1: Filtered Event Log preview (bounded to _MAX_EVENT_PREVIEW_ROWS for instant UI)
        ev_display = self._build_event_log_preview_df(active_ctx.events_df)
        if ret_events > _MAX_EVENT_PREVIEW_ROWS:
            self._event_preview_note.setText(
                f"Showing first {_MAX_EVENT_PREVIEW_ROWS:,} of {ret_events:,} filtered events "
                "(all filtered events are included in Export Sublog (.xes) and Process Discovery)."
            )
        else:
            self._event_preview_note.setText(f"Showing all {ret_events:,} filtered event(s).")
        self._events_preview_model.set_dataframe(ev_display)
        self._events_preview_table.resizeColumnsToContents()

        # Tab 2: Activities & Stats + Removed Activities notice
        if removed_acts:
            self._removed_act_label.setText(
                f"Removed activities ({len(removed_acts)}): " + ", ".join(removed_acts)
            )
            self._removed_act_label.setVisible(True)
        else:
            self._removed_act_label.setVisible(False)
        self._act_stats_model.set_dataframe(act_stats_df)
        self._act_stats_table.resizeColumnsToContents()
        hdr = self._act_stats_table.horizontalHeader()
        if hdr.count() >= 4:
            hdr.setStretchLastSection(False)
            hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            for idx in (1, 2, 3):
                hdr.setSectionResizeMode(idx, QHeaderView.ResizeMode.Fixed)
            self._act_stats_table.setColumnWidth(1, 105)
            self._act_stats_table.setColumnWidth(2, 105)
            self._act_stats_table.setColumnWidth(3, 145)

        # Tab 3: Process Variants
        self._variants_model.set_dataframe(variants_df)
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
            self._variants_table.setColumnWidth(2, 90)
            self._variants_table.setColumnWidth(3, 105)
            self._variants_table.setColumnWidth(4, 120)

    def _build_event_log_preview_df(self, events_df: pd.DataFrame) -> pd.DataFrame:
        if events_df.empty:
            return pd.DataFrame(columns=[CASE_ID_COL, ACTIVITY_COL, TIMESTAMP_COL])
        head = events_df.iloc[:_MAX_EVENT_PREVIEW_ROWS].copy()
        ordered_cols: list[str] = [CASE_ID_COL, ACTIVITY_COL]
        if LIFECYCLE_COL in head.columns:
            ordered_cols.append(LIFECYCLE_COL)
        if LOCAL_TIMESTAMP_COL in head.columns and TZ_OFFSET_COL in head.columns:
            head["Timestamp (Original)"] = (
                head[LOCAL_TIMESTAMP_COL].dt.strftime("%Y-%m-%d %H:%M:%S")
                + head[TZ_OFFSET_COL].astype(str)
            )
            ordered_cols.append("Timestamp (Original)")
        else:
            ordered_cols.append(TIMESTAMP_COL)
        if RESOURCE_COL in head.columns:
            ordered_cols.append(RESOURCE_COL)
        extra_cols = [
            c
            for c in head.columns
            if c not in ordered_cols and c not in INTERNAL_COLUMNS and c != TIMESTAMP_COL
        ]
        ordered_cols.extend(extra_cols[:6])
        return head[ordered_cols].reset_index(drop=True)

    def _on_rule_type_changed(self, index: int) -> None:
        self._form_stack.setCurrentIndex(index)

    def _on_numeric_attr_changed(self) -> None:
        info = self._num_attr_combo.currentData()
        if isinstance(info, dict):
            self._num_min.setValue(float(info["min"]))
            self._num_max.setValue(float(info["max"]))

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

        if rtype == "event_activity":
            mode = str(self._ev_act_mode.currentData() or "keep")
            prefix = self._ev_act_prefix.text().strip()
            exact_val = str(self._ev_act_exact.currentData() or "")
            if prefix:
                params = {"mode": mode, "prefix": prefix}
            elif exact_val:
                params = {"mode": mode, "values": [exact_val]}
            else:
                return
        elif rtype == "event_lifecycle":
            val = str(self._ev_lc_val.currentData() or "")
            if not val:
                return
            params = {
                "mode": str(self._ev_lc_mode.currentData() or "keep"),
                "values": [val],
            }
        elif rtype == "case_attribute_numeric":
            info = self._num_attr_combo.currentData()
            if not isinstance(info, dict):
                return
            lo = float(self._num_min.value())
            hi = float(self._num_max.value())
            if hi < lo:
                lo, hi = hi, lo
            params = {
                "attribute": str(info["column"]),
                "min_value": lo,
                "max_value": hi,
            }
        elif rtype == "time_window":
            scope = str(self._time_scope.currentData() or "case_start")
            tz_mode = str(self._time_tz.currentData() or "original")
            st = self._time_start.text().strip() or None
            et = self._time_end.text().strip() or None
            if st is None and et is None:
                return
            params = {
                "scope": scope,
                "timezone_mode": tz_mode,
                "start_time": st,
                "end_time": et,
            }
        elif rtype == "variant_top_k":
            params = {"top_k": int(self._var_top_k.value())}
        elif rtype == "activity_contains":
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
