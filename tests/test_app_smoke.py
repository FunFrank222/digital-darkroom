from PySide6.QtWidgets import QApplication
import cv2
import numpy as np

from photo_editor.operations.basic import EditOperation
from photo_editor.ui.main_window import MainWindow


def test_main_window_starts_offscreen() -> None:
    app = QApplication.instance() or QApplication([])
    window = MainWindow()

    assert window.windowTitle() == "数字暗房"
    assert not window.document.is_open
    assert not window.close_action.isEnabled()

    window.close()
    app.processEvents()


def test_undo_and_redo_update_the_document(tmp_path) -> None:
    path = tmp_path / "history.png"
    success, encoded = cv2.imencode(".png", np.zeros((10, 20, 3), dtype=np.uint8))
    assert success
    encoded.tofile(path)

    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    assert window.open_image(path)

    window._push_operation(EditOperation("rotate", "向左旋转 90°", {"turns": 1}))
    assert window.document.render().shape[:2] == (20, 10)
    assert window.undo_stack.count() == 1

    window.undo_stack.undo()
    assert window.document.render().shape[:2] == (10, 20)
    window.undo_stack.redo()
    assert window.document.render().shape[:2] == (20, 10)

    window.undo_stack.undo()
    window.close()
    app.processEvents()

