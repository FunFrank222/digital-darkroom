from PySide6.QtWidgets import QApplication, QLabel
import cv2
import numpy as np
from time import monotonic, sleep

from photo_editor.operations.basic import EditOperation
from photo_editor.ui.main_window import MainWindow


def test_main_window_starts_offscreen() -> None:
    app = QApplication.instance() or QApplication([])
    window = MainWindow()

    assert window.windowTitle() == "集你太美"
    assert window.findChild(QLabel, "workspaceBrand").text() == "集你太美"
    assert window.about_action.text() == "关于集你太美"
    assert window.tool_buttons["文字"].text() == "文字"
    assert window.advanced_panel.tabs.tabText(1) == "水印"
    assert not window.document.is_open
    assert not window.close_action.isEnabled()

    window.close()
    app.processEvents()


def wait_for_background_task(app: QApplication, window: MainWindow) -> None:
    window.thread_pool.waitForDone(5000)
    app.processEvents()
    deadline = monotonic() + 5.0
    while not window.work_stack.isEnabled() and monotonic() < deadline:
        app.processEvents()
        sleep(0.001)
    assert window.work_stack.isEnabled()


def test_undo_and_redo_update_the_document(tmp_path) -> None:
    path = tmp_path / "history.png"
    success, encoded = cv2.imencode(".png", np.zeros((10, 20, 3), dtype=np.uint8))
    assert success
    encoded.tofile(path)

    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    assert window.open_image(path)
    assert window.windowTitle() == f"{path.name} — 集你太美"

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


def test_color_and_text_panels_create_history_entries(tmp_path) -> None:
    path = tmp_path / "panels.png"
    success, encoded = cv2.imencode(
        ".png", np.full((80, 120, 3), (40, 80, 160), dtype=np.uint8)
    )
    assert success
    encoded.tofile(path)

    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    assert window.open_image(path)

    window.tool_buttons["颜色"].click()
    window.color_panel.sliders["temperature"].setValue(30)
    assert window._active_preview is not None
    assert window._active_preview.kind == "color"
    window.color_panel._apply()

    window.tool_buttons["文字"].click()
    window.text_panel.text_input.setText("课程设计")
    assert window._active_preview is not None
    assert window._active_preview.kind == "text"
    window.text_panel._apply()

    assert [operation.kind for operation in window.document.operations] == ["color", "text"]
    assert window.undo_stack.count() == 2

    window.undo_stack.setClean()
    window.close()
    app.processEvents()


def test_advanced_beauty_preview_runs_in_background(tmp_path) -> None:
    path = tmp_path / "portrait-region.png"
    rng = np.random.default_rng(22)
    image = rng.integers(30, 210, size=(100, 120, 3), dtype=np.uint8)
    success, encoded = cv2.imencode(".png", image)
    assert success
    encoded.tofile(path)

    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    assert window.open_image(path)
    window._detected_faces = [[30, 20, 50, 60]]
    window.preview_face_beauty({"smooth": 60, "brighten": 8})
    wait_for_background_task(app, window)

    assert window._active_preview is not None
    assert window._active_preview.kind == "beauty"

    window.close()
    app.processEvents()

