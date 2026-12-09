from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from PySide6.QtCore import QLocale, QPoint, QPointF, Qt
from PySide6.QtGui import QAction, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDoubleSpinBox, QFileDialog, QPushButton, QSpinBox, QToolButton

from photo_editor.ui.curve_editor import CurveEditor
from photo_editor.ui.main_window import MainWindow


@pytest.fixture
def editor(tmp_path: Path):
    path = tmp_path / "source.png"
    source = np.full((300, 500, 3), 65, dtype=np.uint8)
    source[:30, :30] = 160
    Image.fromarray(source).save(path)
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.resize(1240, 900)
    window.show()
    app.processEvents()
    try:
        yield window, path
    finally:
        window.undo_stack.setClean()
        window.close()
        app.processEvents()


def click_button(panel, text: str) -> None:
    button = next(button for button in panel.findChildren(QPushButton) if button.text() == text)
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)


def drag_overlay(window: MainWindow, offset: QPoint) -> None:
    view = window.image_view
    placement = window._overlay_placement
    assert placement is not None
    start = view.mapFromScene(placement.bounds.center())
    end = start + offset
    assert view.viewport().rect().contains(start) and view.viewport().rect().contains(end)
    QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(view.viewport(), end)
    QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, pos=end)


def test_empty_canvas_opens_file_and_step_buttons_adjust_preview(editor, monkeypatch) -> None:
    window, path = editor
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(path), ""))
    QTest.mouseClick(window.image_view._open_button, Qt.MouseButton.LeftButton)
    assert window.document.source_path == path
    assert not window.image_view._open_button.isVisible()

    window.tool_buttons["光线"].click()
    buttons = {button.accessibleName(): button for button in window.adjustment_panel.findChildren(QToolButton)}
    QTest.mouseClick(buttons["增大亮度"], Qt.MouseButton.LeftButton)
    assert window._active_preview.params["brightness"] == 1
    QTest.mouseClick(buttons["减小亮度"], Qt.MouseButton.LeftButton)
    assert window.adjustment_panel.sliders["brightness"].value() == 0
    assert window.undo_stack.count() == 0


def test_live_rotation_cancel_and_undoable_restore(editor) -> None:
    window, path = editor
    assert window.open_image(path)
    source = window.document.render()
    window.tool_buttons["构图"].click()
    panel = window.geometry_panel
    panel.angle.setValue(20)
    panel.angle.setValue(30)
    assert not window.image_view._pixmap_item.transform().isIdentity()
    assert window.undo_stack.count() == 0
    np.testing.assert_array_equal(window.document.render(), source)

    click_button(panel, "取消预览")
    assert window.image_view._pixmap_item.transform().isIdentity()
    assert window._active_preview is None
    assert panel.angle.value() == 0

    panel.angle.setValue(45)
    click_button(panel, "应用任意角度")
    rotated = window.document.render()
    assert rotated.shape != source.shape and window.undo_stack.count() == 1
    assert window.image_view._pixmap_item.transform().isIdentity()
    window.restore_original_action.trigger()
    np.testing.assert_array_equal(window.document.render(), source)
    window.undo_stack.undo()
    np.testing.assert_array_equal(window.document.render(), rotated)
    window.undo_stack.redo()
    np.testing.assert_array_equal(window.document.render(), source)


def test_edit_existing_text_and_drag_respects_later_rotation(editor) -> None:
    window, path = editor
    assert window.open_image(path)
    panel = window.text_panel
    window.tool_buttons["文字与水印"].click()
    panel.text_input.setText("Before")
    drag_overlay(window, QPoint(-35, 0))
    assert panel.x_position.value() < 50
    click_button(panel, "添加文字")
    original = window.document.operations[0]
    window.rotate_image(1)
    rotated = window.document.render()

    window.tool_buttons["文字与水印"].click()
    panel.text_entries.setCurrentIndex(1)
    assert panel.text_input.text() == "Before"
    panel.text_input.setText("After")
    drag_overlay(window, QPoint(42, 0))
    assert panel.y_position.value() > original.params["y_percent"]
    assert window.document.operations[0] == original
    expected = window.document.render(window._active_preview, replace_index=0)
    click_button(panel, "保存修改")

    assert [operation.kind for operation in window.document.operations] == ["text", "rotate"]
    assert window.document.operations[0].params["text"] == "After"
    np.testing.assert_array_equal(window.document.render(), expected)
    window.undo_stack.undo()
    np.testing.assert_array_equal(window.document.render(), rotated)


def test_drag_watermark_at_zoom_and_resize_before_export(editor, tmp_path: Path) -> None:
    window, path = editor
    assert window.open_image(path)
    watermark = tmp_path / "watermark.png"
    Image.new("RGBA", (40, 20), (220, 220, 220, 180)).save(watermark)
    panel = window.advanced_panel
    window.tool_buttons["高级"].click()
    panel.tabs.setCurrentIndex(1)
    panel.watermark_image.setText(str(watermark))
    panel.watermark_position.setCurrentText("中")
    click_button(panel, "预览水印")
    window.image_view.zoom_by(1.25)
    drag_overlay(window, QPoint(40, -30))
    assert panel.watermark_position.currentText() == "自定义"
    assert window._active_preview.params["x_percent"] > 50
    assert window._active_preview.params["y_percent"] < 50
    width = window._overlay_placement.bounds.width()
    panel.watermark_scale.setValue(panel.watermark_scale.value() + 10)
    assert window._overlay_placement.bounds.width() > width
    expected = window.document.render(window._active_preview)
    click_button(panel, "应用水印")
    output = tmp_path / "export.png"
    window.document.save(output)
    with Image.open(output) as exported:
        np.testing.assert_array_equal(np.asarray(exported), expected)


def test_typed_numbers_and_shortcut_undo_restore_controls_and_image(editor) -> None:
    window, path = editor
    assert window.open_image(path)
    window.tool_buttons["光线"].click()
    panel = window.adjustment_panel
    brightness = next(box for box in panel.findChildren(QSpinBox) if box.accessibleName() == "亮度")
    exposure = panel.findChild(QDoubleSpinBox)
    exposure.setLocale(QLocale.c())

    brightness.setFocus()
    brightness.selectAll()
    QTest.keyClicks(brightness, "18")
    QTest.keyClick(brightness, Qt.Key.Key_Return)
    assert panel.sliders["brightness"].value() == 18
    exposure.setFocus()
    exposure.selectAll()
    QTest.keyClicks(exposure, "0.7")
    QTest.keyClick(exposure, Qt.Key.Key_Return)
    assert panel.sliders["exposure"].value() == 7

    QTest.keyClick(exposure.lineEdit(), Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert exposure.value() == 0
    assert brightness.value() == 18
    assert window._active_preview.params["brightness"] == 18
    QTest.keyClick(exposure.lineEdit(), Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert brightness.value() == 0
    assert window._active_preview is None
    assert window.undo_stack.count() == 0

    window.redo_action.trigger()
    assert brightness.value() == 18
    window.redo_action.trigger()
    assert exposure.value() == 0.7

    window.tool_buttons["文字与水印"].click()
    text_input = window.text_panel.text_input
    text_input.setFocus()
    QTest.keyClicks(text_input, "AB")
    QTest.keyClick(text_input, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert text_input.text() == window._active_preview.params["text"] == "A"


def test_drag_is_one_undo_step_and_applied_tools_share_history(editor) -> None:
    window, path = editor
    assert window.open_image(path)
    states = [window.document.render()]
    window.tool_buttons["光线"].click()
    brightness = window.adjustment_panel.sliders["brightness"]
    brightness.setValue(8)
    brightness.setSliderDown(True)
    for value in (16, 24, 35):
        brightness.setValue(value)
    brightness.setSliderDown(False)
    QTest.keyClick(brightness, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert brightness.value() == 8
    click_button(window.adjustment_panel, "应用")
    states.append(window.document.render())

    window.tool_buttons["颜色"].click()
    window.color_panel.sliders["temperature"].setValue(20)
    click_button(window.color_panel, "应用")
    states.append(window.document.render())

    window.tool_buttons["细节"].click()
    window.detail_panel.smooth.setValue(55)
    click_button(window.detail_panel, "应用")
    states.append(window.document.render())

    window.tool_buttons["文字与水印"].click()
    window.text_panel.text_input.setText("Edited")
    click_button(window.text_panel, "添加文字")
    states.append(window.document.render())

    window.tool_buttons["高级"].click()
    window.advanced_panel.tabs.setCurrentIndex(1)
    click_button(window.advanced_panel, "应用水印")
    states.append(window.document.render())
    window.tool_buttons["高级"].click()
    window.advanced_panel.tabs.setCurrentIndex(0)
    click_button(window.advanced_panel, "应用去雾")
    states.append(window.document.render())
    window.tool_buttons["高级"].click()
    window.advanced_panel.tabs.setCurrentIndex(2)
    window._detected_faces = [[100, 80, 120, 130]]
    click_button(window.advanced_panel, "应用人脸美颜")
    states.append(window.document.render())
    window.rotate_image(1)

    window.tool_buttons["文字与水印"].click()
    focused_input = window.text_panel.text_input
    focused_input.setFocus()
    for index, expected in reversed(list(enumerate(states))):
        QTest.keyClick(focused_input, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        assert window.undo_stack.index() == index
        np.testing.assert_array_equal(window.document.render(), expected)


def test_embedded_curves_share_preview_and_history_with_light_controls(editor) -> None:
    window, path = editor
    assert window.open_image(path)
    assert all(action.text() != "实际像素" for action in window.findChildren(QAction))
    window.curves_action.trigger()
    panel = window.adjustment_panel
    editor_widget = panel.findChild(CurveEditor)
    assert editor_widget.isVisible()
    panel.sliders["brightness"].setValue(8)
    window.curves_action.trigger()
    assert panel.sliders["brightness"].value() == 8

    rect = editor_widget.rect()
    point = QPoint(rect.center().x(), rect.height() // 3)
    QTest.mouseClick(editor_widget, Qt.MouseButton.LeftButton, pos=point)
    curve_points = editor_widget.points()
    assert len(curve_points) == 3
    assert window._active_preview.params["curve_points"] == curve_points
    assert window._active_preview.params["brightness"] == 8

    QTest.keyClick(editor_widget, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert editor_widget.points() == [[0, 0], [255, 255]]
    assert window._active_preview.params["brightness"] == 8
    window.redo_action.trigger()
    assert editor_widget.points() == curve_points
    expected = window.document.render(window._active_preview)

    click_button(panel, "应用")
    assert window.document.operations[-1].params["curve_points"] == curve_points
    np.testing.assert_array_equal(window.document.render(), expected)
    window.undo_action.trigger()
    assert not window.document.operations


def test_bottom_tools_keep_preview_when_switching_parameters_or_opening_inspector(editor) -> None:
    window, path = editor
    window.parameters_right_action.setChecked(False)
    assert not window.work_stack.isVisible()
    assert window.open_image(path)
    assert window.tool_buttons["光线"].isChecked()
    panel = window.adjustment_panel
    exposure = panel.sliders["exposure"]
    brightness = panel.sliders["brightness"]
    assert exposure.isVisible() and brightness.isVisible()
    exposure.setValue(6)

    click_button(panel, "亮度")
    assert brightness.isVisible() and not exposure.isVisible()
    brightness.setValue(8)
    preview = window._active_preview
    assert preview.params["exposure"] == 6 and preview.params["brightness"] == 8
    window.work_dock.toggleViewAction().trigger()
    assert window.work_dock.isVisible()
    assert window._active_preview == preview

    click_button(panel, "应用")
    assert window.document.operations == [preview]
    assert window.work_stack.currentWidget() is panel
    assert window.history_view.model().rowCount() == 2
    window.undo_action.trigger()
    assert not window.document.operations
    assert window.close_image()
    assert not window.work_stack.isVisible()
    assert not window.tool_buttons["光线"].isChecked()


def test_switching_parameter_location_keeps_preview_and_controls(editor) -> None:
    window, path = editor
    window.parameters_right_action.setChecked(False)
    assert window.open_image(path)
    window.tool_buttons["光线"].click()
    panel = window.adjustment_panel
    panel.sliders["exposure"].setValue(7)
    preview = window._active_preview
    window._size_workspace_tray(270)
    window._remember_tray_height()
    QApplication.processEvents()
    height = window.workspace.sizes()[1]

    window.parameters_right_action.trigger()
    QApplication.processEvents()
    assert window.sidebar_layout.indexOf(window.work_stack) == 0
    assert window.inspector_tabs.currentIndex() == 0 and window.work_dock.isVisible()
    assert window.work_stack.currentWidget() is panel
    assert window._active_preview == preview and panel.sliders["exposure"].value() == 7
    window.inspector_action.trigger()
    assert window.inspector_tabs.currentIndex() == 1
    assert window._active_preview == preview

    window.parameters_right_action.trigger()
    QApplication.processEvents()
    assert window.bottom_tools_layout.indexOf(window.work_stack) == 0
    assert window._active_preview == preview and panel.sliders["exposure"].value() == 7
    assert panel.sliders["exposure"].isVisible()
    assert abs(window.workspace.sizes()[1] - height) <= 2


def test_wheel_over_parameter_scrolls_only_the_editor(editor) -> None:
    window, path = editor
    window.parameters_right_action.setChecked(False)
    assert window.open_image(path)
    window.tool_buttons["文字与水印"].click()
    window._size_workspace_tray(155)
    QApplication.processEvents()
    panel = window.text_panel
    size = next(box for box in panel.findChildren(QSpinBox) if box.accessibleName() == "字号")
    bar = panel.scroll.verticalScrollBar()
    bar.setValue(0)
    assert bar.maximum() >= 75
    assert panel.apply_button.isVisible() and not panel.scroll.isAncestorOf(panel.apply_button)
    values = []
    bar.valueChanged.connect(values.append)

    def wheel(widget, pixels=0, angle=0):
        point = widget.rect().center()
        event = QWheelEvent(
            QPointF(point), QPointF(widget.mapToGlobal(point)), QPoint(0, pixels), QPoint(0, angle),
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.ScrollUpdate, False,
        )
        QApplication.sendEvent(widget, event)

    size.setFocus()
    wheel(size.lineEdit(), angle=-120)
    QTest.qWait(180)
    assert len(set(values)) > 1 and bar.value() > 0
    assert size.value() == 48 and panel.font_size.value() == 48
    assert window._active_preview is None
    old_scroll = bar.value()
    wheel(panel.opacity, pixels=-14)
    assert bar.value() == old_scroll + 14
    assert panel.opacity.value() == 100


def test_three_text_entries_append_and_one_can_be_edited_and_exported(editor, tmp_path) -> None:
    window, path = editor
    assert window.open_image(path)
    window.tool_buttons["文字与水印"].click()
    panel = window.text_panel
    for text in ("Title", "Subtitle", "Credit"):
        click_button(panel, "＋ 新增文字")
        QTest.keyClicks(panel.text_input, text)
        click_button(panel, "添加文字")

    before = tuple(window.document.operations)
    assert [op.params["text"] for op in before] == ["Title", "Subtitle", "Credit"]
    assert len({(op.params["x_percent"], op.params["y_percent"]) for op in before}) == 3
    assert panel.text_entries.count() == 4
    panel.text_entries.setCurrentIndex(2)
    panel.text_input.setText("Updated subtitle")
    click_button(panel, "保存修改")
    after = tuple(window.document.operations)
    assert after[0] == before[0] and after[2] == before[2]
    assert after[1].params["text"] == "Updated subtitle"
    window.undo_action.trigger()
    assert tuple(window.document.operations) == before
    window.redo_action.trigger()
    assert tuple(window.document.operations) == after
    output = tmp_path / "multiple-texts.png"
    window.document.save(output)
    with Image.open(output) as exported:
        np.testing.assert_array_equal(np.asarray(exported), window.document.render())
