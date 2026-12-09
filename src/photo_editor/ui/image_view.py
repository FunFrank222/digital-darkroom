"""Zoomable and pannable image canvas."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap, QTransform
from PySide6.QtWidgets import (
    QGraphicsPixmapItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
    QPushButton,
)

from photo_editor.operations.basic import free_rotation_transform
from photo_editor.ui.overlay_geometry import affine_to_qtransform
from photo_editor.ui.styles import ACCENT_COLOR, CANVAS_COLOR, MUTED_TEXT


def array_to_qimage(pixels: np.ndarray) -> QImage:
    """Create a detached QImage from a uint8 gray/RGB/RGBA array."""

    contiguous = np.ascontiguousarray(pixels)
    height, width = contiguous.shape[:2]

    if contiguous.ndim == 2:
        image_format = QImage.Format.Format_Grayscale8
        bytes_per_line = width
    elif contiguous.shape[2] == 3:
        image_format = QImage.Format.Format_RGB888
        bytes_per_line = width * 3
    elif contiguous.shape[2] == 4:
        image_format = QImage.Format.Format_RGBA8888
        bytes_per_line = width * 4
    else:
        raise ValueError("只支持灰度、RGB 或 RGBA 图像。")

    return QImage(
        contiguous.data,
        width,
        height,
        bytes_per_line,
        image_format,
    ).copy()


class ImageView(QGraphicsView):
    zoom_changed = Signal(int)
    open_requested = Signal()
    overlay_moved = Signal(float, float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._pixmap_item: QGraphicsPixmapItem | None = None
        self._rotation_background: QGraphicsRectItem | None = None
        self._overlay_outline: QGraphicsRectItem | None = None
        self._drag_start: QPointF | None = None
        self._has_image = False
        self._fit_mode = True

        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setBackgroundBrush(QColor(CANVAS_COLOR))
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._open_button = QPushButton("打开图片…", self.viewport())
        self._open_button.setObjectName("primaryButton")
        self._open_button.setFixedSize(140, 36)
        self._open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_button.clicked.connect(self.open_requested)
        self._show_empty_state()

    @property
    def has_image(self) -> bool:
        return self._has_image

    def _show_empty_state(self) -> None:
        self._scene.clear()
        self._scene.setSceneRect(0, 0, 1200, 720)

        frame = QGraphicsRectItem(300, 150, 600, 360)
        pen = QPen(QColor(ACCENT_COLOR), 2, Qt.PenStyle.DashLine)
        pen.setDashPattern([8, 8])
        frame.setPen(pen)
        self._scene.addItem(frame)

        title = QGraphicsTextItem("把照片带进暗房")
        title.setDefaultTextColor(QColor("#eef2f4"))
        title.setFont(QFont("Microsoft YaHei UI", 26, QFont.Weight.DemiBold))
        title.setPos(600 - title.boundingRect().width() / 2, 235)
        self._scene.addItem(title)

        hint = QGraphicsTextItem("拖入照片也可以")
        hint.setDefaultTextColor(QColor(MUTED_TEXT))
        hint.setFont(QFont("Microsoft YaHei UI", 11))
        hint.setPos(600 - hint.boundingRect().width() / 2, 420)
        self._scene.addItem(hint)

        formats = QGraphicsTextItem("JPG  ·  PNG  ·  BMP  ·  TIFF  ·  WEBP")
        formats.setDefaultTextColor(QColor(MUTED_TEXT))
        formats.setFont(QFont("Cascadia Mono", 9))
        formats.setPos(600 - formats.boundingRect().width() / 2, 464)
        self._scene.addItem(formats)
        self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        self._position_open_button()
        self._open_button.show()

    def _position_open_button(self) -> None:
        center = self.mapFromScene(QPointF(600, 350))
        self._open_button.move(
            center.x() - self._open_button.width() // 2,
            center.y() - self._open_button.height() // 2,
        )

    def set_image(self, pixels: np.ndarray, *, reset_view: bool = False) -> None:
        image = array_to_qimage(pixels)
        pixmap = QPixmap.fromImage(image)
        previous_rect = self._scene.sceneRect()
        if self._pixmap_item is None:
            self._scene.clear()
            self._pixmap_item = self._scene.addPixmap(pixmap)
            self._pixmap_item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
            self._rotation_background = self._scene.addRect(QRectF())
            self._rotation_background.setPen(QPen(Qt.PenStyle.NoPen))
            self._rotation_background.setBrush(QColor("black"))
            self._rotation_background.setZValue(-1)
            self._overlay_outline = self._scene.addRect(QRectF())
            pen = QPen(QColor(ACCENT_COLOR), 2, Qt.PenStyle.DashLine)
            pen.setCosmetic(True)
            self._overlay_outline.setPen(pen)
            self._overlay_outline.setZValue(2)
        else:
            self._pixmap_item.setPixmap(pixmap)
            self._pixmap_item.setTransform(QTransform())
        self._rotation_background.hide()
        self._open_button.hide()
        self.set_overlay_outline(None)
        rect = self._pixmap_item.boundingRect()
        self._scene.setSceneRect(rect)
        self._has_image = True
        if reset_view or (self._fit_mode and previous_rect != rect):
            self.fit_image()

    def preview_rotation(self, angle: float) -> tuple[int, int]:
        pixmap = self._pixmap_item.pixmap()
        matrix, (width, height) = free_rotation_transform(pixmap.width(), pixmap.height(), angle)
        self._pixmap_item.setTransform(affine_to_qtransform(matrix))
        bounds = QRectF(0, 0, width, height)
        self._rotation_background.setRect(bounds)
        self._rotation_background.setVisible(not pixmap.hasAlphaChannel())
        self._scene.setSceneRect(bounds)
        if self._fit_mode:
            self.fit_image()
        return width, height

    def set_overlay_outline(self, bounds: QRectF | None) -> None:
        if self._overlay_outline is not None:
            self._drag_start = None
            self._overlay_outline.setPos(0, 0)
            self._overlay_outline.setVisible(bounds is not None)
            if bounds is not None:
                self._overlay_outline.setRect(bounds)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._overlay_outline is not None:
            point = self.mapToScene(event.position().toPoint())
            if self._overlay_outline.isVisible() and self._overlay_outline.rect().contains(point):
                self._drag_start = point
                self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_start is not None:
            self._overlay_outline.setPos(self.mapToScene(event.position().toPoint()) - self._drag_start)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._drag_start is not None and event.button() == Qt.MouseButton.LeftButton:
            offset = self.mapToScene(event.position().toPoint()) - self._drag_start
            self._drag_start = None
            self._overlay_outline.setPos(0, 0)
            self.viewport().unsetCursor()
            if not offset.isNull():
                self.overlay_moved.emit(offset.x(), offset.y())
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def clear_image(self) -> None:
        self._pixmap_item = None
        self._rotation_background = None
        self._overlay_outline = None
        self._drag_start = None
        self._has_image = False
        self._fit_mode = True
        self.resetTransform()
        self._show_empty_state()
        self.zoom_changed.emit(100)

    def fit_image(self) -> None:
        if not self._has_image or self._pixmap_item is None:
            return
        self.resetTransform()
        self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        self._fit_mode = True
        self._emit_zoom()

    def zoom_by(self, factor: float) -> None:
        if not self._has_image:
            return
        current = self.transform().m11()
        target = current * factor
        if 0.05 <= target <= 20.0:
            self.scale(factor, factor)
            self._fit_mode = False
            self._emit_zoom()

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt API name
        if self._has_image and event.angleDelta().y():
            self.zoom_by(1.15 if event.angleDelta().y() > 0 else 1 / 1.15)
            event.accept()
            return
        super().wheelEvent(event)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        super().resizeEvent(event)
        if self._has_image and self._fit_mode:
            self.fit_image()
        elif not self._has_image:
            self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
            if hasattr(self, "_open_button"):
                self._position_open_button()

    def _emit_zoom(self) -> None:
        self.zoom_changed.emit(round(self.transform().m11() * 100))
