"""Interactive crop selection dialog."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from photo_editor.ui.styles import ACCENT_COLOR

from photo_editor.ui.image_view import array_to_qimage


class CropCanvas(QWidget):
    def __init__(self, pixels: np.ndarray, parent=None) -> None:
        super().__init__(parent)
        self.pixels = pixels
        self.pixmap = QPixmap.fromImage(array_to_qimage(pixels))
        self.image_rect = QRect()
        self.selection = QRect()
        self.drag_origin: QPoint | None = None
        self.setMinimumSize(720, 480)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def _calculate_image_rect(self) -> QRect:
        bounds = self.rect().adjusted(24, 24, -24, -24)
        scaled = self.pixmap.size().scaled(bounds.size(), Qt.AspectRatioMode.KeepAspectRatio)
        left = bounds.left() + (bounds.width() - scaled.width()) // 2
        top = bounds.top() + (bounds.height() - scaled.height()) // 2
        return QRect(left, top, scaled.width(), scaled.height())

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#0e1317"))
        self.image_rect = self._calculate_image_rect()
        painter.drawPixmap(self.image_rect, self.pixmap)

        if not self.selection.isEmpty():
            selection = self.selection.intersected(self.image_rect)
            shade = QColor(4, 8, 11, 150)
            painter.fillRect(QRect(self.image_rect.left(), self.image_rect.top(), self.image_rect.width(), selection.top() - self.image_rect.top()), shade)
            painter.fillRect(QRect(self.image_rect.left(), selection.bottom(), self.image_rect.width(), self.image_rect.bottom() - selection.bottom()), shade)
            painter.fillRect(QRect(self.image_rect.left(), selection.top(), selection.left() - self.image_rect.left(), selection.height()), shade)
            painter.fillRect(QRect(selection.right(), selection.top(), self.image_rect.right() - selection.right(), selection.height()), shade)
            painter.setPen(QPen(QColor(ACCENT_COLOR), 2))
            painter.drawRect(selection)

            painter.setPen(QPen(QColor(255, 255, 255, 150), 1, Qt.PenStyle.DashLine))
            for fraction in (1 / 3, 2 / 3):
                x = selection.left() + round(selection.width() * fraction)
                y = selection.top() + round(selection.height() * fraction)
                painter.drawLine(x, selection.top(), x, selection.bottom())
                painter.drawLine(selection.left(), y, selection.right(), y)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.image_rect.contains(event.position().toPoint()):
            self.drag_origin = event.position().toPoint()
            self.selection = QRect(self.drag_origin, self.drag_origin)
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self.drag_origin is not None:
            point = event.position().toPoint()
            point.setX(max(self.image_rect.left(), min(point.x(), self.image_rect.right())))
            point.setY(max(self.image_rect.top(), min(point.y(), self.image_rect.bottom())))
            self.selection = QRect(self.drag_origin, point).normalized().intersected(self.image_rect)
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_origin = None

    def image_selection(self) -> tuple[int, int, int, int]:
        selection = self.selection.intersected(self.image_rect)
        if selection.width() < 3 or selection.height() < 3:
            return 0, 0, self.pixels.shape[1], self.pixels.shape[0]
        scale_x = self.pixels.shape[1] / self.image_rect.width()
        scale_y = self.pixels.shape[0] / self.image_rect.height()
        x = round((selection.left() - self.image_rect.left()) * scale_x)
        y = round((selection.top() - self.image_rect.top()) * scale_y)
        width = round(selection.width() * scale_x)
        height = round(selection.height() * scale_y)
        return x, y, max(1, width), max(1, height)


class CropDialog(QDialog):
    def __init__(self, pixels: np.ndarray, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("裁剪图片")
        self.resize(920, 650)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        hint = QLabel("在图片上拖出裁剪区域；未选择区域时将保留整张图片。")
        hint.setObjectName("panelHint")
        layout.addWidget(hint)
        self.canvas = CropCanvas(pixels)
        layout.addWidget(self.canvas, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("应用裁剪")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selection(self) -> tuple[int, int, int, int]:
        return self.canvas.image_selection()

