"""Layout and scrolling shared by the editor's parameter panels."""

from __future__ import annotations

from PySide6.QtCore import QAbstractAnimation, QEasingCurve, QPropertyAnimation, Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget


class ParameterScrollArea(QScrollArea):
    """Follow pixel-based touchpad input and ease discrete wheel movement."""

    def __init__(self) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        bar = self.verticalScrollBar()
        self._scroll = QPropertyAnimation(bar, b"value", self)
        self._scroll.setDuration(125)
        self._scroll.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._wheel_remainder = 0.0
        bar.sliderPressed.connect(self._scroll.stop)
        bar.rangeChanged.connect(self._scroll.stop)

    def wheelEvent(self, event) -> None:  # noqa: N802
        bar = self.verticalScrollBar()
        pixels = event.pixelDelta().y()
        if pixels:
            self._scroll.stop()
            self._wheel_remainder = 0.0
            bar.setValue(bar.value() - pixels)
        elif angle := event.angleDelta().y():
            end = (
                self._scroll.endValue()
                if self._scroll.state() == QAbstractAnimation.State.Running
                else bar.value()
            )
            step = min(72, max(24, bar.pageStep() // 3))
            movement = self._wheel_remainder - angle * step / 120
            whole_pixels = round(movement)
            self._wheel_remainder = movement - whole_pixels
            if whole_pixels:
                target = max(bar.minimum(), min(bar.maximum(), end + whole_pixels))
                self._scroll.stop()
                if target != bar.value():
                    self._scroll.setStartValue(bar.value())
                    self._scroll.setEndValue(target)
                    self._scroll.start()
        event.accept()


class EditorPanel(QWidget):
    """A scrolling form with actions that stay accessible below it."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.scroll = ParameterScrollArea()
        body = QWidget()
        body.setMaximumWidth(760)
        self.body = QVBoxLayout(body)
        self.body.setContentsMargins(14, 12, 14, 12)
        self.body.setSpacing(8)
        self.scroll.setWidget(body)
        layout.addWidget(self.scroll, 1)

        footer = QWidget()
        footer.setObjectName("panelFooter")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(0, 0, 0, 0)
        actions = QWidget()
        actions.setMaximumWidth(760)
        self.actions = QHBoxLayout(actions)
        self.actions.setContentsMargins(14, 5, 14, 6)
        self.actions.setSpacing(6)
        footer_layout.addStretch()
        footer_layout.addWidget(actions, 1)
        footer_layout.addStretch()
        layout.addWidget(footer)


class ParameterGrid(QWidget):
    """Show up to two columns of controls, fitting a single column in the dock."""

    def __init__(self) -> None:
        super().__init__()
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(18)
        self._grid.setVerticalSpacing(8)
        self._shown: list[QWidget] = []
        self._columns = 0

    def show_fields(self, fields: list[QWidget]) -> None:
        for field in self._shown:
            self._grid.removeWidget(field)
            if field not in fields:
                field.hide()
        self._shown = fields
        self._columns = 0
        self._arrange()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._arrange()

    def _arrange(self) -> None:
        columns = 2 if self.width() >= 590 and len(self._shown) > 1 else 1
        if columns == self._columns:
            return
        self._columns = columns
        self._grid.setColumnStretch(0, 1)
        self._grid.setColumnStretch(1, int(columns == 2))
        for index, field in enumerate(self._shown):
            self._grid.addWidget(field, index // columns, index % columns)
            field.show()
