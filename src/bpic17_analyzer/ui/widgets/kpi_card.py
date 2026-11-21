"""Reusable KPI metric card widget."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout


class KpiCard(QFrame):
    """Enterprise metric card with optional tag pill, title, prominent value, and subtext."""

    def __init__(
        self,
        title: str,
        value: str = "-",
        *,
        tag: str | None = None,
        subtext: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("KpiCard")
        self.setFrameShape(QFrame.Shape.StyledPanel)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(8)

        self._title_label = QLabel(title)
        self._title_label.setObjectName("KpiTitle")
        self._title_label.setWordWrap(True)
        top_row.addWidget(self._title_label, 1)

        self._tag_label = QLabel(tag or "")
        self._tag_label.setObjectName("TagPill")
        self._tag_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._tag_label.setVisible(bool(tag))
        top_row.addWidget(self._tag_label, 0, Qt.AlignmentFlag.AlignTop)

        layout.addLayout(top_row)

        self._value_label = QLabel(value)
        self._value_label.setObjectName("KpiValue")
        self._value_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self._value_label)

        self._subtext_label = QLabel(subtext)
        self._subtext_label.setObjectName("KpiSubtext")
        self._subtext_label.setWordWrap(True)
        self._subtext_label.setVisible(bool(subtext))
        layout.addWidget(self._subtext_label)

    def set_value(self, value: str, *, subtext: str | None = None, tooltip: str = "") -> None:
        self._value_label.setText(value)
        self._value_label.setToolTip(tooltip)
        if subtext is not None:
            self._subtext_label.setText(subtext)
            self._subtext_label.setVisible(bool(subtext))

    def set_tag(self, tag: str) -> None:
        self._tag_label.setText(tag)
        self._tag_label.setVisible(bool(tag))
