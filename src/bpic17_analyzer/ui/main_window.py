"""Main desktop application shell: Process Mining Studio (General Workspace + FBPM Ch.11)."""

from __future__ import annotations

import platform
import sys
from pathlib import Path

import numpy
import pandas
import pm4py
import PySide6
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from bpic17_analyzer import __app_name__, __version__
from bpic17_analyzer.core.filters import FilterExecutionSummary
from bpic17_analyzer.core.models import AnalysisResult, LogContext, OverviewResult
from bpic17_analyzer.services.controller import AppStateController
from bpic17_analyzer.ui.theme import (
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    SIDEBAR_WIDTH,
    STATUSBAR_HEIGHT,
    TOPBAR_HEIGHT,
    badge_stylesheet,
)
from bpic17_analyzer.ui.views.case_explorer_view import CaseExplorerView
from bpic17_analyzer.ui.views.discovery_view import DiscoveryView
from bpic17_analyzer.ui.views.ex11_7_view import Exercise117View
from bpic17_analyzer.ui.views.ex11_15_view import Exercise1115View
from bpic17_analyzer.ui.views.ex11_18_view import Exercise1118View
from bpic17_analyzer.ui.views.ex11_22_view import Exercise1122View
from bpic17_analyzer.ui.views.filter_studio_view import FilterStudioView
from bpic17_analyzer.ui.views.overview_view import OverviewView
from bpic17_analyzer.ui.widgets.empty_state import EmptyStateWidget


class MainWindow(QMainWindow):
    """Primary desktop window coordinating General Workspace and FBPM Ch.11 Presets."""

    def __init__(self, controller: AppStateController, parent=None) -> None:
        super().__init__(parent)
        self._controller = controller
        self._active_page_key = "overview"

        self.setWindowTitle(f"{__app_name__} v{__version__}")
        self.setMinimumSize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)

        root = QWidget()
        self.setCentralWidget(root)
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Left Sidebar
        sidebar = self._build_sidebar()
        root_layout.addWidget(sidebar)

        # Right area: TopBar + Stacked Workspace
        right_container = QWidget()
        right_layout = QVBoxLayout(right_container)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        topbar = self._build_topbar()
        right_layout.addWidget(topbar)

        self._stack = QStackedWidget()
        self._stack.setObjectName("WorkspaceCanvas")

        self._empty_state = EmptyStateWidget()
        self._overview_view = OverviewView()
        self._filter_studio_view = FilterStudioView()
        self._explorer_view = CaseExplorerView()
        self._discovery_view = DiscoveryView()
        self._ex11_7_view = Exercise117View()
        self._ex11_15_view = Exercise1115View()
        self._ex11_18_view = Exercise1118View()
        self._ex11_22_view = Exercise1122View()

        self._page_map: dict[str, QWidget] = {
            "empty": self._empty_state,
            "overview": self._overview_view,
            "filters": self._filter_studio_view,
            "explorer": self._explorer_view,
            "discovery": self._discovery_view,
            "11.7": self._ex11_7_view,
            "11.15": self._ex11_15_view,
            "11.18": self._ex11_18_view,
            "11.22": self._ex11_22_view,
        }
        for widget in self._page_map.values():
            self._stack.addWidget(widget)

        self._stack.setCurrentWidget(self._empty_state)
        right_layout.addWidget(self._stack, 1)
        root_layout.addWidget(right_container, 1)

        # Status Bar
        status_bar = QStatusBar()
        status_bar.setFixedHeight(STATUSBAR_HEIGHT)
        self._status_label = QLabel("Ready")
        self._progress_bar = QProgressBar()
        self._progress_bar.setFixedWidth(180)
        self._progress_bar.setRange(0, 0)
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setVisible(False)
        status_bar.addWidget(self._status_label, 1)
        status_bar.addPermanentWidget(self._progress_bar)
        self.setStatusBar(status_bar)

        self._connect_signals()
        self._refresh_nav_styles()

    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(SIDEBAR_WIDTH)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(0, 0, 0, 12)
        layout.setSpacing(2)

        brand_box = QWidget()
        brand_layout = QVBoxLayout(brand_box)
        brand_layout.setContentsMargins(16, 18, 16, 14)
        brand_layout.setSpacing(2)
        title = QLabel("PROCESS MINING STUDIO")
        title.setObjectName("SidebarTitle")
        subtitle = QLabel("Desktop Analytics & Discovery")
        subtitle.setObjectName("SidebarSubtitle")
        brand_layout.addWidget(title)
        brand_layout.addWidget(subtitle)
        layout.addWidget(brand_box)

        self._nav_buttons: dict[str, QPushButton] = {}
        nav_groups = [
            (
                "WORKSPACE",
                [
                    ("overview", "Overview"),
                    ("filters", "Filter Studio"),
                    ("explorer", "Case Explorer"),
                    ("discovery", "Process Discovery"),
                ],
            ),
        ]

        for group_title, items in nav_groups:
            grp_lbl = QLabel(group_title)
            grp_lbl.setObjectName("SidebarGroupLabel")
            layout.addWidget(grp_lbl)
            for key, label in items:
                btn = QPushButton(label)
                btn.setObjectName("NavButton")
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.clicked.connect(lambda _chk=False, k=key: self.navigate_to(k))
                self._nav_buttons[key] = btn
                layout.addWidget(btn)

        layout.addStretch(1)

        # Discreet Presets menu at bottom of sidebar to keep Stage 1 BPIC17 accessible without clutter
        presets_menu = QMenu(self)
        presets_menu.addAction("Exercise 11.7 (A-E)", lambda: self.navigate_to("11.7"))
        presets_menu.addAction("Exercise 11.15", lambda: self.navigate_to("11.15"))
        presets_menu.addAction("Exercise 11.18", lambda: self.navigate_to("11.18"))
        presets_menu.addAction("Exercise 11.22", lambda: self.navigate_to("11.22"))
        presets_menu.addSeparator()
        self._export_summary_action = presets_menu.addAction(
            "Export All Summary CSV", self._prompt_export_all_summary
        )
        self._export_summary_action.setEnabled(False)

        self._presets_btn = QPushButton("Presets (FBPM Ch.11)")
        self._presets_btn.setObjectName("NavButton")
        self._presets_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._presets_btn.setMenu(presets_menu)
        layout.addWidget(self._presets_btn)
        return sidebar

    def _build_topbar(self) -> QFrame:
        topbar = QFrame()
        topbar.setObjectName("TopBar")
        topbar.setFixedHeight(TOPBAR_HEIGHT)

        layout = QHBoxLayout(topbar)
        layout.setContentsMargins(20, 8, 20, 8)
        layout.setSpacing(10)

        info_box = QVBoxLayout()
        info_box.setSpacing(1)
        self._file_label = QLabel("Active File: None")
        self._file_label.setObjectName("TopBarFileLabel")
        self._stats_label = QLabel("Import a .xes or .xes.gz log to begin.")
        self._stats_label.setObjectName("TopBarStatsLabel")
        info_box.addWidget(self._file_label)
        info_box.addWidget(self._stats_label)
        layout.addLayout(info_box, 1)

        self._filter_badge = QLabel("Full Log")
        self._filter_badge.setStyleSheet(badge_stylesheet("success"))
        self._filter_badge.setVisible(False)
        layout.addWidget(self._filter_badge)

        self._reset_filter_btn = QPushButton("Reset Filter")
        self._reset_filter_btn.setVisible(False)
        self._reset_filter_btn.clicked.connect(self._on_reset_filter_clicked)
        layout.addWidget(self._reset_filter_btn)

        self._import_btn = QPushButton("Import XES")
        self._import_btn.setObjectName("PrimaryButton")
        self._import_btn.clicked.connect(self._prompt_import_xes)

        self._about_btn = QPushButton("About")
        self._about_btn.clicked.connect(self._show_about_dialog)

        for btn in (self._import_btn, self._about_btn):
            layout.addWidget(btn)

        return topbar

    def _connect_signals(self) -> None:
        self._empty_state.importRequested.connect(self._prompt_import_xes)

        # Controller -> MainWindow
        self._controller.busyChanged.connect(self._on_busy_changed)
        self._controller.statusMessage.connect(self._status_label.setText)
        self._controller.logLoaded.connect(self._on_log_loaded)
        self._controller.logLoadFailed.connect(self._on_log_load_failed)
        self._controller.activeLogChanged.connect(self._on_active_log_changed)
        self._controller.analysisCompleted.connect(self._on_analysis_completed)
        self._controller.analysisReset.connect(self._on_analysis_reset)
        self._controller.discoveryCleared.connect(self._discovery_view.clear_discovery)
        self._controller.discoveryCompleted.connect(self._discovery_view.set_discovery_result)
        self._controller.evaluationCleared.connect(self._discovery_view.clear_evaluation)
        self._controller.evaluationCompleted.connect(self._discovery_view.set_evaluation_result)
        self._controller.comparisonUpdated.connect(self._discovery_view.set_comparison_df)
        self._controller.exportCompleted.connect(self._on_export_completed)
        self._controller.errorOccurred.connect(self._on_error)

        # General Workspace views -> Controller / Navigation
        self._overview_view.inspectCaseRequested.connect(self._jump_to_case_explorer)
        self._filter_studio_view.applyFiltersRequested.connect(self._controller.apply_filters)
        self._filter_studio_view.resetFiltersRequested.connect(self._controller.reset_filters)
        self._filter_studio_view.inspectCaseRequested.connect(self._jump_to_case_explorer)
        self._filter_studio_view.exportXesRequested.connect(self._prompt_export_sublog_xes)

        self._discovery_view.runDiscoveryRequested.connect(self._controller.run_discovery)
        self._discovery_view.evaluateRequested.connect(self._controller.run_evaluation)
        self._discovery_view.exportPngRequested.connect(self._prompt_export_petri_png)
        self._discovery_view.exportSvgRequested.connect(self._prompt_export_petri_svg)
        self._discovery_view.exportMetricsCsvRequested.connect(self._prompt_export_discovery_csv)
        self._discovery_view.exportComparisonCsvRequested.connect(self._prompt_export_comparison_csv)

        # FBPM Ch.11 views -> Controller / Navigation
        self._ex11_7_view.runRequested.connect(self._controller.run_exercise_11_7)
        self._ex11_7_view.resetRequested.connect(lambda: self._controller.reset_exercise("11.7"))
        self._ex11_7_view.exportSummaryRequested.connect(self._prompt_export_11_7_summary)
        self._ex11_7_view.exportCategoryRequested.connect(self._prompt_export_single_cases)
        self._ex11_7_view.inspectCaseRequested.connect(self._jump_to_case_explorer)

        self._ex11_15_view.runRequested.connect(self._controller.run_exercise_11_15)
        self._ex11_15_view.resetRequested.connect(lambda: self._controller.reset_exercise("11.15"))
        self._ex11_15_view.exportCasesRequested.connect(
            lambda: self._prompt_export_single_cases("11.15")
        )
        self._ex11_15_view.inspectCaseRequested.connect(self._jump_to_case_explorer)

        self._ex11_18_view.runRequested.connect(self._controller.run_exercise_11_18)
        self._ex11_18_view.resetRequested.connect(lambda: self._controller.reset_exercise("11.18"))
        self._ex11_18_view.exportCasesRequested.connect(
            lambda: self._prompt_export_single_cases("11.18")
        )
        self._ex11_18_view.inspectCaseRequested.connect(self._jump_to_case_explorer)

        self._ex11_22_view.runRequested.connect(self._controller.run_exercise_11_22)
        self._ex11_22_view.resetRequested.connect(lambda: self._controller.reset_exercise("11.22"))
        self._ex11_22_view.exportCasesRequested.connect(
            lambda: self._prompt_export_single_cases("11.22")
        )
        self._ex11_22_view.inspectCaseRequested.connect(self._jump_to_case_explorer)

    def navigate_to(self, page_key: str) -> None:
        self._active_page_key = page_key
        self._refresh_nav_styles()
        if self._controller.raw_log_context is None:
            self._stack.setCurrentWidget(self._empty_state)
            return
        widget = self._page_map.get(page_key, self._overview_view)
        self._stack.setCurrentWidget(widget)

    def _refresh_nav_styles(self) -> None:
        for key, btn in self._nav_buttons.items():
            btn.setProperty("active", key == self._active_page_key)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _on_busy_changed(self, busy: bool, message: str) -> None:
        self._progress_bar.setVisible(busy)
        self._import_btn.setEnabled(not busy)
        self._reset_filter_btn.setEnabled(not busy)
        self._export_summary_action.setEnabled(
            (not busy) and (self._controller.active_log_context is not None)
        )
        self._discovery_view.set_busy(busy)
        if message:
            self._status_label.setText(message)

    def _on_log_loaded(self, raw_ctx: LogContext, _overview: OverviewResult) -> None:
        self._file_label.setText(raw_ctx.file_path.name)
        self._filter_studio_view.configure_for_raw_log(raw_ctx)
        self.navigate_to("overview")

    def _on_active_log_changed(
        self,
        active_ctx: LogContext,
        overview: OverviewResult,
        filter_summary: FilterExecutionSummary | None,
    ) -> None:
        self._stats_label.setText(
            f"{overview.total_cases:,} cases  |  {overview.total_events:,} events"
        )
        self._export_summary_action.setEnabled(overview.total_cases > 0)

        self._filter_badge.setVisible(True)
        if filter_summary is not None and filter_summary.applied_rule_count > 0:
            self._filter_badge.setText(
                f"Filtered: {filter_summary.retained_case_count:,} / "
                f"{filter_summary.original_case_count:,} cases"
            )
            self._filter_badge.setStyleSheet(badge_stylesheet("warn"))
            self._reset_filter_btn.setVisible(True)
        else:
            self._filter_badge.setText("Full Log")
            self._filter_badge.setStyleSheet(badge_stylesheet("success"))
            self._reset_filter_btn.setVisible(False)

        self._overview_view.set_data(active_ctx, overview)
        self._filter_studio_view.set_active_log_preview(
            active_ctx, filter_summary, self._controller.raw_log_context
        )
        self._ex11_7_view.reset()
        self._ex11_15_view.configure_for_log(active_ctx)
        self._ex11_18_view.configure_for_log(active_ctx)
        self._ex11_22_view.reset()
        self._explorer_view.set_log_context(active_ctx)

    def _on_reset_filter_clicked(self) -> None:
        self._filter_studio_view._rules.clear()
        self._filter_studio_view._rules_list.clear()
        self._controller.reset_filters()

    def _on_log_load_failed(self, message: str) -> None:
        QMessageBox.critical(self, "Import Event Log Failed", message)

    def _on_analysis_completed(self, group_key: str, payload: object) -> None:
        if group_key == "11.7" and isinstance(payload, dict):
            self._ex11_7_view.set_results(payload)
        elif group_key == "11.15" and isinstance(payload, AnalysisResult):
            self._ex11_15_view.set_result(payload)
        elif group_key == "11.18" and isinstance(payload, AnalysisResult):
            self._ex11_18_view.set_result(payload)
        elif group_key == "11.22" and isinstance(payload, AnalysisResult):
            self._ex11_22_view.set_result(payload)

        self._explorer_view.update_results(self._controller.results)

    def _on_analysis_reset(self, group_key: str) -> None:
        if group_key == "11.7":
            self._ex11_7_view.reset()
        elif group_key == "11.15":
            self._ex11_15_view.reset()
        elif group_key == "11.18":
            self._ex11_18_view.reset()
        elif group_key == "11.22":
            self._ex11_22_view.reset()
        self._explorer_view.update_results(self._controller.results)

    def _on_export_completed(self, saved_path: str) -> None:
        QMessageBox.information(
            self,
            "Export Complete",
            f"Saved file successfully:\n{saved_path}",
        )

    def _on_error(self, message: str) -> None:
        QMessageBox.critical(self, "Error", message)

    def _jump_to_case_explorer(self, case_id: str, source_code: str) -> None:
        self.navigate_to("explorer")
        self._explorer_view.focus_case(case_id, source_code=source_code)

    def _prompt_import_xes(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Select Event Log (.xes or .xes.gz)",
            str(Path.cwd()),
            "XES Event Logs (*.xes *.xes.gz);;All Files (*.*)",
        )
        if selected:
            self._controller.import_log(Path(selected))

    def _prompt_export_all_summary(self) -> None:
        selected, _ = QFileDialog.getSaveFileName(
            self,
            "Export All Summary Answers (CSV)",
            str(Path.cwd() / "event_log_summary_all.csv"),
            "CSV Files (*.csv)",
        )
        if selected:
            self._controller.export_all_summary(Path(selected))

    def _prompt_export_11_7_summary(self) -> None:
        results = self._controller.results
        sub_results = [
            results[c]
            for c in ("11.7_A", "11.7_B", "11.7_C", "11.7_D", "11.7_E")
            if c in results
        ]
        if not sub_results:
            QMessageBox.information(
                self,
                "No Results to Export",
                "Run Exercise 11.7 before exporting its summary CSV.",
            )
            return
        selected, _ = QFileDialog.getSaveFileName(
            self,
            "Export Exercise 11.7 Summary (CSV)",
            str(Path.cwd() / "exercise_11_7_summary.csv"),
            "CSV Files (*.csv)",
        )
        if selected:
            self._controller.export_summary(sub_results, Path(selected))

    def _prompt_export_single_cases(self, code: str) -> None:
        result = self._controller.get_result(code)
        if result is None:
            QMessageBox.information(
                self,
                "No Results to Export",
                f"Run Exercise {code} before exporting its matched cases CSV.",
            )
            return
        safe_code = code.replace(".", "_")
        selected, _ = QFileDialog.getSaveFileName(
            self,
            f"Export Exercise {code} Cases (CSV)",
            str(Path.cwd() / f"exercise_{safe_code}_cases.csv"),
            "CSV Files (*.csv)",
        )
        if selected:
            self._controller.export_cases(result, Path(selected))

    def _prompt_export_petri_png(self) -> None:
        disc = self._controller.active_discovery
        if disc is None:
            return
        selected, _ = QFileDialog.getSaveFileName(
            self,
            "Export Petri Net as PNG",
            str(Path.cwd() / f"petri_net_{disc.algorithm}.png"),
            "PNG Images (*.png)",
        )
        if selected:
            try:
                saved = self._discovery_view.export_canvas_png(Path(selected))
                QMessageBox.information(
                    self,
                    "PNG Export Complete",
                    f"Saved Petri net PNG image successfully:\n{saved}",
                )
            except Exception as exc:
                QMessageBox.critical(self, "Export PNG Failed", str(exc))

    def _prompt_export_petri_svg(self) -> None:
        disc = self._controller.active_discovery
        if disc is None:
            return
        selected, _ = QFileDialog.getSaveFileName(
            self,
            "Export Petri Net as SVG",
            str(Path.cwd() / f"petri_net_{disc.algorithm}.svg"),
            "SVG Vector Graphics (*.svg)",
        )
        if selected:
            try:
                saved = self._discovery_view.export_canvas_svg(Path(selected))
                QMessageBox.information(
                    self,
                    "SVG Export Complete",
                    f"Saved Petri net SVG vector file successfully:\n{saved}",
                )
            except Exception as exc:
                QMessageBox.critical(self, "Export SVG Failed", str(exc))

    def _prompt_export_discovery_csv(self) -> None:
        disc = self._controller.active_discovery
        if disc is None:
            return
        selected, _ = QFileDialog.getSaveFileName(
            self,
            "Export Discovery & Evaluation Report (CSV)",
            str(Path.cwd() / f"discovery_evaluation_{disc.algorithm}.csv"),
            "CSV Files (*.csv)",
        )
        if selected:
            self._controller.export_discovery_report(Path(selected))

    def _prompt_export_comparison_csv(self) -> None:
        selected, _ = QFileDialog.getSaveFileName(
            self,
            "Export Algorithm Comparison Table (CSV)",
            str(Path.cwd() / "model_comparison_table.csv"),
            "CSV Files (*.csv)",
        )
        if selected:
            self._controller.export_comparison_table(Path(selected))

    def _prompt_export_sublog_xes(self) -> None:
        ctx = self._controller.active_log_context
        if ctx is None or ctx.events_df.empty:
            return
        selected, _ = QFileDialog.getSaveFileName(
            self,
            "Export Active Event Log as XES",
            str(Path.cwd() / "filtered_sublog.xes"),
            "XES Event Logs (*.xes);;All Files (*.*)",
        )
        if selected:
            self._controller.export_active_log_xes(Path(selected))

    def _show_about_dialog(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle(f"About {__app_name__}")
        dlg.setMinimumWidth(460)

        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel(__app_name__)
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        desc = QLabel(
            "General-purpose Desktop Process Mining Studio supporting dynamic case filtering, "
            "Alpha & Inductive Miner discovery, interactive Petri net simulation, quality "
            "evaluation, and FBPM Chapter 11 exercise presets."
        )
        desc.setObjectName("PageSubtitle")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        form = QFormLayout()
        form.setSpacing(6)
        env_rows = [
            ("Application Version", __version__),
            ("Python", sys.version.split()[0]),
            ("PM4Py", pm4py.__version__),
            ("pandas", pandas.__version__),
            ("numpy", numpy.__version__),
            ("PySide6", PySide6.__version__),
            ("Platform", platform.platform()),
        ]
        for label, val in env_rows:
            val_lbl = QLabel(val)
            val_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            form.addRow(QLabel(f"{label}:"), val_lbl)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dlg.reject)
        buttons.accepted.connect(dlg.accept)
        layout.addWidget(buttons)

        dlg.exec()
