"""Tool panels for tone, color, detail, geometry and text editing."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QColorDialog,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from photo_editor.operations.basic import EditOperation
from photo_editor.ui.curve_editor import CurveEditor


def _add_slider(
    grid: QGridLayout,
    row: int,
    label_text: str,
    minimum: int,
    maximum: int,
    value: int,
    changed_callback,
) -> tuple[QSlider, QLabel]:
    label = QLabel(label_text)
    slider = QSlider(Qt.Orientation.Horizontal)
    slider.setRange(minimum, maximum)
    slider.setValue(value)
    slider.setObjectName("adjustmentSlider")
    slider.valueChanged.connect(changed_callback)
    value_label = QLabel(f"{value:+d}")
    value_label.setObjectName("parameterValue")
    value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    value_label.setMinimumWidth(48)
    grid.addWidget(label, row * 2, 0, 1, 2)
    grid.addWidget(slider, row * 2 + 1, 0)
    grid.addWidget(value_label, row * 2 + 1, 1)
    return slider, value_label


def _add_action_buttons(layout: QVBoxLayout, apply_callback, cancel_callback) -> None:
    actions = QGridLayout()
    cancel = QPushButton("取消")
    cancel.setObjectName("secondaryButton")
    cancel.clicked.connect(cancel_callback)
    apply_button = QPushButton("应用")
    apply_button.setObjectName("primaryButton")
    apply_button.clicked.connect(apply_callback)
    actions.addWidget(cancel, 0, 0)
    actions.addWidget(apply_button, 0, 1)
    layout.addLayout(actions)


class AdjustmentPanel(QWidget):
    preview_changed = Signal(object)
    apply_requested = Signal(object)
    cancel_requested = Signal()

    CONTROL_SPECS = (
        ("brightness", "亮度", -100, 100),
        ("exposure", "曝光", -30, 30),
        ("contrast", "对比度", -100, 100),
        ("light", "光感", -100, 100),
    )

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.sliders: dict[str, QSlider] = {}
        self.value_labels: dict[str, QLabel] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        title = QLabel("光线与曲线")
        title.setObjectName("panelTitle")
        layout.addWidget(title)
        hint = QLabel("曲线中单击增加控制点，拖动调整，双击删除中间点。")
        hint.setObjectName("panelHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        for row, (key, label, minimum, maximum) in enumerate(self.CONTROL_SPECS):
            slider, value_label = _add_slider(
                grid, row, label, minimum, maximum, 0, self._emit_preview
            )
            self.sliders[key] = slider
            self.value_labels[key] = value_label
        layout.addLayout(grid)

        self.curve_editor = CurveEditor()
        self.curve_editor.points_changed.connect(self._emit_preview)
        layout.addWidget(self.curve_editor)

        reset = QPushButton("全部归零")
        reset.setObjectName("secondaryButton")
        reset.clicked.connect(self.reset_values)
        layout.addWidget(reset)
        layout.addStretch(1)
        _add_action_buttons(layout, self._apply, self._cancel)
        self._refresh_labels()

    def current_operation(self) -> EditOperation:
        values = {key: slider.value() for key, slider in self.sliders.items()}
        values["curve_points"] = self.curve_editor.points()
        labels = {"brightness": "亮度", "exposure": "曝光", "contrast": "对比度", "light": "光感"}
        parts = []
        for key in ("brightness", "exposure", "contrast", "light"):
            value = values[key]
            if value:
                display = f"{value / 10:+.1f} EV" if key == "exposure" else f"{value:+d}"
                parts.append(f"{labels[key]} {display}")
        if values["curve_points"] != [[0, 0], [255, 255]]:
            parts.append("曲线")
        return EditOperation("adjust", "光线 " + "，".join(parts), values)

    def _is_identity(self, operation: EditOperation) -> bool:
        return all(operation.params[key] == 0 for key in self.sliders) and operation.params[
            "curve_points"
        ] == [[0, 0], [255, 255]]

    def reset_values(self, emit: bool = True) -> None:
        for slider in self.sliders.values():
            slider.blockSignals(True)
            slider.setValue(0)
            slider.blockSignals(False)
        self.curve_editor.reset_curve(emit=False)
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
        self.preview_changed.emit(None if self._is_identity(operation) else operation)

    def _apply(self) -> None:
        operation = self.current_operation()
        if not self._is_identity(operation):
            self.apply_requested.emit(operation)
        self.reset_values(emit=False)

    def _cancel(self) -> None:
        self.reset_values(emit=False)
        self.cancel_requested.emit()


class ColorPanel(QWidget):
    preview_changed = Signal(object)
    apply_requested = Signal(object)
    cancel_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.sliders: dict[str, QSlider] = {}
        self.value_labels: dict[str, QLabel] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(9)

        title = QLabel("颜色与 HSL")
        title.setObjectName("panelTitle")
        layout.addWidget(title)

        grid = QGridLayout()
        specs = (
            ("saturation", "饱和度"),
            ("temperature", "色温  冷 ↔ 暖"),
            ("tint", "色调  绿 ↔ 洋红"),
        )
        for row, (key, label) in enumerate(specs):
            slider, value_label = _add_slider(grid, row, label, -100, 100, 0, self._emit_preview)
            self.sliders[key] = slider
            self.value_labels[key] = value_label
        layout.addLayout(grid)

        channel_label = QLabel("HSL 目标颜色")
        self.channel_combo = QComboBox()
        self.channel_combo.addItems(("全部", "红", "橙", "黄", "绿", "青", "蓝", "紫", "洋红"))
        self.channel_combo.currentTextChanged.connect(self._emit_preview)
        layout.addWidget(channel_label)
        layout.addWidget(self.channel_combo)

        hsl_grid = QGridLayout()
        for row, (key, label) in enumerate(
            (("hsl_hue", "色相"), ("hsl_saturation", "HSL 饱和度"), ("hsl_lightness", "HSL 明度"))
        ):
            slider, value_label = _add_slider(hsl_grid, row, label, -100, 100, 0, self._emit_preview)
            self.sliders[key] = slider
            self.value_labels[key] = value_label
        layout.addLayout(hsl_grid)
        layout.addStretch(1)

        reset = QPushButton("全部归零")
        reset.setObjectName("secondaryButton")
        reset.clicked.connect(self.reset_values)
        layout.addWidget(reset)
        _add_action_buttons(layout, self._apply, self._cancel)
        self._refresh_labels()

    def current_operation(self) -> EditOperation:
        values = {key: slider.value() for key, slider in self.sliders.items()}
        values["hsl_channel"] = self.channel_combo.currentText()
        active = [key for key, value in values.items() if key != "hsl_channel" and value]
        label = "颜色 " + "，".join(active)
        if any(key.startswith("hsl_") and key != "hsl_channel" for key in active):
            label += f"（{values['hsl_channel']}）"
        return EditOperation("color", label, values)

    def reset_values(self, emit: bool = True) -> None:
        for slider in self.sliders.values():
            slider.blockSignals(True)
            slider.setValue(0)
            slider.blockSignals(False)
        self.channel_combo.blockSignals(True)
        self.channel_combo.setCurrentText("全部")
        self.channel_combo.blockSignals(False)
        self._refresh_labels()
        if emit:
            self.preview_changed.emit(None)

    def _refresh_labels(self) -> None:
        for key, slider in self.sliders.items():
            self.value_labels[key].setText(f"{slider.value():+d}")

    def _emit_preview(self) -> None:
        self._refresh_labels()
        operation = self.current_operation()
        active = any(value for key, value in operation.params.items() if key != "hsl_channel")
        self.preview_changed.emit(operation if active else None)

    def _apply(self) -> None:
        operation = self.current_operation()
        if any(value for key, value in operation.params.items() if key != "hsl_channel"):
            self.apply_requested.emit(operation)
        self.reset_values(emit=False)

    def _cancel(self) -> None:
        self.reset_values(emit=False)
        self.cancel_requested.emit()


class DetailPanel(QWidget):
    preview_changed = Signal(object)
    apply_requested = Signal(object)
    cancel_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        title = QLabel("细节增强")
        title.setObjectName("panelTitle")
        layout.addWidget(title)

        grid = QGridLayout()
        self.sharpen, self.sharpen_value = _add_slider(grid, 0, "锐化强度", 0, 100, 0, self._emit_preview)
        self.radius, self.radius_value = _add_slider(grid, 1, "锐化半径 ×0.1", 1, 30, 10, self._emit_preview)
        self.smooth, self.smooth_value = _add_slider(grid, 2, "平滑强度", 0, 100, 0, self._emit_preview)
        layout.addLayout(grid)

        layout.addWidget(QLabel("平滑方法"))
        self.smooth_mode = QComboBox()
        self.smooth_mode.addItems(("双边", "高斯"))
        self.smooth_mode.currentTextChanged.connect(self._emit_preview)
        layout.addWidget(self.smooth_mode)

        layout.addWidget(QLabel("直方图均衡化"))
        self.equalization = QComboBox()
        self.equalization.addItems(("无", "全局", "CLAHE"))
        self.equalization.currentTextChanged.connect(self._emit_preview)
        layout.addWidget(self.equalization)
        layout.addStretch(1)

        reset = QPushButton("全部归零")
        reset.setObjectName("secondaryButton")
        reset.clicked.connect(self.reset_values)
        layout.addWidget(reset)
        _add_action_buttons(layout, self._apply, self._cancel)
        self._refresh_labels()

    def current_operation(self) -> EditOperation:
        params = {
            "sharpen": self.sharpen.value(),
            "sharpen_radius": self.radius.value(),
            "smooth": self.smooth.value(),
            "smooth_mode": self.smooth_mode.currentText(),
            "equalization": self.equalization.currentText(),
        }
        parts = []
        if params["sharpen"]:
            parts.append(f"锐化 {params['sharpen']}")
        if params["smooth"]:
            parts.append(f"{params['smooth_mode']}平滑 {params['smooth']}")
        if params["equalization"] != "无":
            parts.append(f"{params['equalization']} 均衡化")
        return EditOperation("detail", "细节 " + "，".join(parts), params)

    def _is_identity(self) -> bool:
        return not self.sharpen.value() and not self.smooth.value() and self.equalization.currentText() == "无"

    def reset_values(self, emit: bool = True) -> None:
        for control, value in ((self.sharpen, 0), (self.radius, 10), (self.smooth, 0)):
            control.blockSignals(True)
            control.setValue(value)
            control.blockSignals(False)
        self.smooth_mode.blockSignals(True)
        self.equalization.blockSignals(True)
        self.smooth_mode.setCurrentText("双边")
        self.equalization.setCurrentText("无")
        self.smooth_mode.blockSignals(False)
        self.equalization.blockSignals(False)
        self._refresh_labels()
        if emit:
            self.preview_changed.emit(None)

    def _refresh_labels(self) -> None:
        self.sharpen_value.setText(f"{self.sharpen.value():+d}")
        self.radius_value.setText(f"{self.radius.value() / 10:.1f}")
        self.smooth_value.setText(f"{self.smooth.value():+d}")

    def _emit_preview(self) -> None:
        self._refresh_labels()
        self.preview_changed.emit(None if self._is_identity() else self.current_operation())

    def _apply(self) -> None:
        if not self._is_identity():
            self.apply_requested.emit(self.current_operation())
        self.reset_values(emit=False)

    def _cancel(self) -> None:
        self.reset_values(emit=False)
        self.cancel_requested.emit()


class TextPanel(QWidget):
    preview_changed = Signal(object)
    apply_requested = Signal(object)
    cancel_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.text_color = QColor("#ffffff")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        title = QLabel("添加文字")
        title.setObjectName("panelTitle")
        layout.addWidget(title)
        self.text_input = QLineEdit()
        self.text_input.setPlaceholderText("输入中文或英文文字")
        self.text_input.textChanged.connect(self._emit_preview)
        layout.addWidget(self.text_input)

        grid = QGridLayout()
        self.font_size, self.font_size_value = _add_slider(grid, 0, "字号", 8, 200, 48, self._emit_preview)
        self.opacity, self.opacity_value = _add_slider(grid, 1, "不透明度", 0, 100, 100, self._emit_preview)
        self.stroke, self.stroke_value = _add_slider(grid, 2, "描边", 0, 8, 0, self._emit_preview)
        self.x_position, self.x_value = _add_slider(grid, 3, "水平位置", 0, 100, 50, self._emit_preview)
        self.y_position, self.y_value = _add_slider(grid, 4, "垂直位置", 0, 100, 50, self._emit_preview)
        layout.addLayout(grid)

        self.color_button = QPushButton("文字颜色  #FFFFFF")
        self.color_button.clicked.connect(self._choose_color)
        layout.addWidget(self.color_button)
        layout.addStretch(1)
        _add_action_buttons(layout, self._apply, self._cancel)
        self._refresh_labels()

    def current_operation(self) -> EditOperation:
        text = self.text_input.text().strip()
        params = {
            "text": text,
            "font_size": self.font_size.value(),
            "color": [self.text_color.red(), self.text_color.green(), self.text_color.blue()],
            "opacity": self.opacity.value(),
            "stroke_width": self.stroke.value(),
            "x_percent": self.x_position.value(),
            "y_percent": self.y_position.value(),
        }
        short_text = text if len(text) <= 12 else text[:12] + "…"
        return EditOperation("text", f"文字 “{short_text}”", params)

    def reset_values(self, emit: bool = True) -> None:
        self.text_input.blockSignals(True)
        self.text_input.clear()
        self.text_input.blockSignals(False)
        for control, value in (
            (self.font_size, 48),
            (self.opacity, 100),
            (self.stroke, 0),
            (self.x_position, 50),
            (self.y_position, 50),
        ):
            control.blockSignals(True)
            control.setValue(value)
            control.blockSignals(False)
        self._refresh_labels()
        if emit:
            self.preview_changed.emit(None)

    def _refresh_labels(self) -> None:
        self.font_size_value.setText(str(self.font_size.value()))
        self.opacity_value.setText(f"{self.opacity.value()}%")
        self.stroke_value.setText(str(self.stroke.value()))
        self.x_value.setText(f"{self.x_position.value()}%")
        self.y_value.setText(f"{self.y_position.value()}%")

    def _choose_color(self) -> None:
        color = QColorDialog.getColor(self.text_color, self, "选择文字颜色")
        if color.isValid():
            self.text_color = color
            self.color_button.setText(f"文字颜色  {color.name().upper()}")
            self._emit_preview()

    def _emit_preview(self) -> None:
        self._refresh_labels()
        operation = self.current_operation()
        self.preview_changed.emit(operation if operation.params["text"] else None)

    def _apply(self) -> None:
        operation = self.current_operation()
        if operation.params["text"]:
            self.apply_requested.emit(operation)
        self.reset_values(emit=False)

    def _cancel(self) -> None:
        self.reset_values(emit=False)
        self.cancel_requested.emit()


class AdvancedPanel(QWidget):
    preview_changed = Signal(object)
    apply_requested = Signal(object)
    cancel_requested = Signal()
    detect_requested = Signal()
    beauty_preview_requested = Signal(object)
    beauty_apply_requested = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        title = QLabel("高级工具")
        title.setObjectName("panelTitle")
        layout.addWidget(title)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("advancedTabs")
        self.tabs.addTab(self._build_dehaze_tab(), "去雾")
        self.tabs.addTab(self._build_watermark_tab(), "水印")
        self.tabs.addTab(self._build_face_tab(), "人像")
        layout.addWidget(self.tabs, 1)

    def _build_dehaze_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 12, 4, 4)
        hint = QLabel("暗通道先验恢复透射率；预览可能需要数秒。")
        hint.setObjectName("panelHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        grid = QGridLayout()
        self.dehaze_strength, self.dehaze_strength_value = _add_slider(
            grid, 0, "去雾强度", 0, 100, 70, self._refresh_advanced_labels
        )
        self.dehaze_window, self.dehaze_window_value = _add_slider(
            grid, 1, "暗通道窗口", 3, 31, 15, self._refresh_advanced_labels
        )
        self.dehaze_floor, self.dehaze_floor_value = _add_slider(
            grid, 2, "最低透射率", 5, 50, 10, self._refresh_advanced_labels
        )
        layout.addLayout(grid)
        layout.addStretch(1)
        preview = QPushButton("预览去雾")
        preview.clicked.connect(lambda: self.preview_changed.emit(self.dehaze_operation()))
        apply_button = QPushButton("应用去雾")
        apply_button.setObjectName("primaryButton")
        apply_button.clicked.connect(lambda: self.apply_requested.emit(self.dehaze_operation()))
        cancel = QPushButton("取消预览")
        cancel.setObjectName("secondaryButton")
        cancel.clicked.connect(self.cancel_requested)
        layout.addWidget(preview)
        layout.addWidget(apply_button)
        layout.addWidget(cancel)
        self._refresh_advanced_labels()
        return page

    def _build_watermark_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 12, 4, 4)
        self.watermark_text = QLineEdit("数字暗房")
        self.watermark_text.setPlaceholderText("水印文字；可改用 PNG 图片")
        layout.addWidget(self.watermark_text)
        self.watermark_image = QLineEdit()
        self.watermark_image.setReadOnly(True)
        self.watermark_image.setPlaceholderText("未选择水印图片")
        choose_image = QPushButton("选择透明 PNG…")
        choose_image.clicked.connect(self._choose_watermark_image)
        layout.addWidget(self.watermark_image)
        layout.addWidget(choose_image)

        grid = QGridLayout()
        self.watermark_opacity, self.watermark_opacity_value = _add_slider(
            grid, 0, "不透明度", 5, 90, 28, self._refresh_advanced_labels
        )
        self.watermark_scale, self.watermark_scale_value = _add_slider(
            grid, 1, "相对尺寸", 3, 45, 16, self._refresh_advanced_labels
        )
        layout.addLayout(grid)
        self.watermark_position = QComboBox()
        self.watermark_position.addItems(("左上", "中上", "右上", "左中", "中", "右中", "左下", "中下", "右下"))
        self.watermark_position.setCurrentText("右下")
        self.watermark_repeat = QCheckBox("重复平铺")
        layout.addWidget(QLabel("水印位置"))
        layout.addWidget(self.watermark_position)
        layout.addWidget(self.watermark_repeat)
        layout.addStretch(1)
        preview = QPushButton("预览水印")
        preview.clicked.connect(lambda: self.preview_changed.emit(self.watermark_operation()))
        apply_button = QPushButton("应用水印")
        apply_button.setObjectName("primaryButton")
        apply_button.clicked.connect(lambda: self.apply_requested.emit(self.watermark_operation()))
        cancel = QPushButton("取消预览")
        cancel.setObjectName("secondaryButton")
        cancel.clicked.connect(self.cancel_requested)
        layout.addWidget(preview)
        layout.addWidget(apply_button)
        layout.addWidget(cancel)
        return page

    def _build_face_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 12, 4, 4)
        hint = QLabel("先检测人脸，再预览或应用美颜。处理蒙版限制在人脸框内。")
        hint.setObjectName("panelHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.face_status = QLabel("尚未检测")
        self.face_status.setObjectName("faceStatus")
        layout.addWidget(self.face_status)
        detect = QPushButton("检测人脸")
        detect.clicked.connect(self.detect_requested)
        layout.addWidget(detect)

        grid = QGridLayout()
        self.beauty_smooth, self.beauty_smooth_value = _add_slider(
            grid, 0, "磨皮强度", 0, 100, 55, self._refresh_advanced_labels
        )
        self.beauty_brighten, self.beauty_brighten_value = _add_slider(
            grid, 1, "面部提亮", -20, 30, 8, self._refresh_advanced_labels
        )
        layout.addLayout(grid)
        layout.addStretch(1)
        preview = QPushButton("预览人脸美颜")
        preview.clicked.connect(lambda: self.beauty_preview_requested.emit(self.beauty_params()))
        apply_button = QPushButton("应用人脸美颜")
        apply_button.setObjectName("primaryButton")
        apply_button.clicked.connect(lambda: self.beauty_apply_requested.emit(self.beauty_params()))
        cancel = QPushButton("取消预览")
        cancel.setObjectName("secondaryButton")
        cancel.clicked.connect(self.cancel_requested)
        layout.addWidget(preview)
        layout.addWidget(apply_button)
        layout.addWidget(cancel)
        return page

    def dehaze_operation(self) -> EditOperation:
        window = self.dehaze_window.value() | 1
        params = {
            "strength": self.dehaze_strength.value(),
            "window": window,
            "min_transmission": self.dehaze_floor.value(),
        }
        return EditOperation("dehaze", f"去雾 {params['strength']}%", params)

    def watermark_operation(self) -> EditOperation:
        text = self.watermark_text.text().strip()
        image_path = self.watermark_image.text().strip()
        params = {
            "text": text,
            "image_path": image_path,
            "opacity": self.watermark_opacity.value(),
            "scale": self.watermark_scale.value(),
            "position": self.watermark_position.currentText(),
            "repeat": self.watermark_repeat.isChecked(),
        }
        kind = "图片" if image_path else "文字"
        return EditOperation("watermark", f"{kind}水印 {params['opacity']}%", params)

    def beauty_params(self) -> dict[str, int]:
        return {
            "smooth": self.beauty_smooth.value(),
            "brighten": self.beauty_brighten.value(),
        }

    def set_face_count(self, count: int) -> None:
        self.face_status.setText(f"检测到 {count} 张人脸" if count else "未检测到人脸")

    def set_face_error(self, message: str) -> None:
        self.face_status.setText(message)

    def reset_values(self, emit: bool = True) -> None:
        self.set_face_count(0)
        if emit:
            self.cancel_requested.emit()

    def _choose_watermark_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择水印图片", "", "PNG 图片 (*.png);;所有图片 (*.png *.jpg *.jpeg *.webp)"
        )
        if path:
            self.watermark_image.setText(path)
            self.watermark_text.clear()

    def _refresh_advanced_labels(self) -> None:
        if hasattr(self, "dehaze_strength_value"):
            self.dehaze_strength_value.setText(f"{self.dehaze_strength.value()}%")
            self.dehaze_window_value.setText(str(self.dehaze_window.value() | 1))
            self.dehaze_floor_value.setText(f"{self.dehaze_floor.value()}%")
        if hasattr(self, "watermark_opacity_value"):
            self.watermark_opacity_value.setText(f"{self.watermark_opacity.value()}%")
            self.watermark_scale_value.setText(f"{self.watermark_scale.value()}%")
        if hasattr(self, "beauty_smooth_value"):
            self.beauty_smooth_value.setText(f"{self.beauty_smooth.value()}%")
            self.beauty_brighten_value.setText(f"{self.beauty_brighten.value():+d}")


class GeometryPanel(QWidget):
    rotate_requested = Signal(int)
    angle_requested = Signal(int)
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
        angle_grid = QGridLayout()
        self.angle, self.angle_value = _add_slider(
            angle_grid, 0, "任意角度", -45, 45, 0, self._refresh_angle
        )
        apply_angle = QPushButton("应用任意角度")
        apply_angle.clicked.connect(self._apply_angle)
        crop = QPushButton("进入裁剪…")
        crop.setObjectName("primaryButton")
        crop.clicked.connect(self.crop_requested)
        layout.addWidget(left)
        layout.addWidget(right)
        layout.addLayout(angle_grid)
        layout.addWidget(apply_angle)
        layout.addSpacing(6)
        layout.addWidget(crop)
        layout.addStretch(1)

    def _refresh_angle(self) -> None:
        self.angle_value.setText(f"{self.angle.value():+d}°")

    def _apply_angle(self) -> None:
        if self.angle.value():
            self.angle_requested.emit(self.angle.value())
            self.angle.setValue(0)
