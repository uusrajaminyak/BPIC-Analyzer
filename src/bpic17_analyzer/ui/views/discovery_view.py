"""Process Discovery & Model Evaluation view (F09-F12) with Option B interactive Petri net."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableView,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from bpic17_analyzer.core.discovery import DiscoveryResult
from bpic17_analyzer.core.evaluation import EvaluationResult, MetricValue
from bpic17_analyzer.core.petri_layout import PetriGraphLayout
from bpic17_analyzer.ui.models.dataframe_model import DataFrameTableModel
from bpic17_analyzer.ui.theme import badge_stylesheet
from bpic17_analyzer.ui.views import configure_table_view
from bpic17_analyzer.ui.widgets.petri_canvas import PetriNetCanvasWidget


def _format_marking(marking: object) -> str:
    """Format a PM4Py Marking as a readable '{place: tokens}' summary string."""
    if not marking:
        return "{empty}"
    try:
        items = sorted(
            ((getattr(place, "name", str(place)), int(cnt)) for place, cnt in marking.items() if int(cnt) > 0),
            key=lambda kv: kv[0],
        )
    except Exception:
        return str(marking)
    if not items:
        return "{empty}"
    return "{" + ", ".join(f"{name}: {cnt}" for name, cnt in items) + "}"


class _QualityMetricCard(QFrame):
    """Single quality dimension card displaying 4-decimal score or honest N/A + explanation."""

    def __init__(self, title: str, description: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("KpiCard")
        self._default_description = description

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(4)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        self._title_lbl = QLabel(title)
        self._title_lbl.setObjectName("KpiTitle")
        self._status_badge = QLabel("Pending")
        self._status_badge.setStyleSheet(badge_stylesheet("info"))
        top.addWidget(self._title_lbl, 1)
        top.addWidget(self._status_badge)
        layout.addLayout(top)

        self._value_lbl = QLabel("-")
        self._value_lbl.setObjectName("KpiValue")
        self._value_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self._value_lbl)

        self._detail_lbl = QLabel(description)
        self._detail_lbl.setObjectName("KpiSubtext")
        self._detail_lbl.setWordWrap(True)
        layout.addWidget(self._detail_lbl)

    def set_metric(self, metric: MetricValue) -> None:
        if metric.status == "OK" and metric.value is not None:
            self._value_lbl.setText(f"{metric.value:.4f}")
            self._value_lbl.setToolTip(f"Exact: {metric.value:.6f}\n{metric.detail}")
            self._status_badge.setText("OK")
            self._status_badge.setStyleSheet(badge_stylesheet("success"))
            self._detail_lbl.setText(self._default_description)
            self._detail_lbl.setToolTip(metric.detail)
        else:
            self._value_lbl.setText("N/A")
            self._value_lbl.setToolTip(metric.error_message or "Metric unavailable")
            self._status_badge.setText("N/A")
            self._status_badge.setStyleSheet(badge_stylesheet("warn"))
            reason = metric.error_message or "Computation unavailable"
            self._detail_lbl.setText(f"Reason: {reason}")
            self._detail_lbl.setToolTip(reason)

    def reset(self) -> None:
        self._value_lbl.setText("-")
        self._value_lbl.setToolTip("")
        self._status_badge.setText("Pending")
        self._status_badge.setStyleSheet(badge_stylesheet("info"))
        self._detail_lbl.setText(self._default_description)


class DiscoveryView(QWidget):
    """Process Discovery (Alpha / Heuristics / Inductive), Petri Canvas, Evaluation & Comparison."""

    runDiscoveryRequested = Signal(str)  # "alpha", "heuristics", or "inductive"
    evaluateRequested = Signal()
    exportPngRequested = Signal()
    exportSvgRequested = Signal()
    exportMetricsCsvRequested = Signal()
    exportComparisonCsvRequested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._has_model = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(10)

        # Compact Algorithm & Action Control Bar (title inline)
        ctrl_card = QFrame()
        ctrl_card.setObjectName("Card")
        ctrl = QHBoxLayout(ctrl_card)
        ctrl.setContentsMargins(12, 8, 12, 8)
        ctrl.setSpacing(8)

        title = QLabel("Process Discovery")
        title.setObjectName("SectionTitle")

        self._alg_combo = QComboBox()
        self._alg_combo.addItem("Alpha Miner (Default)", userData="alpha")
        self._alg_combo.addItem("Heuristics Miner (Default)", userData="heuristics")
        self._alg_combo.addItem("Inductive Miner (noise_threshold=0.0)", userData="inductive")

        self._run_btn = QPushButton("Run Discovery")
        self._run_btn.setObjectName("PrimaryButton")
        self._run_btn.clicked.connect(self._emit_run_discovery)

        self._eval_btn = QPushButton("Evaluate")
        self._eval_btn.setEnabled(False)
        self._eval_btn.clicked.connect(self.evaluateRequested.emit)

        self._png_btn = QPushButton("PNG")
        self._png_btn.setToolTip("Export Petri Net as high-resolution PNG")
        self._png_btn.setEnabled(False)
        self._png_btn.clicked.connect(self.exportPngRequested.emit)

        self._svg_btn = QPushButton("SVG")
        self._svg_btn.setToolTip("Export Petri Net as vector SVG")
        self._svg_btn.setEnabled(False)
        self._svg_btn.clicked.connect(self.exportSvgRequested.emit)

        self._csv_btn = QPushButton("Metrics CSV")
        self._csv_btn.setToolTip("Export discovery metadata, soundness, and quality metrics")
        self._csv_btn.setEnabled(False)
        self._csv_btn.clicked.connect(self.exportMetricsCsvRequested.emit)

        ctrl.addWidget(title)
        ctrl.addWidget(self._alg_combo)
        ctrl.addStretch(1)
        for btn in (self._run_btn, self._eval_btn, self._png_btn, self._svg_btn, self._csv_btn):
            ctrl.addWidget(btn)
        layout.addWidget(ctrl_card)

        # Compact Experiment Metadata Strip
        meta_card = QFrame()
        meta_card.setObjectName("AuditPanel")
        meta_layout = QHBoxLayout(meta_card)
        meta_layout.setContentsMargins(12, 6, 12, 6)
        self._meta_label = QLabel("Select an algorithm and click Run Discovery.")
        self._meta_label.setObjectName("KpiSubtext")
        self._meta_label.setWordWrap(True)
        self._meta_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        meta_layout.addWidget(self._meta_label, 1)
        layout.addWidget(meta_card)

        # Main Horizontal Splitter: 68% Interactive Petri Canvas | 32% Evaluation Panel
        splitter = QSplitter(Qt.Orientation.Horizontal)

        self._canvas = PetriNetCanvasWidget()
        splitter.addWidget(self._canvas)

        # Right panel inside ScrollArea so all 5 evaluation cards fit cleanly at 1200x760
        eval_scroll = QScrollArea()
        eval_scroll.setWidgetResizable(True)
        eval_scroll.setFrameShape(QFrame.Shape.NoFrame)
        eval_container = QWidget()
        eval_layout = QVBoxLayout(eval_container)
        eval_layout.setContentsMargins(8, 0, 4, 0)
        eval_layout.setSpacing(10)

        # Soundness Card (F11)
        sound_card = QFrame()
        sound_card.setObjectName("Card")
        sc_layout = QVBoxLayout(sound_card)
        sc_layout.setContentsMargins(12, 10, 12, 10)
        sc_layout.setSpacing(6)

        sc_top = QHBoxLayout()
        sc_title = QLabel("Correctness / Soundness (F11)")
        sc_title.setObjectName("SectionTitle")
        self._sound_badge = QLabel("Not Evaluated")
        self._sound_badge.setStyleSheet(badge_stylesheet("info"))
        sc_top.addWidget(sc_title, 1)
        sc_top.addWidget(self._sound_badge)
        sc_layout.addLayout(sc_top)

        self._sound_diag = QPlainTextEdit()
        self._sound_diag.setReadOnly(True)
        self._sound_diag.setMaximumHeight(92)
        self._sound_diag.setPlaceholderText(
            "Click 'Evaluate' to run pm4py.check_soundness (WOFLAN) and view diagnostics."
        )
        sc_layout.addWidget(self._sound_diag)
        eval_layout.addWidget(sound_card)

        # 4 Quality Dimension Cards (F12)
        q_title = QLabel("Quality Metrics")
        q_title.setObjectName("SectionTitle")
        eval_layout.addWidget(q_title)

        self._card_fitness = _QualityMetricCard("Fitness", "Replay fidelity (log_fitness)")
        self._card_precision = _QualityMetricCard("Precision", "Avoids unobserved behavior")
        self._card_generalization = _QualityMetricCard("Generalization", "Reliability on unseen traces")
        self._card_simplicity = _QualityMetricCard("Simplicity", "Inverse arc-degree compactness")
        for card in (
            self._card_fitness,
            self._card_precision,
            self._card_generalization,
            self._card_simplicity,
        ):
            eval_layout.addWidget(card)

        self._eval_time_lbl = QLabel("")
        self._eval_time_lbl.setObjectName("KpiSubtext")
        eval_layout.addWidget(self._eval_time_lbl)
        eval_layout.addStretch(1)

        eval_scroll.setWidget(eval_container)
        splitter.addWidget(eval_scroll)
        splitter.setStretchFactor(0, 68)
        splitter.setStretchFactor(1, 32)
        splitter.setSizes([760, 360])

        # Main Tabs: Model & Evaluation | Comparison Table (Alpha vs Heuristics vs Inductive)
        self._main_tabs = QTabWidget()
        self._main_tabs.addTab(splitter, "Model & Evaluation")

        comp_tab = QWidget()
        comp_layout = QVBoxLayout(comp_tab)
        comp_layout.setContentsMargins(10, 10, 10, 10)
        comp_layout.setSpacing(8)

        comp_bar = QHBoxLayout()
        comp_lbl = QLabel(
            "Comparison on Active Log (Run Discovery & Evaluate each algorithm to populate)"
        )
        comp_lbl.setObjectName("KpiSubtext")
        self._export_comp_btn = QPushButton("Export Comparison CSV")
        self._export_comp_btn.setEnabled(False)
        self._export_comp_btn.clicked.connect(self.exportComparisonCsvRequested.emit)
        comp_bar.addWidget(comp_lbl, 1)
        comp_bar.addWidget(self._export_comp_btn)
        comp_layout.addLayout(comp_bar)

        self._comparison_model = DataFrameTableModel()
        self._comparison_table = QTableView()
        self._comparison_table.setModel(self._comparison_model)
        configure_table_view(self._comparison_table)
        self._comparison_table.setSortingEnabled(False)
        comp_layout.addWidget(self._comparison_table, 1)

        self._main_tabs.addTab(comp_tab, "Comparison Table")
        layout.addWidget(self._main_tabs, 1)

    @property
    def canvas(self) -> PetriNetCanvasWidget:
        return self._canvas

    def set_busy(self, busy: bool) -> None:
        self._run_btn.setEnabled(not busy)
        self._alg_combo.setEnabled(not busy)
        self._eval_btn.setEnabled((not busy) and self._has_model)
        self._png_btn.setEnabled((not busy) and self._has_model)
        self._svg_btn.setEnabled((not busy) and self._has_model)
        self._csv_btn.setEnabled((not busy) and self._has_model)

    def set_discovery_result(
        self,
        discovery: DiscoveryResult,
        layout_data: PetriGraphLayout,
    ) -> None:
        self._has_model = True
        scope = "Filtered Subset" if discovery.is_filtered_subset else "Full Log"
        im_str = _format_marking(discovery.initial_marking)
        fm_str = _format_marking(discovery.final_marking)
        self._meta_label.setText(
            f"{discovery.algorithm_label}  |  {scope} ({discovery.evaluated_case_count:,} cases, "
            f"{discovery.evaluated_event_count:,} events)  |  "
            f"Discovery: {discovery.discovery_time_seconds:.4f}s  |  PM4Py {discovery.pm4py_version}\n"
            f"Structure: {discovery.place_count} Places / {discovery.visible_transition_count} Visible T / "
            f"{discovery.silent_transition_count} Silent T (tau) / {discovery.arc_count} Arcs  |  "
            f"Initial Marking: {im_str}  |  Final Marking: {fm_str}"
        )
        self._meta_label.setToolTip(f"Filter Scope: {discovery.filter_description}")
        self._canvas.set_model(
            discovery.net,
            discovery.initial_marking,
            discovery.final_marking,
            layout_data,
        )
        self.clear_evaluation()
        self._eval_btn.setEnabled(True)
        self._png_btn.setEnabled(True)
        self._svg_btn.setEnabled(True)
        self._csv_btn.setEnabled(True)

    def clear_discovery(self) -> None:
        """Immediately clear canvas and metadata (anti-stale policy)."""
        self._has_model = False
        self._canvas.clear()
        self._meta_label.setText(
            "Experiment Metadata: No model discovered yet. Select an algorithm and click Run Discovery."
        )
        self._eval_btn.setEnabled(False)
        self._png_btn.setEnabled(False)
        self._svg_btn.setEnabled(False)
        self._csv_btn.setEnabled(False)
        self.clear_evaluation()

    def set_evaluation_result(self, evaluation: EvaluationResult) -> None:
        status = evaluation.soundness.status
        self._sound_badge.setText(status)
        if status == "Sound":
            self._sound_badge.setStyleSheet(badge_stylesheet("success"))
        elif status == "Not Sound":
            self._sound_badge.setStyleSheet(badge_stylesheet("error"))
        else:
            self._sound_badge.setStyleSheet(badge_stylesheet("warn"))

        self._sound_diag.setPlainText(evaluation.soundness.diagnostics_summary)

        self._card_fitness.set_metric(evaluation.fitness)
        self._card_precision.set_metric(evaluation.precision)
        self._card_generalization.set_metric(evaluation.generalization)
        self._card_simplicity.set_metric(evaluation.simplicity)

        self._eval_time_lbl.setText(
            f"Evaluated on {evaluation.evaluated_case_count:,} cases / "
            f"{evaluation.evaluated_event_count:,} events in "
            f"{evaluation.evaluation_time_seconds:.2f}s (PM4Py {evaluation.pm4py_version})."
        )

    def clear_evaluation(self) -> None:
        """Immediately clear soundness & 4 quality cards (anti-stale policy)."""
        self._sound_badge.setText("Not Evaluated")
        self._sound_badge.setStyleSheet(badge_stylesheet("info"))
        self._sound_diag.setPlainText("")
        for card in (
            self._card_fitness,
            self._card_precision,
            self._card_generalization,
            self._card_simplicity,
        ):
            card.reset()
        self._eval_time_lbl.setText("")

    def export_canvas_png(self, output_path: Path | str) -> Path:
        return self._canvas.export_png(output_path)

    def export_canvas_svg(self, output_path: Path | str) -> Path:
        return self._canvas.export_svg(output_path)

    def set_comparison_df(self, df: pd.DataFrame) -> None:
        self._comparison_model.set_dataframe(df)
        self._comparison_table.resizeColumnsToContents()
        hdr = self._comparison_table.horizontalHeader()
        if hdr.count() >= 4:
            hdr.setStretchLastSection(False)
            for idx in range(hdr.count()):
                hdr.setSectionResizeMode(idx, QHeaderView.ResizeMode.Stretch)
        has_any = False
        if not df.empty and len(df.columns) > 1:
            vals = df.iloc[:, 1:].to_numpy().ravel().tolist()
            has_any = any(str(v) not in ("-", "") for v in vals)
        self._export_comp_btn.setEnabled(has_any)

    def _emit_run_discovery(self) -> None:
        alg = str(self._alg_combo.currentData())
        self.runDiscoveryRequested.emit(alg)
