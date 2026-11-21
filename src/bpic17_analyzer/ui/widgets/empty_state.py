"""Empty-state onboarding card shown before an XES event log is imported."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout, QWidget


class EmptyStateWidget(QWidget):
    """Centered onboarding view prompting the user to import a .xes or .xes.gz log."""

    importRequested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        outer = QVBoxLayout(self)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = QFrame()
        card.setObjectName("EmptyStateCard")
        card.setMaximumWidth(560)
        card.setMinimumWidth(460)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(28, 28, 28, 28)
        layout.setSpacing(14)

        title = QLabel("No Event Log Loaded")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        desc = QLabel(
            "Import a standard XES event log (.xes or .xes.gz) to compute process "
            "statistics, run FBPM Chapter 11 exercises dynamically, inspect case traces, "
            "and export audit-ready CSV reports."
        )
        desc.setObjectName("PageSubtitle")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        attrs = QLabel(
            "Validated attributes on import:\n"
            "- Mandatory: case:concept:name, concept:name, time:timestamp\n"
            "- Optional (for Exercises 11.15 & 11.18): lifecycle:transition, org:resource"
        )
        attrs.setObjectName("KpiSubtext")
        attrs.setWordWrap(True)
        layout.addWidget(attrs)

        cta = QPushButton("Import Event Log (.xes / .xes.gz)")
        cta.setObjectName("PrimaryButton")
        cta.setCursor(Qt.CursorShape.PointingHandCursor)
        cta.clicked.connect(self.importRequested.emit)
        layout.addWidget(cta, 0, Qt.AlignmentFlag.AlignLeft)

        outer.addWidget(card)
