"""Qt application bootstrap."""

from __future__ import annotations

import logging
import sys

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from photo_editor import APP_NAME
from photo_editor.ui.main_window import MainWindow
from photo_editor.ui.styles import APPLICATION_STYLE


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def _show_unhandled_exception(exc_type, exc_value, exc_traceback) -> None:
    logging.getLogger(__name__).exception(
        "Unhandled exception",
        exc_info=(exc_type, exc_value, exc_traceback),
    )
    app = QApplication.instance()
    if app is not None:
        QMessageBox.critical(
            None,
            "程序遇到错误",
            f"发生未处理的错误：\n{exc_value}\n\n请保留终端日志用于排查。",
        )


def create_application(argv: list[str] | None = None) -> QApplication:
    QCoreApplication.setOrganizationName("JimeiUniversityCourseProject")
    # Keep the existing QSettings key when changing the visible name.
    QCoreApplication.setApplicationName("数字暗房")
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationDisplayName(APP_NAME)
    app.setStyle("Fusion")
    app.setStyleSheet(APPLICATION_STYLE)
    return app


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    sys.excepthook = _show_unhandled_exception
    app = create_application(argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

