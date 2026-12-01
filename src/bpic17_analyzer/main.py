"""Desktop entry point for Process Mining Studio."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parent.parent
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from bpic17_analyzer import __app_name__, __version__
from bpic17_analyzer.services.controller import AppStateController
from bpic17_analyzer.ui.main_window import MainWindow
from bpic17_analyzer.ui.theme import (
    FONT_UI_FAMILY,
    build_app_stylesheet,
    build_light_palette,
)


def main(argv: list[str] | None = None) -> int:
    """Launch the PySide6 desktop application."""
    app = QApplication(sys.argv if argv is None else argv)
    app.setStyle("Fusion")
    if hasattr(app.styleHints(), "setColorScheme") and hasattr(Qt, "ColorScheme"):
        app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setPalette(build_light_palette())
    app.setApplicationName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setFont(QFont(FONT_UI_FAMILY, 10))
    app.setStyleSheet(build_app_stylesheet())

    controller = AppStateController()
    window = MainWindow(controller)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
