from PySide6.QtWidgets import QApplication

from photo_editor.ui.main_window import MainWindow


def test_main_window_starts_offscreen() -> None:
    app = QApplication.instance() or QApplication([])
    window = MainWindow()

    assert window.windowTitle() == "数字暗房"
    assert not window.document.is_open
    assert not window.close_action.isEnabled()

    window.close()
    app.processEvents()

