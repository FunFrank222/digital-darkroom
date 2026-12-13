"""Main application window and MVP editing interactions."""

from __future__ import annotations

import logging
from pathlib import Path
from time import perf_counter

from PySide6.QtCore import QEvent, QSettings, QThreadPool, Qt
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QDragEnterEvent,
    QDropEvent,
    QKeySequence,
    QPainter,
    QPixmap,
    QUndoStack,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QDockWidget,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QTabWidget,
    QToolBar,
    QToolButton,
    QUndoView,
    QVBoxLayout,
    QWidget,
)

from photo_editor import APP_NAME, __version__
from photo_editor.advanced.watermark import add_export_footer, footer_timestamp
from photo_editor.ui.image_view import array_to_qimage
from photo_editor.core.image_document import ImageDocument, ImageLoadError
from photo_editor.advanced.face import FaceDetector, auto_beauty_params, draw_face_boxes
from photo_editor.operations.basic import EditOperation, apply_operation
from photo_editor.ui.adjustment_panel import (
    AdjustmentPanel,
    AdvancedPanel,
    ColorPanel,
    DetailPanel,
    GeometryPanel,
    TextPanel,
)
from photo_editor.ui.commands import (
    AddOperationCommand,
    ReplaceOperationCommand,
    RestoreOriginalCommand,
)
from photo_editor.ui.crop_dialog import CropDialog
from photo_editor.ui.histogram_widget import HistogramWidget
from photo_editor.ui.image_view import ImageView
from photo_editor.ui.overlay_geometry import OverlayPlacement, locate_overlay
from photo_editor.ui.preview_history import PreviewHistory
from photo_editor.ui.workers import ImageTask


LOGGER = logging.getLogger(__name__)


class ElidedLabel(QLabel):
    """Keep long file names and paths from crowding neighboring controls."""

    def __init__(self, text: str = "") -> None:
        super().__init__(text)
        self.setMinimumWidth(1)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def paintEvent(self, event) -> None:  # noqa: N802
        rect = self.contentsRect().adjusted(8, 0, -8, 0)
        if rect.isEmpty():
            return
        painter = QPainter(self)
        painter.setPen(self.palette().color(self.foregroundRole()))
        filename = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideMiddle, rect.width())
        painter.drawText(rect, int(self.alignment()), filename)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.document = ImageDocument()
        self.undo_stack = QUndoStack(self)
        self.settings = QSettings()
        self._parameters_in_sidebar = False
        self._history_visible_when_below = False
        self._bottom_tray_height = self.settings.value("window/parameterTrayHeight", 250, type=int)
        self._sidebar_width = self.settings.value("window/parameterSidebarWidth", 360, type=int)
        self.tool_buttons: dict[str, QPushButton] = {}
        self._active_preview: EditOperation | None = None
        self._preview_history = PreviewHistory()
        self._pending_preview = False
        self._overlay_placement: OverlayPlacement | None = None
        self._rotation_channels = 0
        self._detected_faces: list[list[int]] = []
        self._detected_landmarks: list[list[tuple[float, float]]] = []
        self.thread_pool = QThreadPool.globalInstance()
        self._task_token = 0
        # Keep QRunnable and its signal object alive until the queued UI callback runs.
        self._active_tasks: dict[int, ImageTask] = {}

        self.setWindowTitle(APP_NAME)
        self.resize(1360, 860)
        self.setMinimumSize(980, 640)
        self.setAcceptDrops(True)

        self.image_view = ImageView(self)
        self.image_view.open_requested.connect(self.open_image_dialog)
        self.image_view.overlay_moved.connect(self._move_overlay)

        self._create_actions()
        self._create_menu_bar()
        self._create_toolbar()
        self._create_inspector()
        self._create_workspace()
        self._create_status_bar()
        self._restore_window_state()
        self._update_workspace_tray()
        self.undo_stack.cleanChanged.connect(self._update_window_title)
        self.undo_stack.indexChanged.connect(self._sync_history_actions)
        QApplication.instance().installEventFilter(self)
        self._sync_actions()

    def _create_actions(self) -> None:
        self.open_action = QAction("打开图片…", self)
        self.open_action.setShortcut(QKeySequence.StandardKey.Open)
        self.open_action.setStatusTip("打开一张待处理图片")
        self.open_action.triggered.connect(self.open_image_dialog)

        self._export_footer: tuple[str, str, str] | None = None
        self.export_footer_action = QAction("生成底栏水印…", self)
        self.export_footer_action.triggered.connect(self.configure_export_footer)
        self.save_as_action = QAction("另存为…", self)
        self.save_as_action.setShortcut(QKeySequence.StandardKey.Save)
        self.save_as_action.triggered.connect(self.save_image_as)

        self.close_action = QAction("关闭图片", self)
        self.close_action.setShortcut(QKeySequence.StandardKey.Close)
        self.close_action.triggered.connect(self.close_image)

        self.exit_action = QAction("退出", self)
        self.exit_action.setShortcut(QKeySequence.StandardKey.Quit)
        self.exit_action.triggered.connect(self.close)

        self.undo_action = QAction("撤销", self)
        self.undo_action.setShortcuts(QKeySequence.StandardKey.Undo)
        self.undo_action.triggered.connect(self.undo_edit)
        self.redo_action = QAction("重做", self)
        self.redo_action.setShortcuts(QKeySequence.StandardKey.Redo)
        self.redo_action.triggered.connect(self.redo_edit)
        self.curves_action = QAction("曲线调整", self)
        self.curves_action.triggered.connect(self._focus_curve_editor)
        self.restore_original_action = QAction("恢复原图", self)
        self.restore_original_action.setToolTip("清除当前图片的全部编辑，可撤销")
        self.restore_original_action.triggered.connect(self.restore_original)

        self.fit_action = QAction("适应窗口", self)
        self.fit_action.setShortcut("Ctrl+0")
        self.fit_action.triggered.connect(self.image_view.fit_image)

        self.zoom_in_action = QAction("放大", self)
        self.zoom_in_action.setShortcut(QKeySequence.StandardKey.ZoomIn)
        self.zoom_in_action.triggered.connect(lambda: self.image_view.zoom_by(1.2))

        self.zoom_out_action = QAction("缩小", self)
        self.zoom_out_action.setShortcut(QKeySequence.StandardKey.ZoomOut)
        self.zoom_out_action.triggered.connect(lambda: self.image_view.zoom_by(1 / 1.2))

        self.about_action = QAction(f"关于{APP_NAME}", self)
        self.about_action.triggered.connect(self._show_about)

        self.parameters_right_action = QAction("参数位置：下方", self)
        self.parameters_right_action.setCheckable(True)
        self.parameters_right_action.setToolTip("在画布下方和右侧之间切换参数面板")
        self.inspector_action = QAction("历史与直方图", self)
        self.inspector_action.triggered.connect(self._show_inspector_history)

    def _create_menu_bar(self) -> None:
        file_menu = self.menuBar().addMenu("文件")
        file_menu.addAction(self.open_action)
        file_menu.addAction(self.save_as_action)
        file_menu.addAction(self.export_footer_action)
        file_menu.addAction(self.close_action)
        file_menu.addSeparator()
        file_menu.addAction(self.exit_action)

        edit_menu = self.menuBar().addMenu("编辑")
        edit_menu.addAction(self.undo_action)
        edit_menu.addAction(self.redo_action)
        edit_menu.addAction(self.restore_original_action)
        edit_menu.addSeparator()
        edit_menu.addAction(self.curves_action)

        self.view_menu = self.menuBar().addMenu("视图")
        self.view_menu.addAction(self.fit_action)
        self.view_menu.addAction(self.zoom_in_action)
        self.view_menu.addAction(self.zoom_out_action)

        help_menu = self.menuBar().addMenu("帮助")
        help_menu.addAction(self.about_action)

    def _create_toolbar(self) -> None:
        toolbar = QToolBar("常用工具", self)
        toolbar.setObjectName("mainToolbar")
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        brand = QLabel(APP_NAME)
        brand.setObjectName("workspaceBrand")
        toolbar.addWidget(brand)
        toolbar.addSeparator()
        toolbar.addAction(self.open_action)
        toolbar.addSeparator()
        toolbar.addAction(self.undo_action)
        toolbar.addAction(self.redo_action)
        toolbar.addAction(self.restore_original_action)
        self.filename_label = ElidedLabel()
        self.filename_label.setObjectName("workspaceFilename")
        self.filename_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        toolbar.addWidget(self.filename_label)
        toolbar.addAction(self.parameters_right_action)
        export_button = QPushButton("导出")
        export_button.setObjectName("exportButton")
        export_button.setToolTip("另存为…")
        export_button.clicked.connect(self.save_as_action.trigger)
        self.save_as_action.changed.connect(
            lambda: export_button.setEnabled(self.save_as_action.isEnabled())
        )
        toolbar.addAction(self.export_footer_action)
        toolbar.addWidget(export_button)
        self.addToolBar(toolbar)

    def _create_canvas_bar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("canvasBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(14, 2, 14, 2)
        for action in (self.fit_action, self.zoom_out_action, self.zoom_in_action):
            button = QToolButton()
            button.setDefaultAction(action)
            layout.addWidget(button)
        layout.addStretch(1)
        self.compare_button = QPushButton("按住看原图")
        self.compare_button.setObjectName("compareButton")
        self.compare_button.setEnabled(False)
        self.compare_button.pressed.connect(self._show_source_image)
        self.compare_button.released.connect(self._restore_current_preview)
        layout.addWidget(self.compare_button)
        return bar

    def _create_tool_navigation(self) -> QWidget:
        panel = QWidget()
        panel.setObjectName("toolNavigation")
        layout = QHBoxLayout(panel)
        layout.setContentsMargins(14, 5, 14, 7)
        layout.setSpacing(8)
        layout.addStretch(1)
        self.tool_group = QButtonGroup(panel)
        for label, page in (
            ("构图", "geometry"),
            ("光线", "adjust"),
            ("颜色", "color"),
            ("细节", "detail"),
            ("高级", "advanced"),
            ("文字", "text"),
        ):
            button = QPushButton(label)
            button.setObjectName("toolCategory")
            button.setCheckable(True)
            button.setEnabled(False)
            button.clicked.connect(
                lambda checked, page=page, label=label: self._show_work_panel(page, label)
            )
            self.tool_group.addButton(button)
            self.tool_buttons[label] = button
            layout.addWidget(button)

        inspector_button = QToolButton()
        inspector_button.setDefaultAction(self.inspector_action)
        layout.addWidget(inspector_button)
        layout.addStretch(1)
        return panel

    def _create_inspector(self) -> None:
        self.work_dock = QDockWidget("历史与直方图", self)
        self.work_dock.setObjectName("workspaceInspector")
        self.work_dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.work_dock.setMinimumWidth(230)
        self.inspector_tabs = QTabWidget(self.work_dock)
        self.inspector_tabs.setObjectName("inspectorTabs")
        parameter_page = QWidget()
        self.sidebar_layout = QVBoxLayout(parameter_page)
        self.sidebar_layout.setContentsMargins(0, 0, 0, 0)
        self.inspector_tabs.addTab(parameter_page, "参数")
        self.inspector_tabs.setTabVisible(0, False)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.addWidget(QLabel("RGB 直方图"))
        self.histogram = HistogramWidget()
        layout.addWidget(self.histogram)
        layout.addWidget(QLabel("编辑历史"))
        self.history_view = QUndoView(self.undo_stack)
        self.history_view.setObjectName("historyList")
        self.history_view.setEmptyLabel("原始图片")
        layout.addWidget(self.history_view, 1)
        self.inspector_tabs.addTab(container, "历史与直方图")
        self.work_dock.setWidget(self.inspector_tabs)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.work_dock)
        self.view_menu.addSeparator()
        self.view_menu.addAction(self.inspector_action)
        self.view_menu.addAction(self.parameters_right_action)
        self.work_dock.visibilityChanged.connect(self._inspector_visibility_changed)
        self.work_dock.hide()

    def _create_workspace(self) -> None:
        self.workspace = QSplitter(Qt.Orientation.Vertical)
        self.workspace.setObjectName("workspaceSplitter")
        self.workspace.setChildrenCollapsible(False)
        self.workspace.setHandleWidth(11)

        canvas = QWidget()
        canvas_layout = QVBoxLayout(canvas)
        canvas_layout.setContentsMargins(0, 0, 0, 0)
        canvas_layout.setSpacing(0)
        stage = QWidget()
        stage.setObjectName("workspaceCanvas")
        stage_layout = QVBoxLayout(stage)
        stage_layout.setContentsMargins(20, 12, 20, 12)
        stage_layout.addWidget(self.image_view)
        canvas_layout.addWidget(stage, 1)
        canvas_layout.addWidget(self._create_canvas_bar())

        tools = QWidget()
        tools.setObjectName("workspaceTools")
        self.bottom_tools_layout = QVBoxLayout(tools)
        self.bottom_tools_layout.setContentsMargins(0, 0, 0, 0)
        self.bottom_tools_layout.setSpacing(0)
        self.work_stack = QStackedWidget()
        self._create_editor_panels()
        self.bottom_tools_layout.addWidget(self.work_stack, 1)
        self.bottom_tools_layout.addWidget(self._create_tool_navigation())
        self.work_stack.hide()

        self.workspace.addWidget(canvas)
        self.workspace.addWidget(tools)
        self.workspace.setStretchFactor(0, 1)
        self.workspace.setStretchFactor(1, 0)
        handle = self.workspace.handle(1)
        handle.setToolTip("上下拖动调整参数面板高度")
        grip_layout = QHBoxLayout(handle)
        grip_layout.setContentsMargins(0, 0, 0, 0)
        grip_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.parameter_grip = QFrame(handle)
        self.parameter_grip.setObjectName("parameterGrip")
        self.parameter_grip.setFixedSize(38, 3)
        self.parameter_grip.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        grip_layout.addWidget(self.parameter_grip)
        self.workspace.splitterMoved.connect(self._remember_tray_height)
        self.parameters_right_action.toggled.connect(self._place_parameters)
        self.setCentralWidget(self.workspace)

    def _remember_tray_height(self) -> None:
        if self.document.is_open and not self._parameters_in_sidebar:
            self._bottom_tray_height = self.workspace.sizes()[1]

    def _show_inspector_history(self) -> None:
        self.inspector_tabs.setCurrentIndex(1)
        if self._parameters_in_sidebar:
            self.work_dock.show()
        else:
            self.work_dock.setVisible(self.work_dock.isHidden())

    def _inspector_visibility_changed(self, visible: bool) -> None:
        if not visible and self.isVisible() and self.work_dock.isHidden() and self._parameters_in_sidebar:
            self._history_visible_when_below = False
            self.parameters_right_action.setChecked(False)

    def _place_parameters(self, on_right: bool) -> None:
        self._parameters_in_sidebar = on_right
        if on_right:
            self._history_visible_when_below = not self.work_dock.isHidden()
            self.sidebar_layout.addWidget(self.work_stack)
            self.inspector_tabs.setTabVisible(0, True)
            self.inspector_tabs.setCurrentIndex(0)
            self.work_dock.setWindowTitle("工作面板")
            self.work_dock.setMinimumWidth(340)
            self.work_dock.show()
            self.resizeDocks([self.work_dock], [self._sidebar_width], Qt.Orientation.Horizontal)
        else:
            if self.work_dock.width() >= 340:
                self._sidebar_width = self.work_dock.width()
            self.bottom_tools_layout.insertWidget(0, self.work_stack, 1)
            self.inspector_tabs.setTabVisible(0, False)
            self.work_dock.setWindowTitle("历史与直方图")
            self.work_dock.setMinimumWidth(230)
            self.work_dock.setVisible(self._history_visible_when_below)
        self.parameters_right_action.setText("参数位置：右侧" if on_right else "参数位置：下方")
        self._update_workspace_tray()

    def _update_workspace_tray(self) -> None:
        enabled = self.document.is_open and not self._parameters_in_sidebar
        self.work_stack.setVisible(self.document.is_open)
        self.workspace.handle(1).setEnabled(enabled)
        self.parameter_grip.setVisible(enabled)
        self._size_workspace_tray(self._bottom_tray_height if enabled else 0)

    def _create_editor_panels(self) -> None:

        self.adjustment_panel = AdjustmentPanel()
        self.adjustment_panel.preview_changed.connect(self._show_preview)
        self.adjustment_panel.apply_requested.connect(self._push_operation)
        self.adjustment_panel.cancel_requested.connect(self._discard_preview)

        self.color_panel = ColorPanel()
        self.color_panel.preview_changed.connect(self._show_preview)
        self.color_panel.apply_requested.connect(self._push_operation)
        self.color_panel.cancel_requested.connect(self._discard_preview)

        self.detail_panel = DetailPanel()
        self.detail_panel.preview_changed.connect(self._show_preview)
        self.detail_panel.apply_requested.connect(self._push_operation)
        self.detail_panel.cancel_requested.connect(self._discard_preview)

        self.text_panel = TextPanel()
        self.text_panel.preview_changed.connect(self._show_preview)
        self.text_panel.apply_requested.connect(self._apply_text)
        self.text_panel.cancel_requested.connect(self._discard_preview)
        self.text_panel.selection_changed.connect(self._select_text)

        self.advanced_panel = AdvancedPanel()
        self.advanced_panel.preview_changed.connect(self._preview_advanced_operation)
        self.advanced_panel.apply_requested.connect(self._push_operation)
        self.advanced_panel.cancel_requested.connect(self._discard_preview)
        self.advanced_panel.watermark_changed.connect(self._refresh_watermark_preview)
        self.advanced_panel.tabs.currentChanged.connect(self._on_advanced_tab_changed)
        self.advanced_panel.detect_requested.connect(self.detect_faces)
        self.advanced_panel.auto_beauty_requested.connect(self.preview_auto_beauty)
        self.advanced_panel.beauty_preview_requested.connect(self.preview_face_beauty)
        self.advanced_panel.beauty_apply_requested.connect(self.apply_face_beauty)

        self.geometry_panel = GeometryPanel()
        self.geometry_panel.rotate_requested.connect(self.rotate_image)
        self.geometry_panel.angle_requested.connect(self.rotate_free)
        self.geometry_panel.angle_preview_requested.connect(self.preview_rotation)
        self.geometry_panel.cancel_requested.connect(self._discard_preview)
        self.geometry_panel.crop_requested.connect(self.crop_image)

        self.panel_indexes = {}
        for name, panel in (
            ("adjust", self.adjustment_panel),
            ("color", self.color_panel),
            ("detail", self.detail_panel),
            ("text", self.text_panel),
            ("advanced", self.advanced_panel),
            ("geometry", self.geometry_panel),
        ):
            self.panel_indexes[name] = self.work_stack.addWidget(panel)
        for slider in self.work_stack.findChildren(QSlider):
            slider.sliderPressed.connect(self._preview_history.begin_gesture)
            slider.sliderReleased.connect(self._preview_history.end_gesture)

        curve_editor = self.adjustment_panel.curve_editor
        curve_editor.gesture_started.connect(self._preview_history.begin_gesture)
        curve_editor.gesture_finished.connect(self._preview_history.end_gesture)

    def _create_status_bar(self) -> None:
        status = QStatusBar(self)
        self.setStatusBar(status)
        self.file_status = ElidedLabel("尚未打开图片")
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
        was_open = self.document.is_open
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
        self.text_panel.set_text_entries(self.document.operations)
        self._reset_tool_panels()
        self._preview_history.reset()
        self._pending_preview = False
        self._active_preview = None
        self._overlay_placement = None
        self._export_footer = None
        self._detected_faces = []
        self._detected_landmarks = []
        self.image_view.set_image(pixels, reset_view=True)
        self.histogram.set_image(pixels)
        if not was_open:
            self.work_stack.setCurrentIndex(self.panel_indexes["adjust"])
            self.tool_buttons["光线"].setChecked(True)
            if self._parameters_in_sidebar:
                self.inspector_tabs.setCurrentIndex(0)
            self._update_workspace_tray()
        assert self.document.source_path is not None
        self.settings.setValue("files/lastDirectory", str(self.document.source_path.parent))
        self.file_status.setText(str(self.document.source_path))
        self.file_status.setToolTip(str(self.document.source_path))
        self._update_image_status(pixels)
        self.statusBar().showMessage("图片已打开", 2500)
        self._update_window_title()
        self._sync_actions()
        return True

    def configure_export_footer(self) -> None:
        if not self.document.is_open:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("生成底栏水印")
        layout = QVBoxLayout(dialog)
        fields = QFormLayout()
        title = QLineEdit(self._export_footer[0] if self._export_footer else "光影手记")
        title.setMaxLength(28)
        time_label, timestamp = footer_timestamp(self.document.source_path)
        fields.addRow("标题", title)
        fields.addRow(time_label, QLabel(timestamp))
        layout.addLayout(fields)
        preview = QLabel()
        preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(preview)
        pixels = self.document.render()

        def update_preview() -> None:
            image = add_export_footer(pixels, title.text(), timestamp, time_label)
            pixmap = QPixmap.fromImage(array_to_qimage(image))
            preview.setPixmap(pixmap.scaled(
                720, 460, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            ))

        title.editingFinished.connect(update_preview)
        update_preview()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        export = buttons.addButton("导出带水印照片", QDialogButtonBox.ButtonRole.AcceptRole)
        remove = buttons.addButton("移除底栏", QDialogButtonBox.ButtonRole.ResetRole)
        remove.setEnabled(self._export_footer is not None)
        buttons.rejected.connect(dialog.reject)
        export.clicked.connect(dialog.accept)
        remove.clicked.connect(lambda: dialog.done(2))
        layout.addWidget(buttons)
        result = dialog.exec()
        if result == QDialog.DialogCode.Accepted:
            self._export_footer = (title.text(), timestamp, time_label)
            self.save_image_as()
        elif result == 2:
            self._export_footer = None
            self.statusBar().showMessage("已移除导出底栏水印", 3000)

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
            saved_path = self.document.save(
                output, footer=self._export_footer
            )
        except (OSError, ValueError) as exc:
            LOGGER.warning("Could not save image %s: %s", output, exc)
            QMessageBox.warning(self, "无法保存图片", str(exc))
            return False
        self.undo_stack.setClean()
        self.file_status.setText(f"已导出：{saved_path}")
        self.file_status.setToolTip(str(saved_path))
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
        self.text_panel.set_text_entries(self.document.operations)
        self._reset_tool_panels()
        self._preview_history.reset()
        self._pending_preview = False
        self._active_preview = None
        self._overlay_placement = None
        self._export_footer = None
        self._detected_faces = []
        self._detected_landmarks = []
        self._update_workspace_tray()
        self.tool_group.setExclusive(False)
        if checked := self.tool_group.checkedButton():
            checked.setChecked(False)
        self.tool_group.setExclusive(True)
        self.file_status.setText("尚未打开图片")
        self.file_status.setToolTip("")
        self.image_status.setText("— × —  |  —")
        self._update_window_title()
        self._sync_actions()
        return True

    def rotate_image(self, turns: int) -> None:
        if not self.document.is_open:
            return
        label = "向左旋转 90°" if turns == 1 else "向右旋转 90°"
        self._push_operation(EditOperation("rotate", label, {"turns": turns}))

    def restore_original(self) -> None:
        if not self.document.is_open:
            return
        if self.document.operations:
            self.undo_stack.push(RestoreOriginalCommand(self.document, self._on_pipeline_changed))
        else:
            self._reset_tool_panels()
            self._discard_preview()

    def _rotation_operation(self, angle: int) -> EditOperation:
        return EditOperation("rotate", f"旋转 {angle:+d}°", {"angle": angle})

    def rotate_free(self, angle: int) -> None:
        if self.document.is_open and angle:
            self._push_operation(self._rotation_operation(angle))

    def preview_rotation(self, angle: int) -> None:
        self._show_preview(self._rotation_operation(angle) if angle else None)

    def _render_rotation_preview(self, operation: EditOperation) -> None:
        if self._active_preview is None or self._active_preview.kind != "rotate":
            pixels = self.document.render()
            self.image_view.set_image(pixels)
            self.histogram.set_image(pixels)
            self._rotation_channels = 1 if pixels.ndim == 2 else pixels.shape[2]
        self._active_preview = operation
        self._overlay_placement = None
        width, height = self.image_view.preview_rotation(operation.params["angle"])
        self._update_image_dimensions(width, height, self._rotation_channels, preview=True)
        self._sync_actions()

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

    def preview_auto_beauty(self) -> None:
        if self._detected_faces:
            self._show_auto_beauty_preview()
        else:
            self.detect_faces(auto_beauty=True)

    def _show_auto_beauty_preview(self) -> None:
        base = self.document.render()
        params = auto_beauty_params(base, self._detected_faces)
        self.advanced_panel.load_preview_values("beauty", params)
        self.preview_face_beauty(params, base=base)

    def detect_faces(self, *, auto_beauty: bool = False) -> None:
        if not self.document.is_open:
            return
        pixels = self.document.render()
        started = perf_counter()
        self._start_image_task(
            "正在检测人脸…",
            lambda: FaceDetector().detect_with_eyes(pixels, include_mouth=True),
            lambda faces: self._finish_face_detection(faces, started, auto_beauty=auto_beauty),
            preview=auto_beauty,
        )

    def _finish_face_detection(
        self, faces: list[tuple[list[int], list[tuple[float, float]]]], started: float,
        *, auto_beauty: bool = False,
    ) -> None:
        boxes = [box for box, _ in faces]
        self._detected_faces = boxes
        self._detected_landmarks = [points for _, points in faces]
        self.advanced_panel.set_face_count(len(boxes))
        if boxes and auto_beauty:
            self._show_auto_beauty_preview()
            return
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
            self._discard_preview()
            self.statusBar().showMessage(f"未检测到人脸，用时 {elapsed_ms:.0f} ms", 4000)

    def preview_face_beauty(self, params: dict[str, int], *, base=None) -> None:
        operation = self._beauty_operation(params)
        if operation is not None:
            if base is None:
                base = self.document.render()
            self._start_image_task(
                "正在预览人脸美颜…",
                lambda: apply_operation(base, operation),
                lambda result: self._display_async_preview(operation, result),
                preview=True,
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
        operation_params = {
            "boxes": [box.copy() for box in self._detected_faces],
            "eyes": [points[:2] for points in self._detected_landmarks],
            "mouths": [points[2:] for points in self._detected_landmarks],
            **params,
        }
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
            preview=True,
        )

    def _display_async_preview(self, operation: EditOperation, pixels) -> None:
        self._preview_history.record(operation)
        self._active_preview = operation
        self._overlay_placement = None
        self.image_view.set_image(pixels)
        self.histogram.set_image(pixels)
        self._update_image_status(pixels, preview=True)
        self._sync_actions()

    def _start_image_task(self, label: str, function, success_callback, *, preview: bool = False) -> None:
        self._task_token += 1
        token = self._task_token
        self.work_stack.setEnabled(False)
        self._pending_preview = preview
        self._sync_history_actions()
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
        self._pending_preview = False
        self.work_stack.setEnabled(True)
        self.statusBar().showMessage("处理完成", 2000)
        success_callback(result)
        self._sync_history_actions()

    def _fail_image_task(self, token: int, message: str) -> None:
        self._active_tasks.pop(token, None)
        if token != self._task_token:
            return
        self._pending_preview = False
        self.work_stack.setEnabled(True)
        self._sync_history_actions()
        LOGGER.warning("Background image task failed: %s", message)
        self.advanced_panel.set_face_error(message)
        QMessageBox.warning(self, "处理失败", message)

    def _push_operation(self, operation: EditOperation) -> None:
        command = AddOperationCommand(self.document, operation, self._on_pipeline_changed)
        self.undo_stack.push(command)

    def _focus_curve_editor(self) -> None:
        if not self.document.is_open:
            return
        if self.work_stack.currentIndex() != self.panel_indexes["adjust"]:
            self._show_work_panel("adjust", "光线")
        if self._parameters_in_sidebar:
            self.inspector_tabs.setCurrentIndex(0)
        self.adjustment_panel.show_curve()
        if not self._parameters_in_sidebar and self.workspace.sizes()[1] < 335:
            self._size_workspace_tray(335)
        curve_editor = self.adjustment_panel.curve_editor
        self.adjustment_panel.scroll.ensureWidgetVisible(curve_editor)
        curve_editor.setFocus()

    def _size_workspace_tray(self, preferred_height: int) -> None:
        height = self.workspace.height()
        tray_height = min(preferred_height, max(0, height - 160))
        self.workspace.setSizes([height - tray_height, tray_height])

    def _discard_preview(self) -> None:
        self._task_token += 1
        self._pending_preview = False
        self.work_stack.setEnabled(True)
        self._preview_history.reset()
        self._show_preview(None, record=False)

    def _restore_preview_step(self, offset: int) -> None:
        previous = self._active_preview
        operation = self._preview_history.step(offset)
        kind = (operation or previous).kind
        params = operation.params if operation is not None else {}
        if kind == "adjust":
            self.adjustment_panel.load_values(params)
        elif kind == "color":
            self.color_panel.load_values(params)
        elif kind == "detail":
            self.detail_panel.load_values(params)
        elif kind == "text":
            self.text_panel.load_values(params)
        elif kind == "rotate":
            self.geometry_panel.load_values(params.get("angle", 0))
        else:
            self.advanced_panel.load_preview_values(kind, params)
        self._show_preview(operation, record=False)

    def undo_edit(self) -> None:
        if self._pending_preview:
            self._task_token += 1
            self._pending_preview = False
            self.work_stack.setEnabled(True)
            self.statusBar().showMessage("已取消本次预览", 2000)
            self._sync_history_actions()
        elif self._preview_history.can_undo:
            self._restore_preview_step(-1)
        else:
            self.undo_stack.undo()

    def redo_edit(self) -> None:
        if self._preview_history.can_redo:
            self._restore_preview_step(1)
        else:
            self.undo_stack.redo()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if (
            event.type() == QEvent.Type.Wheel
            and isinstance(watched, QWidget)
            and watched.window() is self
            and self.work_stack.isAncestorOf(watched)
        ):
            panel = self.work_stack.currentWidget()
            if panel is self.advanced_panel:
                panel = self.advanced_panel.tabs.currentWidget()
            panel.scroll.wheelEvent(event)
            return True
        # Focused line edits and spin boxes otherwise consume the image shortcuts.
        if (
            event.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress)
            and isinstance(watched, QWidget)
            and watched.window() is self
        ):
            for key, action in (
                (QKeySequence.StandardKey.Undo, self.undo_action),
                (QKeySequence.StandardKey.Redo, self.redo_action),
            ):
                if action.isEnabled() and event.matches(key):
                    event.accept()
                    if event.type() == QEvent.Type.KeyPress:
                        action.trigger()
                    return True
        return super().eventFilter(watched, event)

    def _select_text(self, index: int | None) -> None:
        if index is None:
            self.text_panel.reset_values(emit=False)
            self._discard_preview()
            self.text_panel.text_input.setFocus()
        else:
            operation = self.document.operations[index]
            self.text_panel.load_values(operation.params)
            self._preview_history.reset(operation)
            self._show_preview(operation, record=False)

    def _apply_text(self, operation: EditOperation) -> None:
        index = self.text_panel.selected_index
        if index is None:
            self._push_operation(operation)
        elif self.document.operations[index] == operation:
            self.text_panel.reset_values(emit=False)
            self._discard_preview()
        else:
            command = ReplaceOperationCommand(self.document, index, operation, self._on_pipeline_changed)
            self.undo_stack.push(command)
        self.text_panel.text_input.setFocus()

    def _refresh_watermark_preview(self) -> None:
        if self._active_preview is not None and self._active_preview.kind == "watermark":
            self._show_preview(self.advanced_panel.watermark_operation())

    def _on_advanced_tab_changed(self) -> None:
        if self._active_preview is not None or self._pending_preview:
            self._discard_preview()

    def _move_overlay(self, dx: float, dy: float) -> None:
        if self._active_preview is None or self._overlay_placement is None:
            return
        x, y = self._overlay_placement.moved_position(dx, dy)
        if self._active_preview.kind == "text":
            self.text_panel.set_position(x, y)
        elif self._active_preview.kind == "watermark":
            self.advanced_panel.set_watermark_position(x, y)

    def _show_preview(self, operation: EditOperation | None, *, record: bool = True) -> None:
        if not self.document.is_open:
            return
        if record:
            self._preview_history.record(operation)
        if operation is not None and operation.kind == "rotate":
            self._render_rotation_preview(operation)
            return
        self._active_preview = operation
        self._overlay_placement = None
        replace_index = None
        if operation is not None and operation.kind == "text":
            replace_index = self.text_panel.selected_index
        pixels = self.document.render(preview=operation, replace_index=replace_index)
        self.image_view.set_image(pixels)
        if operation is not None and operation.kind in ("text", "watermark"):
            self._overlay_placement = locate_overlay(self.document, operation, replace_index)
            if self._overlay_placement is not None:
                self.image_view.set_overlay_outline(self._overlay_placement.bounds)
        self.histogram.set_image(pixels)
        self._update_image_status(pixels, preview=operation is not None)
        self._sync_actions()

    def _on_pipeline_changed(self) -> None:
        self._task_token += 1
        self._pending_preview = False
        self._preview_history.reset()
        self.work_stack.setEnabled(True)
        pixels = self.document.render()
        self._active_preview = None
        self._overlay_placement = None
        self.text_panel.set_text_entries(self.document.operations)
        self.text_panel.reset_values(emit=False)
        self.geometry_panel.reset_values(emit=False)
        self._detected_faces = []
        self._detected_landmarks = []
        self.advanced_panel.set_face_count(0)
        self.image_view.set_image(pixels)
        self.histogram.set_image(pixels)
        self._update_image_status(pixels)
        self._update_window_title()
        self._sync_actions()

    def _show_work_panel(self, panel: str, selected_tool: str) -> None:
        self._reset_tool_panels()
        self._discard_preview()
        self.work_stack.setCurrentIndex(self.panel_indexes[panel])
        if self._parameters_in_sidebar:
            self.inspector_tabs.setCurrentIndex(0)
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
            self.geometry_panel,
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
            operation = self._active_preview
            self._active_preview = None
            self._show_preview(operation, record=False)
            self.statusBar().clearMessage()

    def _update_image_status(self, pixels, preview: bool = False) -> None:
        height, width = pixels.shape[:2]
        channels = 1 if pixels.ndim == 2 else pixels.shape[2]
        self._update_image_dimensions(width, height, channels, preview)

    def _update_image_dimensions(
        self, width: int, height: int, channels: int, preview: bool = False
    ) -> None:
        channel_text = {1: "灰度", 3: "RGB", 4: "RGBA"}.get(channels, f"{channels} 通道")
        suffix = "  |  预览" if preview else ""
        self.image_status.setText(f"{width} × {height}  |  {channel_text}{suffix}")

    def _sync_actions(self) -> None:
        enabled = self.document.is_open
        for action in (
            self.save_as_action,
            self.export_footer_action,
            self.close_action,
            self.fit_action,
            self.curves_action,
            self.zoom_in_action,
            self.zoom_out_action,
        ):
            action.setEnabled(enabled)
        for button in self.tool_buttons.values():
            button.setEnabled(enabled)
        self.compare_button.setEnabled(enabled)
        self.restore_original_action.setEnabled(
            enabled and bool(self.document.operations or self._active_preview is not None)
        )
        self._sync_history_actions()

    def _sync_history_actions(self) -> None:
        self.undo_action.setEnabled(
            self._pending_preview or self._preview_history.can_undo or self.undo_stack.canUndo()
        )
        self.redo_action.setEnabled(
            not self._pending_preview and (self._preview_history.can_redo or self.undo_stack.canRedo())
        )

    def _update_window_title(self) -> None:
        if not self.document.is_open or self.document.source_path is None:
            self.setWindowTitle(APP_NAME)
            self.filename_label.clear()
            self.filename_label.setToolTip("")
            return
        dirty = " *" if not self.undo_stack.isClean() else ""
        filename = self.document.source_path.name + dirty
        self.filename_label.setText(filename)
        self.filename_label.setToolTip(str(self.document.source_path))
        self.setWindowTitle(f"{filename} — {APP_NAME}")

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
            f"关于{APP_NAME}",
            f"{APP_NAME} {__version__}\n\n数字信号与图像处理课程实践项目。",
        )

    def _restore_window_state(self) -> None:
        geometry = self.settings.value("window/bottomToolsGeometry")
        state = self.settings.value("window/bottomToolsState")
        if geometry:
            self.restoreGeometry(geometry)
        if state:
            self.restoreState(state)
        self.parameters_right_action.setChecked(
            self.settings.value("window/parametersOnRight", False, type=bool)
        )

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if not self._confirm_discard_changes():
            event.ignore()
            return
        self.settings.setValue("window/bottomToolsGeometry", self.saveGeometry())
        self.settings.setValue("window/bottomToolsState", self.saveState())
        self.settings.setValue("window/parametersOnRight", self._parameters_in_sidebar)
        self.settings.setValue("window/parameterTrayHeight", self._bottom_tray_height)
        if self._parameters_in_sidebar:
            self._sidebar_width = self.work_dock.width()
        self.settings.setValue("window/parameterSidebarWidth", self._sidebar_width)
        event.accept()
