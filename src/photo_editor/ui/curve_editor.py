"""Small interactive master-curve editor."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from photo_editor.ui.styles import ACCENT_COLOR, CANVAS_COLOR, PLOT_BORDER


class CurveEditor(QWidget):
    points_changed = Signal()
    gesture_started = Signal()
    gesture_finished = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._points: list[list[int]] = [[0, 0], [255, 255]]
        self._selected_index: int | None = None
        self.setMinimumHeight(170)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def points(self) -> list[list[int]]:
        return [point.copy() for point in self._points]

    def reset_curve(self, emit: bool = True) -> None:
        self.set_points([[0, 0], [255, 255]])
        if emit:
            self.points_changed.emit()

    def set_points(self, points: list[list[int]]) -> None:
        self._points = [point.copy() for point in points]
        self._selected_index = None
        self.update()

    def _plot_rect(self):
        return self.rect().adjusted(8, 8, -8, -8)

    def _to_widget(self, point: list[int]) -> QPointF:
        rect = self._plot_rect()
        return QPointF(
            rect.left() + point[0] / 255.0 * rect.width(),
            rect.bottom() - point[1] / 255.0 * rect.height(),
        )

    def _from_widget(self, position: QPointF) -> list[int]:
        rect = self._plot_rect()
        x = round((position.x() - rect.left()) / max(1, rect.width()) * 255)
        y = round((rect.bottom() - position.y()) / max(1, rect.height()) * 255)
        return [max(0, min(255, x)), max(0, min(255, y))]

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self._plot_rect()
        painter.fillRect(rect, QColor(CANVAS_COLOR))
        painter.setPen(QPen(QColor(PLOT_BORDER), 1))
        for fraction in (0.25, 0.5, 0.75):
            x = rect.left() + round(rect.width() * fraction)
            y = rect.top() + round(rect.height() * fraction)
            painter.drawLine(x, rect.top(), x, rect.bottom())
            painter.drawLine(rect.left(), y, rect.right(), y)

        painter.setPen(QPen(QColor("#52606a"), 1, Qt.PenStyle.DashLine))
        painter.drawLine(rect.bottomLeft(), rect.topRight())

        path = QPainterPath(self._to_widget(self._points[0]))
        for point in self._points[1:]:
            path.lineTo(self._to_widget(point))
        painter.setPen(QPen(QColor(ACCENT_COLOR), 2))
        painter.drawPath(path)

        for index, point in enumerate(self._points):
            center = self._to_widget(point)
            painter.setBrush(QColor(ACCENT_COLOR) if index == self._selected_index else QColor("#f5f5f8"))
            painter.setPen(QPen(QColor("#1c242a"), 2))
            painter.drawEllipse(center, 5, 5)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self.gesture_started.emit()
        position = event.position()
        distances = [
            (self._to_widget(point) - position).manhattanLength() for point in self._points
        ]
        nearest = min(range(len(distances)), key=distances.__getitem__)
        if distances[nearest] <= 14:
            self._selected_index = nearest
        elif len(self._points) < 10 and self._plot_rect().contains(position.toPoint()):
            point = self._from_widget(position)
            if all(existing[0] != point[0] for existing in self._points):
                self._points.append(point)
                self._points.sort(key=lambda point: point[0])
                self._selected_index = self._points.index(point)
                self.points_changed.emit()
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._selected_index is None:
            return
        point = self._from_widget(event.position())
        index = self._selected_index
        if index == 0:
            point[0] = 0
        elif index == len(self._points) - 1:
            point[0] = 255
        else:
            point[0] = max(self._points[index - 1][0] + 1, point[0])
            point[0] = min(self._points[index + 1][0] - 1, point[0])
        self._points[index] = point
        self.update()
        self.points_changed.emit()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._selected_index = None
            self.gesture_finished.emit()
            self.update()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton or len(self._points) <= 2:
            return
        distances = [
            (self._to_widget(point) - event.position()).manhattanLength()
            for point in self._points
        ]
        nearest = min(range(len(distances)), key=distances.__getitem__)
        if 0 < nearest < len(self._points) - 1 and distances[nearest] <= 14:
            self._points.pop(nearest)
            self._selected_index = None
            self.points_changed.emit()
            self.update()

