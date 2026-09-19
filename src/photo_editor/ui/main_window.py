"""Main application window and MVP editing interactions."""

from __future__ import annotations

import logging
from pathlib import Path
from time import perf_counter

from PySide6.QtCore import QSettings, QThreadPool, Qt
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QDragEnterEvent,
    QDropEvent,
    QKeySequence,
    QUndoStack,
)
from PySide6.QtWidgets import (
    QDockWidget,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QToolBar,
    QUndoView,
    QVBoxLayout,
    QWidget,
)

from photo_editor.core.image_document import ImageDocument, ImageLoadError
from photo_editor.advanced.face import FaceDetector, draw_face_boxes
from photo_editor.operations.basic import EditOperation, apply_operation
from photo_editor.ui.adjustment_panel import (
    AdjustmentPanel,
    AdvancedPanel,
    ColorPanel,
    DetailPanel,
    GeometryPanel,
    TextPanel,
)
from photo_editor.ui.commands import AddOperationCommand
from photo_editor.ui.crop_dialog import CropDialog
from photo_editor.ui.histogram_widget import HistogramWidget
from photo_editor.ui.image_view import ImageView
from photo_editor.ui.workers import ImageTask


LOGGER = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.document = ImageDocument()
        self.undo_stack = QUndoStack(self)
        self.settings = QSettings()
        self.tool_buttons: dict[str, QPushButton] = {}
        self._active_preview: EditOperation | None = None
        self._detected_faces: list[list[int]] = []
        self.thread_pool = QThreadPool.globalInstance()
        self._task_token = 0
        # Keep QRunnable and its signal object alive until the queued UI callback runs.
        self._active_tasks: dict[int, ImageTask] = {}

        self.setWindowTitle("数字暗房")
        self.resize(1360, 860)
        self.setMinimumSize(980, 640)
        self.setAcceptDrops(True)

        self.image_view = ImageView(self)
        self.setCentralWidget(self.image_view)

        self._create_actions()
        self._create_menu_bar()
        self._create_toolbar()
        self._create_tool_dock()
        self._create_work_dock()
        self._create_status_bar()
        self._restore_window_state()
        self.undo_stack.cleanChanged.connect(self._update_window_title)
        self._sync_actions()

    def _create_actions(self) -> None:
        self.open_action = QAction("打开图片…", self)
        self.open_action.setShortcut(QKeySequence.StandardKey.Open)
        self.open_action.setStatusTip("打开一张待处理图片")
        self.open_action.triggered.connect(self.open_image_dialog)

        self.save_as_action = QAction("另存为…", self)
        self.save_as_action.setShortcut(QKeySequence.StandardKey.Save)
        self.save_as_action.triggered.connect(self.save_image_as)

        self.close_action = QAction("关闭图片", self)
        self.close_action.setShortcut(QKeySequence.StandardKey.Close)
        self.close_action.triggered.connect(self.close_image)

        self.exit_action = QAction("退出", self)
        self.exit_action.setShortcut(QKeySequence.StandardKey.Quit)
        self.exit_action.triggered.connect(self.close)

        self.undo_action = self.undo_stack.createUndoAction(self, "撤销")
        self.undo_action.setShortcut(QKeySequence.StandardKey.Undo)
        self.redo_action = self.undo_stack.createRedoAction(self, "重做")
        self.redo_action.setShortcut(QKeySequence.StandardKey.Redo)

        self.fit_action = QAction("适应窗口", self)
        self.fit_action.setShortcut("Ctrl+0")
        self.fit_action.triggered.connect(self.image_view.fit_image)

        self.actual_size_action = QAction("实际像素", self)
        self.actual_size_action.setShortcut("Ctrl+1")
        self.actual_size_action.triggered.connect(self.image_view.actual_size)

        self.zoom_in_action = QAction("放大", self)
        self.zoom_in_action.setShortcut(QKeySequence.StandardKey.ZoomIn)
        self.zoom_in_action.triggered.connect(lambda: self.image_view.zoom_by(1.2))

        self.zoom_out_action = QAction("缩小", self)
        self.zoom_out_action.setShortcut(QKeySequence.StandardKey.ZoomOut)
        self.zoom_out_action.triggered.connect(lambda: self.image_view.zoom_by(1 / 1.2))

        self.about_action = QAction("关于数字暗房", self)
        self.about_action.triggered.connect(self._show_about)

    def _create_menu_bar(self) -> None:
        file_menu = self.menuBar().addMenu("文件")
        file_menu.addAction(self.open_action)
        file_menu.addAction(self.save_as_action)
        file_menu.addAction(self.close_action)
        file_menu.addSeparator()
        file_menu.addAction(self.exit_action)

        edit_menu = self.menuBar().addMenu("编辑")
        edit_menu.addAction(self.undo_action)
        edit_menu.addAction(self.redo_action)

        view_menu = self.menuBar().addMenu("视图")
        view_menu.addAction(self.fit_action)
        view_menu.addAction(self.actual_size_action)
        view_menu.addAction(self.zoom_in_action)
        view_menu.addAction(self.zoom_out_action)

        help_menu = self.menuBar().addMenu("帮助")
        help_menu.addAction(self.about_action)

    def _create_toolbar(self) -> None:
        toolbar = QToolBar("常用工具", self)
        toolbar.setObjectName("mainToolbar")
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        toolbar.addAction(self.open_action)
        toolbar.addAction(self.save_as_action)
        toolbar.addSeparator()
        toolbar.addAction(self.undo_action)
        toolbar.addAction(self.redo_action)
        toolbar.addSeparator()
        toolbar.addAction(self.fit_action)
        toolbar.addAction(self.actual_size_action)
        toolbar.addAction(self.zoom_out_action)
        toolbar.addAction(self.zoom_in_action)
        toolbar.addSeparator()
        self.compare_button = QPushButton("按住看原图")
        self.compare_button.setObjectName("compareButton")
        self.compare_button.setEnabled(False)
        self.compare_button.pressed.connect(self._show_source_image)
        self.compare_button.released.connect(self._restore_current_preview)
        toolbar.addWidget(self.compare_button)
        self.addToolBar(toolbar)

    def _create_tool_dock(self) -> None:
        dock = QDockWidget("调整工具", self)
        dock.setObjectName("toolsDock")
        dock.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        dock.setMinimumWidth(220)

        panel = QWidget(dock)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 16, 14, 16)
        layout.setSpacing(10)

        eyebrow = QLabel("EDITING MODULES")
        eyebrow.setObjectName("eyebrow")
        layout.addWidget(eyebrow)

        for label in ("构图", "光线", "颜色", "细节", "高级", "文字与水印"):
            button = QPushButton(label)
            button.setObjectName("toolCategory")
            button.setCheckable(True)
            button.setEnabled(False)
            button.setToolTip("将在后续开发阶段启用")
            self.tool_buttons[label] = button
            layout.addWidget(button)

        self.tool_buttons["构图"].clicked.connect(
            lambda: self._show_work_panel("geometry", "构图")
        )
        self.tool_buttons["光线"].clicked.connect(
            lambda: self._show_work_panel("adjust", "光线")
        )
        self.tool_buttons["颜色"].clicked.connect(
            lambda: self._show_work_panel("color", "颜色")
        )
        self.tool_buttons["细节"].clicked.connect(
            lambda: self._show_work_panel("detail", "细节")
        )
        self.tool_buttons["高级"].clicked.connect(
            lambda: self._show_work_panel("advanced", "高级")
        )
        self.tool_buttons["文字与水印"].clicked.connect(
            lambda: self._show_work_panel("text", "文字与水印")
        )
        layout.addStretch(1)
        dock.setWidget(panel)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)

    def _create_work_dock(self) -> None:
        self.work_dock = QDockWidget("工作面板", self)
        self.work_dock.setObjectName("historyDock")
        self.work_dock.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        self.work_dock.setMinimumWidth(270)

        work_container = QWidget(self.work_dock)
        work_layout = QVBoxLayout(work_container)
        work_layout.setContentsMargins(0, 0, 0, 0)
        work_layout.setSpacing(0)
        histogram_label = QLabel("  RGB HISTOGRAM")
        histogram_label.setObjectName("eyebrow")
        self.histogram = HistogramWidget()
        work_layout.addWidget(histogram_label)
        work_layout.addWidget(self.histogram)

        self.work_stack = QStackedWidget(work_container)
        self.history_view = QUndoView(self.undo_stack)
        self.history_view.setObjectName("historyList")
        self.history_view.setEmptyLabel("原始图片")

        self.adjustment_panel = AdjustmentPanel()
        self.adjustment_panel.preview_changed.connect(self._show_preview)
        self.adjustment_panel.apply_requested.connect(self._push_operation)
        self.adjustment_panel.cancel_requested.connect(lambda: self._show_preview(None))

        self.color_panel = ColorPanel()
        self.color_panel.preview_changed.connect(self._show_preview)
        self.color_panel.apply_requested.connect(self._push_operation)
        self.color_panel.cancel_requested.connect(lambda: self._show_preview(None))

        self.detail_panel = DetailPanel()
        self.detail_panel.preview_changed.connect(self._show_preview)
        self.detail_panel.apply_requested.connect(self._push_operation)
        self.detail_panel.cancel_requested.connect(lambda: self._show_preview(None))

        self.text_panel = TextPanel()
        self.text_panel.preview_changed.connect(self._show_preview)
        self.text_panel.apply_requested.connect(self._push_operation)
        self.text_panel.cancel_requested.connect(lambda: self._show_preview(None))

        self.advanced_panel = AdvancedPanel()
        self.advanced_panel.preview_changed.connect(self._preview_advanced_operation)
        self.advanced_panel.apply_requested.connect(self._push_operation)
        self.advanced_panel.cancel_requested.connect(lambda: self._show_preview(None))
        self.advanced_panel.detect_requested.connect(self.detect_faces)
        self.advanced_panel.beauty_preview_requested.connect(self.preview_face_beauty)
        self.advanced_panel.beauty_apply_requested.connect(self.apply_face_beauty)

        self.geometry_panel = GeometryPanel()
        self.geometry_panel.rotate_requested.connect(self.rotate_image)
        self.geometry_panel.angle_requested.connect(self.rotate_free)
        self.geometry_panel.crop_requested.connect(self.crop_image)

        self.panel_indexes = {
            "history": self.work_stack.addWidget(self.history_view),
            "adjust": self.work_stack.addWidget(self.adjustment_panel),
            "color": self.work_stack.addWidget(self.color_panel),
            "detail": self.work_stack.addWidget(self.detail_panel),
            "text": self.work_stack.addWidget(self.text_panel),
            "advanced": self.work_stack.addWidget(self.advanced_panel),
            "geometry": self.work_stack.addWidget(self.geometry_panel),
        }
        self.work_stack.setCurrentIndex(self.panel_indexes["history"])
        work_layout.addWidget(self.work_stack, 1)
        self.work_dock.setWidget(work_container)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.work_dock)

    def _create_status_bar(self) -> None:
        status = QStatusBar(self)
        self.setStatusBar(status)
        self.file_status = QLabel("尚未打开图片")
        self.image_status = QLabel("— × —  |  —")
        self.zoom_status = QLabel("100%")
        self.image_status.setObjectName("dataLabel")
        self.zoom_status.setObjectName("dataLabel")
        status.addWidget(self.file_status, 1)
        status.addPermanentWidget(self.image_status)
        status.addPermanentWidget(self.zoom_status)
        self.image_view.zoom_changed.connect(
            lambda value: self.zoom_status.setText(f"{value}%")
        )

    def open_image_dialog(self) -> None:
        if not self._confirm_discard_changes():
            return
        start_dir = self.settings.value("files/lastDirectory", str(Path.home()))
        path, _ = QFileDialog.getOpenFileName(
            self,
            "打开图片",
            str(start_dir),
            "图片文件 (*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp);;所有文件 (*)",
        )
        if path:
            self.open_image(path, confirm=False)

    def open_image(self, path: str | Path, confirm: bool = True) -> bool:
        if confirm and not self._confirm_discard_changes():
            return False
        try:
            pixels = self.document.open(path)
        except ImageLoadError as exc:
            LOGGER.warning("Could not open image %s: %s", path, exc)
            QMessageBox.warning(self, "无法打开图片", str(exc))
            return False

        self.undo_stack.clear()
        self.undo_stack.setClean()
        self._task_token += 1
        self.work_stack.setEnabled(True)
        self._reset_tool_panels()
        self._active_preview = None
        self._detected_faces = []
        self.image_view.set_image(pixels)
        self.histogram.set_image(pixels)
        assert self.document.source_path is not None
        self.settings.setValue("files/lastDirectory", str(self.document.source_path.parent))
        self.file_status.setText(str(self.document.source_path))
        self._update_image_status(pixels)
        self.statusBar().showMessage("图片已打开", 2500)
        self._update_window_title()
        self._sync_actions()
        return True

    def save_image_as(self) -> bool:
        if not self.document.is_open:
            return False
        assert self.document.source_path is not None
        initial = self.document.source_path.with_name(
            f"{self.document.source_path.stem}-edited{self.document.source_path.suffix}"
        )
        path, _ = QFileDialog.getSaveFileName(
            self,
            "另存为",
            str(initial),
            "JPEG 图片 (*.jpg *.jpeg);;PNG 图片 (*.png);;BMP 图片 (*.bmp);;TIFF 图片 (*.tif *.tiff);;WEBP 图片 (*.webp)",
        )
        if not path:
            return False
        output = Path(path)
        if not output.suffix:
            output = output.with_suffix(".png")
        try:
            saved_path = self.document.save(output)
        except (OSError, ValueError) as exc:
            LOGGER.warning("Could not save image %s: %s", output, exc)
            QMessageBox.warning(self, "无法保存图片", str(exc))
            return False
        self.undo_stack.setClean()
        self.file_status.setText(f"已导出：{saved_path}")
        self.statusBar().showMessage("图片保存完成", 3000)
        return True

    def close_image(self) -> bool:
        if not self.document.is_open:
            return True
        if not self._confirm_discard_changes():
            return False
        self.document.close()
        self._task_token += 1
        self.work_stack.setEnabled(True)
        self.undo_stack.clear()
        self.image_view.clear_image()
        self.histogram.clear()
        self._reset_tool_panels()
        self._active_preview = None
        self._detected_faces = []
        self.work_stack.setCurrentIndex(self.panel_indexes["history"])
        self.file_status.setText("尚未打开图片")
        self.image_status.setText("— × —  |  —")
        self._update_window_title()
        self._sync_actions()
        return True

    def rotate_image(self, turns: int) -> None:
        if not self.document.is_open:
            return
        label = "向左旋转 90°" if turns == 1 else "向右旋转 90°"
        self._push_operation(EditOperation("rotate", label, {"turns": turns}))

    def rotate_free(self, angle: int) -> None:
        if not self.document.is_open or not angle:
            return
        self._push_operation(
            EditOperation("rotate", f"旋转 {angle:+d}°", {"angle": angle})
        )

    def crop_image(self) -> None:
        if not self.document.is_open:
            return
        pixels = self.document.render()
        dialog = CropDialog(pixels, self)
        if dialog.exec() != CropDialog.DialogCode.Accepted:
            return
        x, y, width, height = dialog.selection()
        if (x, y, width, height) == (0, 0, pixels.shape[1], pixels.shape[0]):
            self.statusBar().showMessage("未选择裁剪区域，图片保持不变", 2500)
            return
        self._push_operation(
            EditOperation(
                "crop",
                f"裁剪 {width} × {height}",
                {"x": x, "y": y, "width": width, "height": height},
            )
        )

    def detect_faces(self) -> None:
        if not self.document.is_open:
            return
        pixels = self.document.render()
        started = perf_counter()
        self._start_image_task(
            "正在检测人脸…",
            lambda: FaceDetector().detect(pixels),
            lambda boxes: self._finish_face_detection(boxes, started),
        )

    def _finish_face_detection(self, boxes: list[list[int]], started: float) -> None:
        self._detected_faces = boxes
        self.advanced_panel.set_face_count(len(boxes))
        pixels = self.document.render()
        elapsed_ms = (perf_counter() - started) * 1000
        if boxes:
            annotated = draw_face_boxes(pixels, boxes)
            self.image_view.set_image(annotated)
            self.histogram.set_image(pixels)
            self.statusBar().showMessage(
                f"检测到 {len(boxes)} 张人脸，用时 {elapsed_ms:.0f} ms；检测框不会导出"
            )
        else:
            self._show_preview(None)
            self.statusBar().showMessage(f"未检测到人脸，用时 {elapsed_ms:.0f} ms", 4000)

    def preview_face_beauty(self, params: dict[str, int]) -> None:
        operation = self._beauty_operation(params)
        if operation is not None:
            base = self.document.render()
            self._start_image_task(
                "正在预览人脸美颜…",
                lambda: apply_operation(base, operation),
                lambda result: self._display_async_preview(operation, result),
            )

    def apply_face_beauty(self, params: dict[str, int]) -> None:
        operation = self._beauty_operation(params)
        if operation is not None:
            self._push_operation(operation)

    def _beauty_operation(self, params: dict[str, int]) -> EditOperation | None:
        if not self._detected_faces:
            self.detect_faces()
            self.statusBar().showMessage("请等待人脸检测完成后再次点击美颜", 4000)
            return None
        operation_params = {"boxes": [box.copy() for box in self._detected_faces], **params}
        return EditOperation(
            "beauty",
            f"人脸美颜 {len(self._detected_faces)} 人",
            operation_params,
        )

    def _preview_advanced_operation(self, operation: EditOperation) -> None:
        if operation.kind != "dehaze":
            self._show_preview(operation)
            return
        base = self.document.render()
        self._start_image_task(
            "正在计算去雾预览…",
            lambda: apply_operation(base, operation),
            lambda result: self._display_async_preview(operation, result),
        )

    def _display_async_preview(self, operation: EditOperation, pixels) -> None:
        self._active_preview = operation
        self.image_view.set_image(pixels)
        self.histogram.set_image(pixels)
        self._update_image_status(pixels, preview=True)

    def _start_image_task(self, label: str, function, success_callback) -> None:
        self._task_token += 1
        token = self._task_token
        self.work_stack.setEnabled(False)
        self.statusBar().showMessage(label)
        task = ImageTask(token, function)
        task.signals.completed.connect(
            lambda completed_token, result: self._complete_image_task(
                completed_token, result, success_callback
            )
        )
        task.signals.failed.connect(self._fail_image_task)
        self._active_tasks[token] = task
        self.thread_pool.start(task)

    def _complete_image_task(self, token: int, result, success_callback) -> None:
        self._active_tasks.pop(token, None)
        if token != self._task_token:
            return
        self.work_stack.setEnabled(True)
        self.statusBar().showMessage("处理完成", 2000)
        success_callback(result)

    def _fail_image_task(self, token: int, message: str) -> None:
        self._active_tasks.pop(token, None)
        if token != self._task_token:
            return
        self.work_stack.setEnabled(True)
        LOGGER.warning("Background image task failed: %s", message)
        self.advanced_panel.set_face_error(message)
        QMessageBox.warning(self, "处理失败", message)

    def _push_operation(self, operation: EditOperation) -> None:
        self._show_preview(None)
        command = AddOperationCommand(self.document, operation, self._on_pipeline_changed)
        self.undo_stack.push(command)
        self.work_stack.setCurrentIndex(self.panel_indexes["history"])

    def _show_preview(self, operation: EditOperation | None) -> None:
        if not self.document.is_open:
            return
        self._active_preview = operation
        pixels = self.document.render(preview=operation)
        self.image_view.set_image(pixels)
        self.histogram.set_image(pixels)
        self._update_image_status(pixels, preview=operation is not None)

    def _on_pipeline_changed(self) -> None:
        pixels = self.document.render()
        self._active_preview = None
        self._detected_faces = []
        self.advanced_panel.set_face_count(0)
        self.image_view.set_image(pixels)
        self.histogram.set_image(pixels)
        self._update_image_status(pixels)
        self._update_window_title()
        self._sync_actions()

    def _show_work_panel(self, panel: str, selected_tool: str) -> None:
        self._task_token += 1
        self.work_stack.setEnabled(True)
        self._reset_tool_panels()
        self._show_preview(None)
        self.work_stack.setCurrentIndex(self.panel_indexes[panel])
        if panel == "advanced":
            self.advanced_panel.set_face_count(len(self._detected_faces))
        for label, button in self.tool_buttons.items():
            button.setChecked(label == selected_tool)

    def _reset_tool_panels(self) -> None:
        for panel in (
            self.adjustment_panel,
            self.color_panel,
            self.detail_panel,
            self.text_panel,
            self.advanced_panel,
        ):
            panel.reset_values(emit=False)

    def _show_source_image(self) -> None:
        if self.document.source_pixels is not None:
            self.image_view.set_image(self.document.source_pixels)
            self.histogram.set_image(self.document.source_pixels)
            self._update_image_status(self.document.source_pixels, preview=True)
            self.statusBar().showMessage("正在查看原图")

    def _restore_current_preview(self) -> None:
        if self.document.is_open:
            self._show_preview(self._active_preview)
            self.statusBar().clearMessage()

    def _update_image_status(self, pixels, preview: bool = False) -> None:
        height, width = pixels.shape[:2]
        channels = 1 if pixels.ndim == 2 else pixels.shape[2]
        channel_text = {1: "灰度", 3: "RGB", 4: "RGBA"}.get(channels, f"{channels} 通道")
        suffix = "  |  预览" if preview else ""
        self.image_status.setText(f"{width} × {height}  |  {channel_text}{suffix}")

    def _sync_actions(self) -> None:
        enabled = self.document.is_open
        for action in (
            self.save_as_action,
            self.close_action,
            self.fit_action,
            self.actual_size_action,
            self.zoom_in_action,
            self.zoom_out_action,
        ):
            action.setEnabled(enabled)
        for label, button in self.tool_buttons.items():
            implemented = label in {"构图", "光线", "颜色", "细节", "高级", "文字与水印"}
            button.setEnabled(enabled and implemented)
            button.setToolTip("" if implemented else "将在后续开发阶段启用")
        self.compare_button.setEnabled(enabled)

    def _update_window_title(self) -> None:
        if not self.document.is_open or self.document.source_path is None:
            self.setWindowTitle("数字暗房")
            return
        dirty = " *" if not self.undo_stack.isClean() else ""
        self.setWindowTitle(f"{self.document.source_path.name}{dirty} — 数字暗房")

    def _confirm_discard_changes(self) -> bool:
        if not self.document.is_open or self.undo_stack.isClean():
            return True
        result = QMessageBox.question(
            self,
            "保存修改",
            "当前图片有尚未导出的修改。",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if result == QMessageBox.StandardButton.Save:
            return self.save_image_as()
        return result == QMessageBox.StandardButton.Discard

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        urls = event.mimeData().urls()
        if len(urls) == 1 and urls[0].isLocalFile():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        urls = event.mimeData().urls()
        if urls and self.open_image(urls[0].toLocalFile()):
            event.acceptProposedAction()

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            "关于数字暗房",
            "数字暗房 1.0\n\n数字信号与图像处理课程实践项目。",
        )

    def _restore_window_state(self) -> None:
        geometry = self.settings.value("window/geometry")
        state = self.settings.value("window/state")
        if geometry:
            self.restoreGeometry(geometry)
        if state:
            self.restoreState(state)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if not self._confirm_discard_changes():
            event.ignore()
            return
        self.settings.setValue("window/geometry", self.saveGeometry())
        self.settings.setValue("window/state", self.saveState())
        event.accept()
