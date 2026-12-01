"""Interactive QGraphicsScene Petri net canvas with draggable nodes, PNG/SVG export, and Token Simulator."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtSvg import QSvgGenerator
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from bpic17_analyzer.core.petri_layout import LayoutEdge, LayoutNode, PetriGraphLayout
from bpic17_analyzer.core.simulator import PetriNetSimulator
from bpic17_analyzer.ui.theme import (
    ACCENT_PRIMARY,
    BORDER_SUBTLE,
    FONT_UI_FAMILY,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    badge_stylesheet,
)


class _PetriNodeItem(QGraphicsItem):
    """Draggable interactive QGraphicsItem representing a Place, Transition, or Silent tau."""

    def __init__(
        self,
        node: LayoutNode,
        on_moved,
        on_clicked,
    ) -> None:
        super().__init__()
        self.node = node
        self._on_moved = on_moved
        self._on_clicked = on_clicked
        self._current_tokens = node.initial_tokens
        self._is_enabled = False
        self._simulator_active = False
        self._selected_highlight = False
        self._connected_arcs: list[_PetriArcItem] = []

        self.setPos(node.x, node.y)
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setAcceptHoverEvents(True)
        self.setZValue(2.0)

        if node.node_type == "place":
            tip = f"Place: {node.pm4py_name} (init={node.initial_tokens}, final={node.final_tokens})"
        elif node.node_type == "silent_transition":
            tip = f"Silent Transition (tau): {node.pm4py_name}"
        else:
            tip = f"Transition: {node.label} (events={node.frequency:,})"
        self.setToolTip(tip)

    def add_arc(self, arc: _PetriArcItem) -> None:
        self._connected_arcs.append(arc)

    def set_tokens(self, count: int) -> None:
        self._current_tokens = max(0, int(count))
        self.update()

    def set_simulator_state(self, active: bool, enabled: bool) -> None:
        self._simulator_active = active
        self._is_enabled = enabled
        if active and enabled and self.node.node_type != "place":
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.update()

    def boundingRect(self) -> QRectF:
        hw = self.node.width / 2.0 + 4.0
        hh = self.node.height / 2.0 + 4.0
        return QRectF(-hw, -hh, hw * 2.0, hh * 2.0)

    def edge_anchor(self, target_scene_pos: QPointF) -> QPointF:
        """Compute exact intersection point on the node boundary facing target_scene_pos."""
        center = self.scenePos()
        dx = target_scene_pos.x() - center.x()
        dy = target_scene_pos.y() - center.y()
        dist = math.hypot(dx, dy)
        if dist < 1e-6:
            return center

        ux, uy = dx / dist, dy / dist
        if self.node.node_type == "place":
            radius = self.node.width / 2.0
            return QPointF(center.x() + ux * radius, center.y() + uy * radius)

        hw = self.node.width / 2.0
        hh = self.node.height / 2.0
        tx = hw / abs(ux) if abs(ux) > 1e-6 else float("inf")
        ty = hh / abs(uy) if abs(uy) > 1e-6 else float("inf")
        t = min(tx, ty)
        return QPointF(center.x() + ux * t, center.y() + uy * t)

    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value: Any) -> Any:
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            for arc in self._connected_arcs:
                arc.update_geometry()
            if self._on_moved:
                self._on_moved()
        return super().itemChange(change, value)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._on_clicked:
            self._on_clicked(self)
        super().mousePressEvent(event)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = self.node.width
        h = self.node.height
        rect = QRectF(-w / 2.0, -h / 2.0, w, h)

        if self.node.node_type == "place":
            self._paint_place(painter, rect)
        elif self.node.node_type == "silent_transition":
            self._paint_silent_transition(painter, rect)
        else:
            self._paint_labeled_transition(painter, rect)

    def _paint_place(self, painter: QPainter, rect: QRectF) -> None:
        is_final = self.node.final_tokens > 0
        is_init = self.node.initial_tokens > 0

        border_color = QColor("#334155")
        border_width = 2.0
        if is_final:
            border_color = QColor("#059669")
            border_width = 2.2
        elif is_init:
            border_color = QColor(ACCENT_PRIMARY)
            border_width = 2.2

        if self.isSelected():
            border_color = QColor(ACCENT_PRIMARY)
            border_width = 2.6

        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.setPen(QPen(border_color, border_width))
        painter.drawEllipse(rect)

        # Double ring for final marking place
        if is_final:
            inner = rect.adjusted(4.5, 4.5, -4.5, -4.5)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor("#059669"), 1.6))
            painter.drawEllipse(inner)

        # Draw active token dot or numeric count
        if self._current_tokens == 1:
            painter.setBrush(QBrush(QColor(TEXT_PRIMARY)))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(0.0, 0.0), 6.0, 6.0)
        elif self._current_tokens > 1:
            painter.setPen(QPen(QColor(TEXT_PRIMARY)))
            font = QFont(FONT_UI_FAMILY, 10, QFont.Weight.Bold)
            painter.setFont(font)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, str(self._current_tokens))

    def _paint_silent_transition(self, painter: QPainter, rect: QRectF) -> None:
        if self._simulator_active and self._is_enabled:
            fill = QColor("#15803D")
            border = QColor("#16A34A")
            pen_w = 2.6
        else:
            fill = QColor("#334155")
            border = QColor(ACCENT_PRIMARY if self.isSelected() else "#1E293B")
            pen_w = 2.2 if self.isSelected() else 1.5

        painter.setBrush(QBrush(fill))
        painter.setPen(QPen(border, pen_w))
        painter.drawRoundedRect(rect, 3.0, 3.0)

        painter.setPen(QPen(QColor("#E2E8F0")))
        font = QFont(FONT_UI_FAMILY, 7, QFont.Weight.Bold)
        painter.setFont(font)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "tau")

    def _paint_labeled_transition(self, painter: QPainter, rect: QRectF) -> None:
        if self._simulator_active and self._is_enabled:
            fill = QColor("#ECFDF5")
            border = QColor("#16A34A")
            pen_w = 2.6
        else:
            fill = QColor("#FFFFFF")
            border = QColor(ACCENT_PRIMARY if self.isSelected() else "#334155")
            pen_w = 2.4 if self.isSelected() else 1.8

        painter.setBrush(QBrush(fill))
        painter.setPen(QPen(border, pen_w))
        painter.drawRoundedRect(rect, 6.0, 6.0)

        painter.setPen(QPen(QColor(TEXT_PRIMARY)))
        font = QFont(FONT_UI_FAMILY, 9, QFont.Weight.DemiBold)
        painter.setFont(font)
        text_rect = rect.adjusted(6.0, 4.0, -6.0, -4.0)
        painter.drawText(
            text_rect,
            int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
            self.node.label,
        )


class _PetriArcItem(QGraphicsPathItem):
    """Directed arc connecting two _PetriNodeItem instances with dynamic arrowhead updates."""

    def __init__(self, source: _PetriNodeItem, target: _PetriNodeItem, weight: int = 1) -> None:
        super().__init__()
        self._source = source
        self._target = target
        self._weight = weight
        self._arrow_poly = QPolygonF()

        self.setPen(QPen(QColor("#64748B"), 1.6))
        self.setZValue(1.0)
        source.add_arc(self)
        target.add_arc(self)
        self.update_geometry()

    def update_geometry(self) -> None:
        self.prepareGeometryChange()
        p1 = self._source.edge_anchor(self._target.scenePos())
        p2 = self._target.edge_anchor(self._source.scenePos())

        path = QPainterPath()
        path.moveTo(p1)
        path.lineTo(p2)
        self.setPath(path)

        dx = p2.x() - p1.x()
        dy = p2.y() - p1.y()
        length = math.hypot(dx, dy)
        if length < 1e-6:
            self._arrow_poly = QPolygonF()
            return

        angle = math.atan2(dy, dx)
        arrow_len = 9.0
        arrow_spread = math.pi / 6.5
        a1 = QPointF(
            p2.x() - arrow_len * math.cos(angle - arrow_spread),
            p2.y() - arrow_len * math.sin(angle - arrow_spread),
        )
        a2 = QPointF(
            p2.x() - arrow_len * math.cos(angle + arrow_spread),
            p2.y() - arrow_len * math.sin(angle + arrow_spread),
        )
        self._arrow_poly = QPolygonF([p2, a1, a2])

    def boundingRect(self) -> QRectF:
        return super().boundingRect().adjusted(-12.0, -12.0, 12.0, 12.0)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(self.pen())
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(self.path())

        if not self._arrow_poly.isEmpty():
            painter.setBrush(QBrush(QColor("#475569")))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPolygon(self._arrow_poly)


class _ZoomableGraphicsView(QGraphicsView):
    """QGraphicsView with smooth mouse-wheel zoom and hand-drag panning."""

    def __init__(self, scene: QGraphicsScene, parent=None) -> None:
        super().__init__(scene, parent)
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.TextAntialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setBackgroundBrush(QBrush(QColor("#FFFFFF")))
        self.setFrameShape(QFrame.Shape.NoFrame)

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta().y()
        if delta > 0:
            self.scale(1.15, 1.15)
        elif delta < 0:
            self.scale(1.0 / 1.15, 1.0 / 1.15)
        event.accept()


class PetriNetCanvasWidget(QWidget):
    """Complete interactive Petri net viewer with toolbar, Token-Game Simulator, and Node Inspector."""

    simulatorStateChanged = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._layout_data: PetriGraphLayout | None = None
        self._simulator: PetriNetSimulator | None = None
        self._simulator_active = False
        self._node_items_by_id: dict[str, _PetriNodeItem] = {}
        self._node_items_by_pm4py: dict[str, _PetriNodeItem] = {}
        self._auto_timer = QTimer(self)
        self._auto_timer.setInterval(650)
        self._auto_timer.timeout.connect(self._on_auto_play_tick)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # Toolbar row
        toolbar_frame = QFrame()
        toolbar_frame.setObjectName("Card")
        tb = QHBoxLayout(toolbar_frame)
        tb.setContentsMargins(10, 8, 10, 8)
        tb.setSpacing(6)

        self._zoom_in_btn = QPushButton("Zoom In")
        self._zoom_in_btn.clicked.connect(self.zoom_in)
        self._zoom_out_btn = QPushButton("Zoom Out")
        self._zoom_out_btn.clicked.connect(self.zoom_out)
        self._fit_btn = QPushButton("Fit View")
        self._fit_btn.clicked.connect(self.fit_to_view)
        self._reset_layout_btn = QPushButton("Reset Layout")
        self._reset_layout_btn.clicked.connect(self.reset_layout_positions)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setStyleSheet(f"color: {BORDER_SUBTLE};")

        self._sim_toggle_btn = QPushButton("Toggle Simulator")
        self._sim_toggle_btn.setCheckable(True)
        self._sim_toggle_btn.clicked.connect(self._toggle_simulator)

        self._step_btn = QPushButton("Step")
        self._step_btn.setEnabled(False)
        self._step_btn.clicked.connect(self.step_simulation)

        self._autoplay_btn = QPushButton("Auto-Play")
        self._autoplay_btn.setEnabled(False)
        self._autoplay_btn.clicked.connect(self._toggle_auto_play)

        self._reset_marking_btn = QPushButton("Reset Marking")
        self._reset_marking_btn.setEnabled(False)
        self._reset_marking_btn.clicked.connect(self.reset_simulation)

        self._sim_badge = QLabel("Inspector Mode")
        self._sim_badge.setStyleSheet(badge_stylesheet("info"))

        for w in (
            self._zoom_in_btn,
            self._zoom_out_btn,
            self._fit_btn,
            self._reset_layout_btn,
            sep,
            self._sim_toggle_btn,
            self._step_btn,
            self._autoplay_btn,
            self._reset_marking_btn,
        ):
            tb.addWidget(w)
        tb.addStretch(1)
        tb.addWidget(self._sim_badge)
        layout.addWidget(toolbar_frame)

        # Graphviz fallback warning banner
        self._warn_banner = QFrame()
        self._warn_banner.setObjectName("WarningBanner")
        wb_layout = QVBoxLayout(self._warn_banner)
        wb_layout.setContentsMargins(10, 6, 10, 6)
        self._warn_label = QLabel("")
        self._warn_label.setObjectName("WarningBannerText")
        self._warn_label.setWordWrap(True)
        wb_layout.addWidget(self._warn_label)
        self._warn_banner.setVisible(False)
        layout.addWidget(self._warn_banner)

        # Graphics Scene & View inside bordered card
        canvas_card = QFrame()
        canvas_card.setObjectName("Card")
        cc_layout = QVBoxLayout(canvas_card)
        cc_layout.setContentsMargins(4, 4, 4, 4)

        self._scene = QGraphicsScene(self)
        self._view = _ZoomableGraphicsView(self._scene, self)
        cc_layout.addWidget(self._view)
        layout.addWidget(canvas_card, 1)

        # Footer Node Inspector & Firing Log strip
        footer = QFrame()
        footer.setObjectName("Card")
        fl = QVBoxLayout(footer)
        fl.setContentsMargins(12, 8, 12, 8)
        fl.setSpacing(4)

        self._inspector_label = QLabel(
            "Node Inspector: Discover a Petri net to inspect nodes, drag layout, or run Token-Game simulation."
        )
        self._inspector_label.setObjectName("PageSubtitle")
        self._inspector_label.setWordWrap(True)

        self._history_label = QLabel("Firing History: (inactive)")
        self._history_label.setObjectName("KpiSubtext")
        self._history_label.setWordWrap(True)

        fl.addWidget(self._inspector_label)
        fl.addWidget(self._history_label)
        layout.addWidget(footer)

        self._set_controls_enabled(False)

    def set_model(
        self,
        net: Any,
        initial_marking: Any,
        final_marking: Any,
        layout_data: PetriGraphLayout,
    ) -> None:
        """Render a newly discovered Petri net and initialize a fresh non-mutating simulator."""
        self._stop_auto_play()
        self._layout_data = layout_data
        self._simulator = PetriNetSimulator(net, initial_marking, final_marking)
        self._simulator_active = False
        self._sim_toggle_btn.setChecked(False)

        if layout_data.warning:
            self._warn_label.setText(layout_data.warning)
            self._warn_banner.setVisible(True)
        else:
            self._warn_banner.setVisible(False)

        self._rebuild_scene(layout_data)
        self._set_controls_enabled(True)
        self._refresh_simulator_visuals()
        self.fit_to_view()
        self._inspector_label.setText(
            "Node Inspector: Click any Place or Transition to view details. "
            "Drag nodes to reposition; arcs update automatically."
        )
        self._history_label.setText("Firing History: Toggle Simulator to enable interactive token firing.")

    def clear(self) -> None:
        """Clear canvas, stop simulation, and disable controls (anti-stale policy)."""
        self._stop_auto_play()
        self._scene.clear()
        self._node_items_by_id.clear()
        self._node_items_by_pm4py.clear()
        self._layout_data = None
        self._simulator = None
        self._simulator_active = False
        self._sim_toggle_btn.setChecked(False)
        self._warn_banner.setVisible(False)
        self._set_controls_enabled(False)
        self._sim_badge.setText("Inspector Mode")
        self._sim_badge.setStyleSheet(badge_stylesheet("info"))
        self._inspector_label.setText(
            "Node Inspector: No active Petri net loaded. Run Discovery to render a model."
        )
        self._history_label.setText("Firing History: (none)")

    def zoom_in(self) -> None:
        self._view.scale(1.2, 1.2)

    def zoom_out(self) -> None:
        self._view.scale(1.0 / 1.2, 1.0 / 1.2)

    def fit_to_view(self) -> None:
        bounds = self._scene.itemsBoundingRect()
        if not bounds.isEmpty():
            padded = bounds.adjusted(-30.0, -30.0, 30.0, 30.0)
            self._scene.setSceneRect(padded)
            self._view.fitInView(padded, Qt.AspectRatioMode.KeepAspectRatio)

    def reset_layout_positions(self) -> None:
        if self._layout_data is None:
            return
        for node in self._layout_data.nodes:
            item = self._node_items_by_id.get(node.node_id)
            if item is not None:
                item.setPos(node.x, node.y)
        self.fit_to_view()

    def set_simulator_active(self, active: bool) -> None:
        if self._simulator is None:
            return
        self._simulator_active = active
        self._sim_toggle_btn.setChecked(active)
        if not active:
            self._stop_auto_play()
        self._step_btn.setEnabled(active)
        self._autoplay_btn.setEnabled(active)
        self._reset_marking_btn.setEnabled(active)
        self._refresh_simulator_visuals()

    def step_simulation(self) -> bool:
        if self._simulator is None or not self._simulator_active:
            return False
        step = self._simulator.step_auto()
        self._refresh_simulator_visuals()
        if step is None or self._simulator.is_final_marking_reached() or self._simulator.is_deadlock():
            self._stop_auto_play()
        return step is not None

    def reset_simulation(self) -> None:
        if self._simulator is None:
            return
        self._stop_auto_play()
        self._simulator.reset()
        self._refresh_simulator_visuals()

    def export_png(self, output_path: Path | str, *, scale: float = 2.0) -> Path:
        """Export the full Petri net scene to a high-resolution PNG with white background."""
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        bounds = self._scene.itemsBoundingRect()
        if bounds.isEmpty():
            raise ValueError("Cannot export PNG: Petri net canvas is empty.")

        padded = bounds.adjusted(-32.0, -32.0, 32.0, 32.0)
        width = max(1, int(math.ceil(padded.width() * scale)))
        height = max(1, int(math.ceil(padded.height() * scale)))

        image = QImage(width, height, QImage.Format.Format_ARGB32)
        image.fill(QColor("#FFFFFF"))

        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        self._scene.render(painter, QRectF(0, 0, width, height), padded)
        painter.end()

        if not image.save(str(path), "PNG"):
            raise OSError(f"Failed to save PNG image to {path}")
        return path

    def export_svg(self, output_path: Path | str) -> Path:
        """Export the full Petri net scene to vector SVG via PySide6.QtSvg.QSvgGenerator."""
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        bounds = self._scene.itemsBoundingRect()
        if bounds.isEmpty():
            raise ValueError("Cannot export SVG: Petri net canvas is empty.")

        padded = bounds.adjusted(-32.0, -32.0, 32.0, 32.0)
        width = max(1, int(math.ceil(padded.width())))
        height = max(1, int(math.ceil(padded.height())))

        generator = QSvgGenerator()
        generator.setFileName(str(path))
        generator.setSize(QSize(width, height))
        generator.setViewBox(QRectF(0, 0, width, height))
        generator.setTitle("Petri Net Model")

        painter = QPainter(generator)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(QRectF(0, 0, width, height), QColor("#FFFFFF"))
        self._scene.render(painter, QRectF(0, 0, width, height), padded)
        painter.end()
        return path

    def _rebuild_scene(self, layout_data: PetriGraphLayout) -> None:
        self._scene.clear()
        self._node_items_by_id.clear()
        self._node_items_by_pm4py.clear()

        for node in layout_data.nodes:
            item = _PetriNodeItem(
                node,
                on_moved=None,
                on_clicked=self._on_node_clicked,
            )
            self._scene.addItem(item)
            self._node_items_by_id[node.node_id] = item
            self._node_items_by_pm4py[node.pm4py_name] = item

        for edge in layout_data.edges:
            src = self._node_items_by_id.get(edge.source_id)
            tgt = self._node_items_by_id.get(edge.target_id)
            if src is not None and tgt is not None:
                arc = _PetriArcItem(src, tgt, weight=edge.weight)
                self._scene.addItem(arc)

    def _on_node_clicked(self, item: _PetriNodeItem) -> None:
        node = item.node
        if self._simulator_active and self._simulator is not None and node.node_type != "place":
            enabled = self._simulator.get_enabled_transition_names()
            if node.pm4py_name in enabled:
                self._simulator.fire_transition(node.pm4py_name)
                self._refresh_simulator_visuals()

        if node.node_type == "place":
            cur_tok = (
                self._simulator.get_place_tokens().get(node.pm4py_name, node.initial_tokens)
                if self._simulator is not None
                else node.initial_tokens
            )
            self._inspector_label.setText(
                f"Node Inspector | Type: Place | Name: {node.pm4py_name} | "
                f"Current Tokens: {cur_tok} | Initial Marking: {node.initial_tokens} | "
                f"Final Marking: {node.final_tokens}"
            )
        elif node.node_type == "silent_transition":
            self._inspector_label.setText(
                f"Node Inspector | Type: Silent Transition (tau) | Internal Name: {node.pm4py_name} | "
                "Routing transition (no logged event)."
            )
        else:
            self._inspector_label.setText(
                f"Node Inspector | Type: Labeled Transition | Activity: {node.label} | "
                f"Active Log Frequency: {node.frequency:,} event(s) | Internal Name: {node.pm4py_name}"
            )

    def _toggle_simulator(self, checked: bool) -> None:
        self.set_simulator_active(checked)

    def _toggle_auto_play(self) -> None:
        if self._auto_timer.isActive():
            self._stop_auto_play()
        else:
            if self._simulator is not None and self._simulator_active:
                self._autoplay_btn.setText("Pause")
                self._auto_timer.start()

    def _stop_auto_play(self) -> None:
        if self._auto_timer.isActive():
            self._auto_timer.stop()
        self._autoplay_btn.setText("Auto-Play")

    def _on_auto_play_tick(self) -> None:
        if not self.step_simulation():
            self._stop_auto_play()

    def _refresh_simulator_visuals(self) -> None:
        if self._simulator is None:
            return

        place_tokens = self._simulator.get_place_tokens()
        enabled_names = self._simulator.get_enabled_transition_names()

        for pm_name, item in self._node_items_by_pm4py.items():
            if item.node.node_type == "place":
                item.set_tokens(place_tokens.get(pm_name, 0))
            else:
                item.set_simulator_state(
                    active=self._simulator_active,
                    enabled=(pm_name in enabled_names),
                )

        if not self._simulator_active:
            self._sim_badge.setText("Inspector Mode")
            self._sim_badge.setStyleSheet(badge_stylesheet("info"))
        elif self._simulator.is_final_marking_reached():
            self._sim_badge.setText("Final Marking Reached")
            self._sim_badge.setStyleSheet(badge_stylesheet("success"))
        elif self._simulator.is_deadlock():
            self._sim_badge.setText("Deadlock")
            self._sim_badge.setStyleSheet(badge_stylesheet("error"))
        else:
            self._sim_badge.setText(f"Marking Active ({len(enabled_names)} enabled)")
            self._sim_badge.setStyleSheet(badge_stylesheet("info"))

        history = self._simulator.firing_history
        if history:
            tail = history[-8:]
            seq = " -> ".join(
                f"#{s.step_number}:{'tau' if s.is_silent else s.transition_label}"
                for s in tail
            )
            prefix = "... -> " if len(history) > 8 else ""
            self._history_label.setText(
                f"Firing History ({len(history)} step(s)): {prefix}{seq}"
            )
        elif self._simulator_active:
            self._history_label.setText(
                "Firing History: Click any green enabled transition or click Step / Auto-Play."
            )

        self.simulatorStateChanged.emit(self._sim_badge.text())

    def _set_controls_enabled(self, has_model: bool) -> None:
        for btn in (
            self._zoom_in_btn,
            self._zoom_out_btn,
            self._fit_btn,
            self._reset_layout_btn,
            self._sim_toggle_btn,
        ):
            btn.setEnabled(has_model)
        if not has_model:
            self._step_btn.setEnabled(False)
            self._autoplay_btn.setEnabled(False)
            self._reset_marking_btn.setEnabled(False)
