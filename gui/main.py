"""Entry point for Remove AI Watermarks Studio desktop app."""

from __future__ import annotations

import multiprocessing
import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from gui.app import MainWindow
from gui.styles import DARK_STYLESHEET


def _resolve_icon_path() -> Path | None:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    for rel in ("gui/assets/app_icon.ico", "gui/assets/app_icon.png"):
        p = base / rel
        if p.is_file():
            return p
    return None


def main() -> int:
    multiprocessing.freeze_support()
    app = QApplication(sys.argv)
    app.setApplicationName("Remove AI Watermarks Studio")
    app.setStyleSheet(DARK_STYLESHEET)

    icon_path = _resolve_icon_path()
    if icon_path is not None:
        app.setWindowIcon(QIcon(str(icon_path)))

    window = MainWindow()
    if icon_path is not None:
        window.setWindowIcon(QIcon(str(icon_path)))
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
