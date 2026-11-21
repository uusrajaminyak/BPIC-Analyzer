"""Audit Metadata panel displaying active filter rule, matched count, denominator, and warnings."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout


class AuditPanel(QFrame):
    """Explicit filter-rule and denominator audit card required on every exercise view."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("AuditPanel")
        self.setFrameShape(QFrame.Shape.StyledPanel)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)

        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.setSpacing(12)

        title = QLabel("AUDIT METADATA")
        title.setObjectName("TagPill")
        header_row.addWidget(title)

        self._counts_label = QLabel("Not run yet")
        self._counts_label.setObjectName("KpiTitle")
        header_row.addWidget(self._counts_label, 1)
        layout.addLayout(header_row)

        self._rule_label = QLabel("Run this analysis to inspect the active filter rule and denominator.")
        self._rule_label.setObjectName("PageSubtitle")
        self._rule_label.setWordWrap(True)
        layout.addWidget(self._rule_label)

        self._warning_banner = QFrame()
        self._warning_banner.setObjectName("WarningBanner")
        warn_layout = QVBoxLayout(self._warning_banner)
        warn_layout.setContentsMargins(10, 8, 10, 8)
        self._warning_label = QLabel("")
        self._warning_label.setObjectName("WarningBannerText")
        self._warning_label.setWordWrap(True)
        warn_layout.addWidget(self._warning_label)
        self._warning_banner.setVisible(False)
        layout.addWidget(self._warning_banner)

    def set_audit_info(
        self,
        *,
        rule_description: str,
        matched_count: int | None,
        denominator: int | None,
        warnings: list[str] | None = None,
    ) -> None:
        self._rule_label.setText(rule_description)
        if matched_count is not None and denominator is not None:
            self._counts_label.setText(
                f"Matched Cases: {matched_count:,}  |  Active Log Denominator: {denominator:,}"
            )
        elif denominator is not None:
            self._counts_label.setText(f"Active Log Denominator: {denominator:,}")
        else:
            self._counts_label.setText("Not run yet")

        warn_list = [w for w in (warnings or []) if w.strip()]
        if warn_list:
            self._warning_label.setText(" | ".join(warn_list))
            self._warning_banner.setVisible(True)
        else:
            self._warning_label.setText("")
            self._warning_banner.setVisible(False)

    def reset(self, default_rule: str = "") -> None:
        self._counts_label.setText("Not run yet")
        self._rule_label.setText(
            default_rule
            or "Run this analysis to inspect the active filter rule and denominator."
        )
        self._warning_label.setText("")
        self._warning_banner.setVisible(False)
