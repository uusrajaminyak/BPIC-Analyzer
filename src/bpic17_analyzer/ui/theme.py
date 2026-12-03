"""Centralized enterprise design tokens, light palette, typography, and QSS stylesheet (zero emoji)."""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette

# Color palette tokens (docs/UI_DESIGN_SPEC.md Section 2.1)
BG_CANVAS = "#F6F8FA"
BG_SURFACE = "#FFFFFF"
BG_SIDEBAR = "#0F172A"
BG_SIDEBAR_ACTIVE = "#1E293B"
TEXT_SIDEBAR = "#CBD5E1"
TEXT_SIDEBAR_MUTED = "#64748B"

ACCENT_PRIMARY = "#2563EB"
ACCENT_HOVER = "#1D4ED8"

TEXT_PRIMARY = "#0F172A"
TEXT_SECONDARY = "#475569"
TEXT_MUTED = "#64748B"

BORDER_SUBTLE = "#E2E8F0"

BADGE_SUCCESS_BG = "#ECFDF5"
BADGE_SUCCESS_FG = "#065F46"
BADGE_WARN_BG = "#FFFBEB"
BADGE_WARN_FG = "#92400E"
BADGE_ERROR_BG = "#FEF2F2"
BADGE_ERROR_FG = "#991B1B"
BADGE_INFO_BG = "#EFF6FF"
BADGE_INFO_FG = "#1E40AF"

EVIDENCE_ROW_BG = "#EFF6FF"
EVIDENCE_ROW_FG = "#1E3A8A"

# Typography
FONT_UI_FAMILY = "Segoe UI"
FONT_MONO_FAMILY = "Cascadia Mono"

# Geometry
MIN_WINDOW_WIDTH = 1200
MIN_WINDOW_HEIGHT = 760
SIDEBAR_WIDTH = 240
TOPBAR_HEIGHT = 54
STATUSBAR_HEIGHT = 26
TABLE_ROW_HEIGHT = 32


def build_light_palette() -> QPalette:
    """Return an explicit high-contrast light QPalette immune to OS Dark Mode overrides."""
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(BG_CANVAS))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.Base, QColor(BG_SURFACE))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#F8FAFC"))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(BG_SURFACE))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.Text, QColor(TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.Button, QColor(BG_SURFACE))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.BrightText, QColor("#FFFFFF"))
    pal.setColor(QPalette.ColorRole.Highlight, QColor("#DBEAFE"))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor("#94A3B8"))
    pal.setColor(QPalette.ColorRole.Mid, QColor(BORDER_SUBTLE))
    pal.setColor(QPalette.ColorRole.Dark, QColor("#CBD5E1"))
    return pal


def build_app_stylesheet() -> str:
    """Return the centralized QSS stylesheet for the entire desktop application."""
    return f"""
    QMainWindow, QDialog, QMessageBox {{
        background-color: {BG_CANVAS};
        color: {TEXT_PRIMARY};
        font-family: "{FONT_UI_FAMILY}", "Inter", sans-serif;
        font-size: 10pt;
    }}

    QLabel {{
        color: {TEXT_PRIMARY};
        background-color: transparent;
    }}

    QCheckBox {{
        color: {TEXT_PRIMARY};
        spacing: 6px;
        background-color: transparent;
    }}

    QScrollArea {{
        background-color: transparent;
        border: none;
    }}

    QSplitter::handle {{
        background-color: {BORDER_SUBTLE};
        width: 2px;
        height: 2px;
    }}

    QWidget#Sidebar {{
        background-color: {BG_SIDEBAR};
        border-right: 1px solid #1E293B;
    }}

    QLabel#SidebarTitle {{
        color: #FFFFFF;
        font-size: 10.5pt;
        font-weight: 700;
        letter-spacing: 0.3px;
    }}

    QLabel#SidebarSubtitle {{
        color: {TEXT_SIDEBAR_MUTED};
        font-size: 8.5pt;
    }}

    QLabel#SidebarGroupLabel {{
        color: {TEXT_SIDEBAR_MUTED};
        font-size: 8pt;
        font-weight: 700;
        padding: 12px 14px 4px 14px;
    }}

    QPushButton#NavButton {{
        background-color: transparent;
        color: {TEXT_SIDEBAR};
        text-align: left;
        padding: 9px 14px;
        border: none;
        border-left: 3px solid transparent;
        border-radius: 0px;
        font-size: 10pt;
        font-weight: 500;
    }}

    QPushButton#NavButton:hover {{
        background-color: #162032;
        color: #FFFFFF;
    }}

    QPushButton#NavButton[active="true"] {{
        background-color: {BG_SIDEBAR_ACTIVE};
        color: #FFFFFF;
        font-weight: 600;
        border-left: 3px solid {ACCENT_PRIMARY};
    }}

    QFrame#TopBar {{
        background-color: {BG_SURFACE};
        border-bottom: 1px solid {BORDER_SUBTLE};
    }}

    QLabel#TopBarFileLabel {{
        color: {TEXT_PRIMARY};
        font-size: 10pt;
        font-weight: 600;
    }}

    QLabel#TopBarStatsLabel {{
        color: {TEXT_SECONDARY};
        font-size: 9.5pt;
    }}

    QWidget#WorkspaceCanvas {{
        background-color: {BG_CANVAS};
    }}

    QLabel#PageTitle {{
        color: {TEXT_PRIMARY};
        font-size: 15.5pt;
        font-weight: 700;
    }}

    QLabel#PageSubtitle {{
        color: {TEXT_SECONDARY};
        font-size: 9.5pt;
    }}

    QLabel#SectionTitle {{
        color: {TEXT_PRIMARY};
        font-size: 10.5pt;
        font-weight: 600;
    }}

    QFrame#Card, QFrame#KpiCard, QFrame#EmptyStateCard {{
        background-color: {BG_SURFACE};
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 8px;
    }}

    QFrame#AuditPanel {{
        background-color: #F8FAFC;
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 6px;
    }}

    QLabel#KpiTitle {{
        color: {TEXT_SECONDARY};
        font-size: 9pt;
        font-weight: 600;
    }}

    QLabel#KpiValue {{
        color: {TEXT_PRIMARY};
        font-size: 17pt;
        font-weight: 700;
    }}

    QLabel#KpiSubtext {{
        color: {TEXT_MUTED};
        font-size: 8.5pt;
    }}

    QLabel#TagPill {{
        background-color: {BADGE_INFO_BG};
        color: {BADGE_INFO_FG};
        border: 1px solid #BFDBFE;
        border-radius: 4px;
        padding: 2px 6px;
        font-size: 8pt;
        font-weight: 700;
    }}

    QFrame#WarningBanner {{
        background-color: {BADGE_WARN_BG};
        border: 1px solid #FDE68A;
        border-radius: 6px;
    }}

    QLabel#WarningBannerText {{
        color: {BADGE_WARN_FG};
        font-size: 9.5pt;
        font-weight: 500;
    }}

    QPushButton {{
        background-color: {BG_SURFACE};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 6px;
        padding: 7px 14px;
        font-size: 9.5pt;
        font-weight: 600;
    }}

    QPushButton:hover {{
        background-color: #F1F5F9;
        border-color: #CBD5E1;
    }}

    QPushButton:checked {{
        background-color: {BADGE_INFO_BG};
        color: {BADGE_INFO_FG};
        border-color: {ACCENT_PRIMARY};
    }}

    QPushButton:disabled {{
        color: {TEXT_MUTED};
        background-color: #F8FAFC;
    }}

    QPushButton#PrimaryButton {{
        background-color: {ACCENT_PRIMARY};
        color: #FFFFFF;
        border: 1px solid {ACCENT_PRIMARY};
    }}

    QPushButton#PrimaryButton:hover {{
        background-color: {ACCENT_HOVER};
        border-color: {ACCENT_HOVER};
    }}

    QPushButton#PrimaryButton:disabled {{
        background-color: #93C5FD;
        border-color: #93C5FD;
        color: #FFFFFF;
    }}

    QPushButton#SegmentedButton {{
        background-color: {BG_SURFACE};
        color: {TEXT_SECONDARY};
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 6px;
        padding: 6px 12px;
        font-weight: 600;
    }}

    QPushButton#SegmentedButton[active="true"] {{
        background-color: {ACCENT_PRIMARY};
        color: #FFFFFF;
        border-color: {ACCENT_PRIMARY};
    }}

    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        background-color: {BG_SURFACE};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 6px;
        padding: 6px 10px;
        font-size: 9.5pt;
    }}

    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border-color: {ACCENT_PRIMARY};
    }}

    QComboBox QAbstractItemView {{
        background-color: {BG_SURFACE};
        color: {TEXT_PRIMARY};
        border: 1px solid #CBD5E1;
        selection-background-color: #DBEAFE;
        selection-color: {TEXT_PRIMARY};
        outline: 0px;
        padding: 2px;
    }}

    QComboBox QAbstractItemView::item {{
        background-color: {BG_SURFACE};
        color: {TEXT_PRIMARY};
        padding: 6px 10px;
        min-height: 22px;
    }}

    QComboBox QAbstractItemView::item:hover,
    QComboBox QAbstractItemView::item:selected {{
        background-color: #DBEAFE;
        color: {TEXT_PRIMARY};
    }}

    QListWidget {{
        background-color: {BG_SURFACE};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 6px;
        padding: 4px;
        outline: 0px;
        font-size: 9.5pt;
    }}

    QListWidget::item {{
        background-color: {BG_SURFACE};
        color: {TEXT_PRIMARY};
        padding: 6px 8px;
        border-radius: 4px;
    }}

    QListWidget::item:hover {{
        background-color: #F1F5F9;
        color: {TEXT_PRIMARY};
    }}

    QListWidget::item:selected {{
        background-color: #DBEAFE;
        color: {TEXT_PRIMARY};
    }}

    QPlainTextEdit, QTextEdit {{
        background-color: {BG_SURFACE};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 6px;
        padding: 6px 8px;
        font-size: 9.5pt;
    }}

    QMenu {{
        background-color: {BG_SURFACE};
        color: {TEXT_PRIMARY};
        border: 1px solid #CBD5E1;
        padding: 4px;
    }}

    QMenu::item {{
        padding: 6px 16px;
        border-radius: 4px;
        color: {TEXT_PRIMARY};
    }}

    QMenu::item:selected {{
        background-color: #DBEAFE;
        color: {TEXT_PRIMARY};
    }}

    QMenu::item:disabled {{
        color: {TEXT_MUTED};
    }}

    QTableView {{
        background-color: {BG_SURFACE};
        alternate-background-color: #F8FAFC;
        color: {TEXT_PRIMARY};
        gridline-color: {BORDER_SUBTLE};
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 6px;
        selection-background-color: #DBEAFE;
        selection-color: {TEXT_PRIMARY};
        font-size: 9.5pt;
        outline: 0px;
    }}

    QTableView::item:selected {{
        background-color: #DBEAFE;
        color: {TEXT_PRIMARY};
    }}

    QHeaderView::section {{
        background-color: #F8FAFC;
        color: {TEXT_SECONDARY};
        padding: 7px 10px;
        border: none;
        border-bottom: 1px solid {BORDER_SUBTLE};
        border-right: 1px solid {BORDER_SUBTLE};
        font-weight: 600;
        font-size: 9pt;
    }}

    QTabWidget::pane {{
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 8px;
        background-color: {BG_SURFACE};
        padding: 8px;
    }}

    QTabBar::tab {{
        background-color: transparent;
        color: {TEXT_SECONDARY};
        padding: 8px 16px;
        font-weight: 600;
        border-bottom: 2px solid transparent;
    }}

    QTabBar::tab:selected {{
        color: {ACCENT_PRIMARY};
        border-bottom: 2px solid {ACCENT_PRIMARY};
    }}

    QStatusBar {{
        background-color: {BG_SURFACE};
        color: {TEXT_SECONDARY};
        border-top: 1px solid {BORDER_SUBTLE};
        font-size: 9pt;
    }}

    QProgressBar {{
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 4px;
        background-color: {BG_CANVAS};
        text-align: center;
        max-height: 14px;
    }}

    QProgressBar::chunk {{
        background-color: {ACCENT_PRIMARY};
        border-radius: 3px;
    }}
    """


def badge_stylesheet(kind: str) -> str:
    """Return inline QSS for status badges ('success', 'warn', 'error', 'info')."""
    mapping = {
        "success": (BADGE_SUCCESS_BG, BADGE_SUCCESS_FG, "#A7F3D0"),
        "warn": (BADGE_WARN_BG, BADGE_WARN_FG, "#FDE68A"),
        "error": (BADGE_ERROR_BG, BADGE_ERROR_FG, "#FECACA"),
        "info": (BADGE_INFO_BG, BADGE_INFO_FG, "#BFDBFE"),
    }
    bg, fg, border = mapping.get(kind, mapping["info"])
    return (
        f"background-color: {bg}; color: {fg}; border: 1px solid {border}; "
        "border-radius: 4px; padding: 3px 8px; font-size: 9pt; font-weight: 600;"
    )
