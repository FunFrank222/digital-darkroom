"""Compact RGB/luminance histogram display."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from photo_editor.ui.styles import CANVAS_COLOR, PLOT_BORDER


class HistogramWidget(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._histograms: list[tuple[np.ndarray, QColor]] = []
        self.setMinimumHeight(125)
        self.setMaximumHeight(150)

    def clear(self) -> None:
        self._histograms.clear()
        self.update()

    def set_image(self, pixels: np.ndarray) -> None:
        height, width = pixels.shape[:2]
        stride = max(1, int(np.sqrt(height * width / 500_000)))
        sample = pixels[::stride, ::stride]
        if sample.ndim == 2:
            channels = ((sample, QColor("#c7d0d6")),)
        else:
            channels = (
                (sample[:, :, 0], QColor(231, 91, 91, 190)),
                (sample[:, :, 1], QColor(84, 201, 139, 190)),
                (sample[:, :, 2], QColor(88, 151, 231, 190)),
            )
        self._histograms = []
        for channel, color in channels:
            histogram = np.bincount(channel.ravel(), minlength=256).astype(np.float32)
            cap = np.percentile(histogram, 98)
            histogram = np.clip(histogram / max(1.0, cap), 0.0, 1.0)
            self._histograms.append((histogram, color))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(8, 8, -8, -8)
        painter.fillRect(rect, QColor(CANVAS_COLOR))
        painter.setPen(QPen(QColor(PLOT_BORDER), 1))
        painter.drawRect(rect)
        if not self._histograms:
            return
        for histogram, color in self._histograms:
            path = QPainterPath()
            for index, value in enumerate(histogram):
                x = rect.left() + index / 255.0 * rect.width()
                y = rect.bottom() - float(value) * rect.height()
                if index == 0:
                    path.moveTo(QPointF(x, y))
                else:
                    path.lineTo(QPointF(x, y))
            painter.setPen(QPen(color, 1.2))
            painter.drawPath(path)

