"""Tone and color controls for the MVP."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QGridLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from photo_editor.operations.basic import EditOperation


class AdjustmentPanel(QWidget):
    preview_changed = Signal(object)
    apply_requested = Signal(object)
    cancel_requested = Signal()

    CONTROL_SPECS = (
        ("brightness", "亮度", -100, 100),
        ("exposure", "曝光", -30, 30),
        ("contrast", "对比度", -100, 100),
        ("saturation", "饱和度", -100, 100),
    )

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.sliders: dict[str, QSlider] = {}
        self.value_labels: dict[str, QLabel] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 16, 14, 16)
        layout.setSpacing(14)

        title = QLabel("基础调节")
        title.setObjectName("panelTitle")
        layout.addWidget(title)

        description = QLabel("拖动参数可实时预览；点击应用后才会写入编辑历史。")
        description.setObjectName("panelHint")
        description.setWordWrap(True)
        layout.addWidget(description)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(12)
        for row, (key, label_text, minimum, maximum) in enumerate(self.CONTROL_SPECS):
            label = QLabel(label_text)
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(minimum, maximum)
            slider.setValue(0)
            slider.setObjectName("adjustmentSlider")
            slider.valueChanged.connect(self._emit_preview)
            value = QLabel("0")
            value.setObjectName("parameterValue")
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            value.setMinimumWidth(45)
            self.sliders[key] = slider
            self.value_labels[key] = value
            grid.addWidget(label, row * 2, 0, 1, 2)
            grid.addWidget(slider, row * 2 + 1, 0)
            grid.addWidget(value, row * 2 + 1, 1)
        layout.addLayout(grid)

        reset_button = QPushButton("全部归零")
        reset_button.setObjectName("secondaryButton")
        reset_button.clicked.connect(self.reset_values)
        layout.addWidget(reset_button)
        layout.addStretch(1)

        actions = QGridLayout()
        cancel = QPushButton("取消")
        cancel.setObjectName("secondaryButton")
        cancel.clicked.connect(self._cancel)
        apply_button = QPushButton("应用调整")
        apply_button.setObjectName("primaryButton")
        apply_button.clicked.connect(self._apply)
        actions.addWidget(cancel, 0, 0)
        actions.addWidget(apply_button, 0, 1)
        layout.addLayout(actions)

    def current_operation(self) -> EditOperation:
        values = {key: slider.value() for key, slider in self.sliders.items()}
        parts: list[str] = []
        label_map = {
            "brightness": "亮度",
            "exposure": "曝光",
            "contrast": "对比度",
            "saturation": "饱和度",
        }
        for key, value in values.items():
            if value:
                display = f"{value / 10:+.1f} EV" if key == "exposure" else f"{value:+d}"
                parts.append(f"{label_map[key]} {display}")
        label = "调整 " + "，".join(parts) if parts else "调整（无变化）"
        return EditOperation("adjust", label, values)

    def reset_values(self, emit: bool = True) -> None:
        for slider in self.sliders.values():
            slider.blockSignals(True)
            slider.setValue(0)
            slider.blockSignals(False)
        self._refresh_labels()
        if emit:
            self.preview_changed.emit(None)

    def _refresh_labels(self) -> None:
        for key, slider in self.sliders.items():
            value = slider.value()
            text = f"{value / 10:+.1f}" if key == "exposure" else f"{value:+d}"
            self.value_labels[key].setText(text)

    def _emit_preview(self) -> None:
        self._refresh_labels()
        operation = self.current_operation()
        if all(value == 0 for value in operation.params.values()):
            self.preview_changed.emit(None)
        else:
            self.preview_changed.emit(operation)

    def _apply(self) -> None:
        operation = self.current_operation()
        if any(value != 0 for value in operation.params.values()):
            self.apply_requested.emit(operation)
        self.reset_values(emit=False)

    def _cancel(self) -> None:
        self.reset_values(emit=False)
        self.cancel_requested.emit()


class GeometryPanel(QWidget):
    rotate_requested = Signal(int)
    crop_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 16, 14, 16)
        layout.setSpacing(10)

        title = QLabel("构图工具")
        title.setObjectName("panelTitle")
        layout.addWidget(title)

        hint = QLabel("旋转会立即写入历史；裁剪通过画布拖框确认。")
        hint.setObjectName("panelHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        left = QPushButton("向左旋转 90°")
        left.clicked.connect(lambda: self.rotate_requested.emit(1))
        right = QPushButton("向右旋转 90°")
        right.clicked.connect(lambda: self.rotate_requested.emit(3))
        crop = QPushButton("进入裁剪…")
        crop.setObjectName("primaryButton")
        crop.clicked.connect(self.crop_requested)
        layout.addWidget(left)
        layout.addWidget(right)
        layout.addSpacing(6)
        layout.addWidget(crop)
        layout.addStretch(1)

