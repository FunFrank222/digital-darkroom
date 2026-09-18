"""Main application window and first-stage interactions."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QAction, QCloseEvent, QDragEnterEvent, QDropEvent, QKeySequence
from PySide6.QtWidgets import (
    QDockWidget,
    QFileDialog,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStatusBar,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from photo_editor.core.image_document import ImageDocument, ImageLoadError
from photo_editor.ui.image_view import ImageView


LOGGER = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.document = ImageDocument()
        self.settings = QSettings()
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
        self._create_history_dock()
        self._create_status_bar()
        self._restore_window_state()
        self._sync_actions()

    def _create_actions(self) -> None:
        self.open_action = QAction("打开图片…", self)
        self.open_action.setShortcut(QKeySequence.StandardKey.Open)
        self.open_action.setStatusTip("打开一张待处理图片")
        self.open_action.triggered.connect(self.open_image_dialog)

        self.close_action = QAction("关闭图片", self)
        self.close_action.setShortcut(QKeySequence.StandardKey.Close)
        self.close_action.triggered.connect(self.close_image)

        self.exit_action = QAction("退出", self)
        self.exit_action.setShortcut(QKeySequence.StandardKey.Quit)
        self.exit_action.triggered.connect(self.close)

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
        file_menu.addAction(self.close_action)
        file_menu.addSeparator()
        file_menu.addAction(self.exit_action)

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
        toolbar.addSeparator()
        toolbar.addAction(self.fit_action)
        toolbar.addAction(self.actual_size_action)
        toolbar.addAction(self.zoom_out_action)
        toolbar.addAction(self.zoom_in_action)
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
            button.setEnabled(False)
            button.setToolTip("将在后续开发阶段启用")
            layout.addWidget(button)

        layout.addStretch(1)
        dock.setWidget(panel)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)

    def _create_history_dock(self) -> None:
        dock = QDockWidget("编辑历史", self)
        dock.setObjectName("historyDock")
        dock.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        dock.setMinimumWidth(230)
        history = QListWidget(dock)
        history.setObjectName("historyList")
        history.addItem("打开图片后，操作记录会显示在这里")
        history.item(0).setFlags(Qt.ItemFlag.NoItemFlags)
        dock.setWidget(history)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)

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
        start_dir = self.settings.value("files/lastDirectory", str(Path.home()))
        path, _ = QFileDialog.getOpenFileName(
            self,
            "打开图片",
            str(start_dir),
            "图片文件 (*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp);;所有文件 (*)",
        )
        if path:
            self.open_image(path)

    def open_image(self, path: str | Path) -> bool:
        try:
            pixels = self.document.open(path)
        except ImageLoadError as exc:
            LOGGER.warning("Could not open image %s: %s", path, exc)
            QMessageBox.warning(self, "无法打开图片", str(exc))
            return False

        self.image_view.set_image(pixels)
        assert self.document.source_path is not None
        self.settings.setValue("files/lastDirectory", str(self.document.source_path.parent))
        self.setWindowTitle(f"{self.document.source_path.name} — 数字暗房")
        self.file_status.setText(str(self.document.source_path))
        channel_text = {1: "灰度", 3: "RGB", 4: "RGBA"}.get(
            self.document.channels, f"{self.document.channels} 通道"
        )
        self.image_status.setText(
            f"{self.document.width} × {self.document.height}  |  {channel_text}"
        )
        self.statusBar().showMessage("图片已打开", 2500)
        self._sync_actions()
        return True

    def close_image(self) -> None:
        self.document.close()
        self.image_view.clear_image()
        self.setWindowTitle("数字暗房")
        self.file_status.setText("尚未打开图片")
        self.image_status.setText("— × —  |  —")
        self._sync_actions()

    def _sync_actions(self) -> None:
        enabled = self.document.is_open
        for action in (
            self.close_action,
            self.fit_action,
            self.actual_size_action,
            self.zoom_in_action,
            self.zoom_out_action,
        ):
            action.setEnabled(enabled)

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
            "数字暗房 0.1\n\n数字信号与图像处理课程实践项目。",
        )

    def _restore_window_state(self) -> None:
        geometry = self.settings.value("window/geometry")
        state = self.settings.value("window/state")
        if geometry:
            self.restoreGeometry(geometry)
        if state:
            self.restoreState(state)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        self.settings.setValue("window/geometry", self.saveGeometry())
        self.settings.setValue("window/state", self.saveState())
        super().closeEvent(event)

