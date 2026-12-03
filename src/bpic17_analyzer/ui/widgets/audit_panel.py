"""Compact Audit Metadata strip displaying active filter rule, counts, and warnings."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout


class AuditPanel(QFrame):
    """Compact filter-rule and denominator strip shown on exercise views."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("AuditPanel")
        self.setFrameShape(QFrame.Shape.StyledPanel)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(6)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)

        self._rule_label = QLabel("Click Run Analysis to compute results.")
        self._rule_label.setObjectName("PageSubtitle")
        self._rule_label.setWordWrap(True)
        row.addWidget(self._rule_label, 1)

        self._counts_label = QLabel("")
        self._counts_label.setObjectName("KpiTitle")
        row.addWidget(self._counts_label, 0)
        layout.addLayout(row)

        self._warning_banner = QFrame()
        self._warning_banner.setObjectName("WarningBanner")
        warn_layout = QVBoxLayout(self._warning_banner)
        warn_layout.setContentsMargins(10, 6, 10, 6)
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
        short_rule = rule_description if len(rule_description) <= 130 else rule_description[:127] + "..."
        self._rule_label.setText(f"Rule: {short_rule}")
        self._rule_label.setToolTip(rule_description)

        if matched_count is not None and denominator is not None:
            self._counts_label.setText(f"{matched_count:,} / {denominator:,} cases")
        elif denominator is not None:
            self._counts_label.setText(f"{denominator:,} cases")
        else:
            self._counts_label.setText("")

        warn_list = [w for w in (warnings or []) if w.strip()]
        if warn_list:
            self._warning_label.setText(" | ".join(warn_list))
            self._warning_banner.setVisible(True)
        else:
            self._warning_label.setText("")
            self._warning_banner.setVisible(False)

    def reset(self, default_rule: str = "") -> None:
        self._counts_label.setText("")
        self._rule_label.setText(
            f"Rule: {default_rule}" if default_rule else "Click Run Analysis to compute results."
        )
        self._rule_label.setToolTip(default_rule)
        self._warning_label.setText("")
        self._warning_banner.setVisible(False)
