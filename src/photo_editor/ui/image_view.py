"""Zoomable and pannable image canvas."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QGraphicsPixmapItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
)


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

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._pixmap_item: QGraphicsPixmapItem | None = None
        self._has_image = False
        self._fit_mode = True

        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setBackgroundBrush(QColor("#11161b"))
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._show_empty_state()

    @property
    def has_image(self) -> bool:
        return self._has_image

    def _show_empty_state(self) -> None:
        self._scene.clear()
        self._scene.setSceneRect(0, 0, 1200, 720)

        frame = QGraphicsRectItem(300, 150, 600, 360)
        pen = QPen(QColor("#d7a64a"), 2, Qt.PenStyle.DashLine)
        pen.setDashPattern([8, 8])
        frame.setPen(pen)
        self._scene.addItem(frame)

        title = QGraphicsTextItem("把照片带进暗房")
        title.setDefaultTextColor(QColor("#eef2f4"))
        title.setFont(QFont("Microsoft YaHei UI", 26, QFont.Weight.DemiBold))
        title.setPos(465, 270)
        self._scene.addItem(title)

        hint = QGraphicsTextItem("点击“打开图片”，或将图片拖到窗口中")
        hint.setDefaultTextColor(QColor("#8d9aa5"))
        hint.setFont(QFont("Microsoft YaHei UI", 11))
        hint.setPos(455, 330)
        self._scene.addItem(hint)

        formats = QGraphicsTextItem("JPG  ·  PNG  ·  BMP  ·  TIFF  ·  WEBP")
        formats.setDefaultTextColor(QColor("#66737d"))
        formats.setFont(QFont("Cascadia Mono", 9))
        formats.setPos(475, 390)
        self._scene.addItem(formats)
        self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def set_image(self, pixels: np.ndarray) -> None:
        image = array_to_qimage(pixels)
        pixmap = QPixmap.fromImage(image)
        self._scene.clear()
        self._pixmap_item = self._scene.addPixmap(pixmap)
        self._scene.setSceneRect(self._pixmap_item.boundingRect())
        self._has_image = True
        self._fit_mode = True
        self.fit_image()

    def clear_image(self) -> None:
        self._pixmap_item = None
        self._has_image = False
        self._fit_mode = True
        self.resetTransform()
        self._show_empty_state()
        self.zoom_changed.emit(100)

    def fit_image(self) -> None:
        if not self._has_image or self._pixmap_item is None:
            return
        self.resetTransform()
        self.fitInView(self._pixmap_item, Qt.AspectRatioMode.KeepAspectRatio)
        self._fit_mode = True
        self._emit_zoom()

    def actual_size(self) -> None:
        if not self._has_image:
            return
        self.resetTransform()
        self._fit_mode = False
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

    def _emit_zoom(self) -> None:
        self.zoom_changed.emit(round(self.transform().m11() * 100))
