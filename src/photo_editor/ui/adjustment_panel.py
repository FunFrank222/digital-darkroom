"""Tool panels for tone, color, detail, geometry and text editing."""

from __future__ import annotations

from math import floor

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractSlider,
    QButtonGroup,
    QColorDialog,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from photo_editor import APP_NAME
from photo_editor.operations.basic import EditOperation
from photo_editor.ui.curve_editor import CurveEditor
from photo_editor.ui.panel_widgets import EditorPanel, ParameterGrid


def _add_slider(
    grid: QGridLayout,
    row: int,
    label_text: str,
    minimum: int,
    maximum: int,
    value: int,
    changed_callback=None,
    *,
    suffix: str = "",
    decimals: int = 0,
    scale: int = 1,
    offset: int = 0,
    inline: bool = False,
) -> QSlider:
    label = QLabel(label_text)
    slider = QSlider(Qt.Orientation.Horizontal)
    slider.setRange(minimum, maximum)
    slider.setValue(value)
    slider.setObjectName("adjustmentSlider")
    if decimals:
        editor = QDoubleSpinBox()
        editor.setDecimals(decimals)
        divisor = 10 ** decimals
        editor.setRange(minimum * scale / divisor, maximum * scale / divisor)
        editor.setSingleStep(scale / divisor)
    else:
        editor = QSpinBox()
        divisor = 1
        editor.setRange(minimum * scale + offset, maximum * scale + offset)
        editor.setSingleStep(scale)
    editor.setSuffix(suffix)
    editor.setButtonSymbols(editor.ButtonSymbols.NoButtons)
    editor.setKeyboardTracking(False)
    editor.setAccessibleName(label_text)
    editor.setObjectName("parameterInput")
    editor.setAlignment(Qt.AlignmentFlag.AlignRight)
    editor.setMinimumWidth(82)
    editor.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
    label.setBuddy(editor)

    def update_editor(raw: int) -> None:
        displayed = (raw * scale + offset) / divisor if decimals else raw * scale + offset
        with QSignalBlocker(editor):
            editor.setValue(displayed)

    def update_slider(displayed: int | float) -> None:
        raw = floor((displayed * divisor - offset) / scale + 0.5)
        slider.setValue(raw)
        update_editor(slider.value())

    slider.valueChanged.connect(update_editor)
    if changed_callback is not None:
        slider.valueChanged.connect(changed_callback)
    editor.valueChanged.connect(update_slider)
    update_editor(value)

    def step_button(symbol: str, title: str, action: QAbstractSlider.SliderAction) -> QToolButton:
        button = QToolButton()
        button.setText(symbol)
        button.setFixedWidth(26)
        button.setToolTip(title)
        button.setAccessibleName(title)
        button.setObjectName("parameterStep")
        button.setAutoRepeat(True)
        button.clicked.connect(lambda: slider.triggerAction(action))
        return button

    controls = QHBoxLayout()
    controls.setSpacing(4)
    controls.addWidget(step_button("−", f"减小{label_text}", QAbstractSlider.SliderAction.SliderSingleStepSub))
    controls.addWidget(slider, 1)
    controls.addWidget(step_button("+", f"增大{label_text}", QAbstractSlider.SliderAction.SliderSingleStepAdd))
    if inline:
        label.setMinimumWidth(44)
        grid.setColumnStretch(1, 1)
        grid.addWidget(label, row, 0)
        grid.addLayout(controls, row, 1)
        grid.addWidget(editor, row, 2)
    else:
        grid.setColumnStretch(0, 1)
        grid.addWidget(label, row * 2, 0, 1, 2)
        grid.addLayout(controls, row * 2 + 1, 0)
        grid.addWidget(editor, row * 2 + 1, 1)
    return slider


def _add_action_buttons(
    actions: QHBoxLayout, apply_callback, cancel_callback, *, reset: QPushButton | None = None
) -> QPushButton:
    cancel = QPushButton("取消")
    cancel.setObjectName("secondaryButton")
    cancel.clicked.connect(cancel_callback)
    apply_button = QPushButton("应用")
    apply_button.setObjectName("primaryButton")
    apply_button.clicked.connect(apply_callback)
    if reset is not None:
        actions.addWidget(reset)
    actions.addStretch(1)
    actions.addWidget(cancel)
    actions.addWidget(apply_button)
    return apply_button


class ParameterPicker(QWidget):
    """Keep the original controls when switching between one or all parameters."""

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.content = ParameterGrid()
        layout.addWidget(self.content)
        self.navigation = QHBoxLayout()
        self.navigation.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.navigation.setSpacing(6)
        layout.addLayout(self.navigation)
        self.buttons = QButtonGroup(self)
        self.pages: dict[str, tuple[QPushButton, QWidget]] = {}
        self.common_pages: list[QWidget] = []
        self.show_all_button = self._add_button("全部", "all")

    def _add_button(self, label: str, key: str) -> QPushButton:
        button = QPushButton(label)
        button.setObjectName("parameterChoice")
        button.setCheckable(True)
        self.buttons.addButton(button)
        self.navigation.addWidget(button)
        button.clicked.connect(lambda: self.show_page(key))
        return button

    def add_page(self, key: str, label: str, page: QWidget, *, common: bool = True) -> None:
        button = self._add_button(label, key)
        page.setParent(self.content)
        page.hide()
        self.pages[key] = (button, page)
        if common:
            self.common_pages.append(page)

    def show_page(self, key: str) -> None:
        if key == "all":
            self.show_all_button.setChecked(True)
            self.content.show_fields(self.common_pages)
        else:
            button, page = self.pages[key]
            button.setChecked(True)
            self.content.show_fields([page])


class AdjustmentPanel(EditorPanel):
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
        self.parameters = ParameterPicker()
        self.body.addWidget(self.parameters)
        for key, label, minimum, maximum in self.CONTROL_SPECS:
            page = QWidget()
            grid = QGridLayout(page)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(10)
            self.sliders[key] = _add_slider(
                grid, 0, label, minimum, maximum, 0, self._emit_preview,
                decimals=1 if key == "exposure" else 0,
                suffix=" EV" if key == "exposure" else "",
                inline=True,
            )
            self.parameters.add_page(key, label, page)

        curve_page = QWidget()
        curve_layout = QVBoxLayout(curve_page)
        curve_layout.setContentsMargins(0, 0, 0, 0)
        curve_layout.setSpacing(2)
        hint = QLabel("单击添加曲线控制点，拖动调整，双击删除中间点。")
        hint.setObjectName("panelHint")
        hint.setWordWrap(True)
        curve_layout.addWidget(hint)
        self.curve_editor = CurveEditor()
        self.curve_editor.setAccessibleName("光线曲线")
        self.curve_editor.points_changed.connect(self._emit_preview)
        curve_layout.addWidget(self.curve_editor)
        self.parameters.add_page("curve", "曲线", curve_page, common=False)
        self.parameters.show_page("all")

        reset = QPushButton("全部归零")
        reset.setObjectName("quietButton")
        reset.clicked.connect(lambda: self.reset_values())
        self.body.addStretch(1)
        _add_action_buttons(self.actions, self._apply, self._cancel, reset=reset)

    def show_curve(self) -> None:
        self.parameters.show_page("curve")

    def current_operation(self) -> EditOperation:
        values = {key: slider.value() for key, slider in self.sliders.items()}
        labels = {"brightness": "亮度", "exposure": "曝光", "contrast": "对比度", "light": "光感"}
        parts = []
        for key in ("brightness", "exposure", "contrast", "light"):
            value = values[key]
            if value:
                display = f"{value / 10:+.1f} EV" if key == "exposure" else f"{value:+d}"
                parts.append(f"{labels[key]} {display}")
        points = self.curve_editor.points()
        if points != [[0, 0], [255, 255]]:
            parts.append("曲线")
            return EditOperation("adjust", "光线 " + "，".join(parts), {**values, "curve_points": points})
        return EditOperation("adjust", "光线 " + "，".join(parts), values)

    def _is_identity(self, operation: EditOperation) -> bool:
        return not any(operation.params.values())

    def reset_values(self, emit: bool = True) -> None:
        self.load_values({})
        if emit:
            self.preview_changed.emit(None)

    def load_values(self, params: dict) -> None:
        with QSignalBlocker(self):
            for key, slider in self.sliders.items():
                slider.setValue(params.get(key, 0))
            if "curve_points" in params:
                self.curve_editor.set_points(params["curve_points"])
            else:
                self.curve_editor.reset_curve(emit=False)

    def _emit_preview(self) -> None:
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


class ColorPanel(EditorPanel):
    preview_changed = Signal(object)
    apply_requested = Signal(object)
    cancel_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.sliders: dict[str, QSlider] = {}
        parameters = ParameterPicker()
        self.body.addWidget(parameters)
        specs = (
            ("saturation", "饱和度", "饱和度"),
            ("temperature", "色温", "色温  冷 ↔ 暖"),
            ("tint", "色调", "色调  绿 ↔ 洋红"),
        )
        for key, name, label in specs:
            page = QWidget()
            grid = QGridLayout(page)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(10)
            self.sliders[key] = _add_slider(grid, 0, label, -100, 100, 0, self._emit_preview, inline=True)
            parameters.add_page(key, name, page)

        channel_label = QLabel("HSL 目标颜色")
        hsl_page = QWidget()
        hsl_layout = QVBoxLayout(hsl_page)
        hsl_layout.setContentsMargins(0, 0, 0, 0)
        channel = QHBoxLayout()
        self.channel_combo = QComboBox()
        self.channel_combo.addItems(("全部", "红", "橙", "黄", "绿", "青", "蓝", "紫", "洋红"))
        self.channel_combo.currentTextChanged.connect(self._emit_preview)
        channel_label.setBuddy(self.channel_combo)
        channel.addWidget(channel_label)
        channel.addWidget(self.channel_combo)
        channel.addStretch(1)
        hsl_layout.addLayout(channel)

        hsl_grid = QGridLayout()
        for row, (key, label) in enumerate(
            (("hsl_hue", "色相"), ("hsl_saturation", "HSL 饱和度"), ("hsl_lightness", "HSL 明度"))
        ):
            self.sliders[key] = _add_slider(hsl_grid, row, label, -100, 100, 0, self._emit_preview)
        hsl_layout.addLayout(hsl_grid)
        parameters.add_page("hsl", "HSL", hsl_page, common=False)
        parameters.show_page("all")
        self.body.addStretch(1)

        reset = QPushButton("全部归零")
        reset.setObjectName("quietButton")
        reset.clicked.connect(lambda: self.reset_values())
        _add_action_buttons(self.actions, self._apply, self._cancel, reset=reset)

    def current_operation(self) -> EditOperation:
        values = {key: slider.value() for key, slider in self.sliders.items()}
        values["hsl_channel"] = self.channel_combo.currentText()
        active = [key for key, value in values.items() if key != "hsl_channel" and value]
        label = "颜色 " + "，".join(active)
        if any(key.startswith("hsl_") and key != "hsl_channel" for key in active):
            label += f"（{values['hsl_channel']}）"
        return EditOperation("color", label, values)

    def reset_values(self, emit: bool = True) -> None:
        self.load_values({})
        if emit:
            self.preview_changed.emit(None)

    def load_values(self, params: dict) -> None:
        with QSignalBlocker(self):
            for key, slider in self.sliders.items():
                slider.setValue(params.get(key, 0))
            self.channel_combo.setCurrentText(params.get("hsl_channel", "全部"))

    def _emit_preview(self) -> None:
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


class DetailPanel(EditorPanel):
    preview_changed = Signal(object)
    apply_requested = Signal(object)
    cancel_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = self.body
        title = QLabel("细节增强")
        title.setObjectName("panelTitle")
        layout.addWidget(title)

        parameters = ParameterGrid()
        fields = []
        for key, label, low, high, value, decimals in (
            ("sharpen", "锐化强度", 0, 100, 0, 0),
            ("radius", "锐化半径", 1, 30, 10, 1),
            ("smooth", "平滑强度", 0, 100, 0, 0),
        ):
            field = QWidget()
            grid = QGridLayout(field)
            grid.setContentsMargins(0, 0, 0, 0)
            slider = _add_slider(grid, 0, label, low, high, value, self._emit_preview, decimals=decimals)
            setattr(self, key, slider)
            fields.append(field)

        self.smooth_mode = QComboBox()
        self.smooth_mode.addItems(("双边", "高斯"))
        self.smooth_mode.currentTextChanged.connect(self._emit_preview)
        self.equalization = QComboBox()
        self.equalization.addItems(("无", "全局", "CLAHE"))
        self.equalization.currentTextChanged.connect(self._emit_preview)
        for label, control in (("平滑方法", self.smooth_mode), ("直方图均衡化", self.equalization)):
            field = QWidget()
            row = QHBoxLayout(field)
            row.setContentsMargins(0, 0, 0, 0)
            title = QLabel(label)
            title.setBuddy(control)
            row.addWidget(title)
            row.addWidget(control, 1)
            fields.append(field)
        parameters.show_fields(fields)
        layout.addWidget(parameters)
        layout.addStretch(1)

        reset = QPushButton("全部归零")
        reset.setObjectName("quietButton")
        reset.clicked.connect(lambda: self.reset_values())
        _add_action_buttons(self.actions, self._apply, self._cancel, reset=reset)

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
        self.load_values({})
        if emit:
            self.preview_changed.emit(None)

    def load_values(self, params: dict) -> None:
        with QSignalBlocker(self):
            self.sharpen.setValue(params.get("sharpen", 0))
            self.radius.setValue(params.get("sharpen_radius", 10))
            self.smooth.setValue(params.get("smooth", 0))
            self.smooth_mode.setCurrentText(params.get("smooth_mode", "双边"))
            self.equalization.setCurrentText(params.get("equalization", "无"))

    def _emit_preview(self) -> None:
        self.preview_changed.emit(None if self._is_identity() else self.current_operation())

    def _apply(self) -> None:
        if not self._is_identity():
            self.apply_requested.emit(self.current_operation())
        self.reset_values(emit=False)

    def _cancel(self) -> None:
        self.reset_values(emit=False)
        self.cancel_requested.emit()


class TextPanel(EditorPanel):
    preview_changed = Signal(object)
    apply_requested = Signal(object)
    cancel_requested = Signal()
    selection_changed = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.text_color = QColor("#ffffff")
        self._new_position = (50, 50)
        layout = self.body
        title = QLabel("文字编辑")
        title.setObjectName("panelTitle")
        layout.addWidget(title)
        self.text_entries = QComboBox()
        self.text_entries.setObjectName("textEntries")
        self.text_entries.setAccessibleName("选择要编辑的文字")
        self.text_entries.setToolTip("下拉选择已添加的文字")
        self.text_entries.addItem("暂无文字")
        self.text_entries.setEnabled(False)
        self.text_entries.currentIndexChanged.connect(
            lambda _: self.selection_changed.emit(self.selected_index)
        )
        layer_row = QHBoxLayout()
        new_text = QPushButton("＋ 新增文字")
        new_text.setObjectName("newTextButton")
        new_text.clicked.connect(lambda: self.selection_changed.emit(None))
        layer_row.addWidget(new_text)
        layer_row.addWidget(self.text_entries, 1)
        layout.addLayout(layer_row)
        hint = QLabel("选中文字可以单独修改，也可拖动画布上的文字框。")
        hint.setObjectName("panelHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.text_input = QLineEdit()
        self.text_input.setPlaceholderText("输入中文或英文文字")
        self.text_input.textChanged.connect(self._emit_preview)
        layout.addWidget(self.text_input)

        grid = QGridLayout()
        self.font_size = _add_slider(grid, 0, "字号", 8, 200, 48, self._emit_preview)
        self.opacity = _add_slider(grid, 1, "不透明度", 0, 100, 100, self._emit_preview, suffix="%")
        self.stroke = _add_slider(grid, 2, "描边", 0, 8, 0, self._emit_preview)
        self.x_position = _add_slider(grid, 3, "水平位置", 0, 100, 50, self._emit_preview, suffix="%")
        self.y_position = _add_slider(grid, 4, "垂直位置", 0, 100, 50, self._emit_preview, suffix="%")
        layout.addLayout(grid)

        self.color_button = QPushButton("文字颜色  #FFFFFF")
        self.color_button.clicked.connect(self._choose_color)
        layout.addWidget(self.color_button)
        layout.addStretch(1)
        self.apply_button = _add_action_buttons(self.actions, self._apply, self._cancel)
        self._sync_apply_button()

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

    @property
    def selected_index(self) -> int | None:
        return self.text_entries.currentData()

    def set_text_entries(self, operations: list[EditOperation]) -> None:
        positions = []
        with QSignalBlocker(self.text_entries):
            self.text_entries.clear()
            self.text_entries.addItem("暂无文字")
            for index, operation in enumerate(operations):
                if operation.kind == "text":
                    self.text_entries.addItem(f"{len(positions) + 1}. {operation.label}", index)
                    positions.append((operation.params["x_percent"], operation.params["y_percent"]))
            if positions:
                self.text_entries.setItemText(0, f"已添加文字（{len(positions)}）")
            self.text_entries.setEnabled(bool(positions))
        preferred = ((50, 50), (50, 72), (50, 28), (25, 50), (75, 50), (25, 72), (75, 72), (25, 28), (75, 28))
        self._new_position = next(
            ((x, y) for x, y in preferred if all(abs(x - px) >= 20 or abs(y - py) >= 16 for px, py in positions)),
            preferred[len(positions) % len(preferred)],
        )

    def set_position(self, x_percent: float, y_percent: float) -> None:
        with QSignalBlocker(self):
            self.x_position.setValue(round(x_percent))
            self.y_position.setValue(round(y_percent))
        self._emit_preview()

    def reset_values(self, emit: bool = True) -> None:
        with QSignalBlocker(self.text_entries):
            self.text_entries.setCurrentIndex(0)
        self.load_values({})
        if emit:
            self.preview_changed.emit(None)

    def load_values(self, params: dict) -> None:
        with QSignalBlocker(self):
            self.text_input.setText(params.get("text", ""))
            self.text_color = QColor(*params.get("color", (255, 255, 255)))
            self.color_button.setText(f"文字颜色  {self.text_color.name().upper()}")
            for control, value in (
                (self.font_size, params.get("font_size", 48)),
                (self.opacity, params.get("opacity", 100)),
                (self.stroke, params.get("stroke_width", 0)),
                (self.x_position, params.get("x_percent", self._new_position[0])),
                (self.y_position, params.get("y_percent", self._new_position[1])),
            ):
                control.setValue(round(value))
        self._sync_apply_button()

    def _sync_apply_button(self) -> None:
        adding = self.selected_index is None
        self.apply_button.setText("添加文字" if adding else "保存修改")
        self.apply_button.setEnabled(bool(self.text_input.text().strip()))

    def _choose_color(self) -> None:
        color = QColorDialog.getColor(self.text_color, self, "选择文字颜色")
        if color.isValid():
            self.text_color = color
            self.color_button.setText(f"文字颜色  {color.name().upper()}")
            self._emit_preview()

    def _emit_preview(self) -> None:
        self._sync_apply_button()
        operation = self.current_operation()
        self.preview_changed.emit(operation if operation.params["text"] else None)

    def _apply(self) -> None:
        operation = self.current_operation()
        if operation.params["text"]:
            self.apply_requested.emit(operation)

    def _cancel(self) -> None:
        self.reset_values(emit=False)
        self.cancel_requested.emit()


class AdvancedPanel(QWidget):
    preview_changed = Signal(object)
    apply_requested = Signal(object)
    cancel_requested = Signal()
    detect_requested = Signal()
    auto_beauty_requested = Signal()
    beauty_preview_requested = Signal(object)
    beauty_apply_requested = Signal(object)
    watermark_changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._watermark_coordinates = (50.0, 50.0)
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
        page = EditorPanel()
        layout = page.body
        hint = QLabel("暗通道先验恢复透射率；预览可能需要数秒。")
        hint.setObjectName("panelHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        grid = QGridLayout()
        self.dehaze_strength = _add_slider(grid, 0, "去雾强度", 0, 100, 70, suffix="%")
        self.dehaze_window = _add_slider(grid, 1, "暗通道窗口", 1, 15, 7, scale=2, offset=1)
        self.dehaze_floor = _add_slider(grid, 2, "最低透射率", 5, 50, 10, suffix="%")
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
        page.actions.addWidget(preview)
        page.actions.addStretch(1)
        page.actions.addWidget(cancel)
        page.actions.addWidget(apply_button)
        return page

    def _build_watermark_tab(self) -> QWidget:
        page = EditorPanel()
        layout = page.body
        hint = QLabel("点「预览水印」，再拖动画布上的水印框。")
        hint.setObjectName("panelHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.watermark_text = QLineEdit(APP_NAME)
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
        self.watermark_opacity = _add_slider(grid, 0, "不透明度", 5, 90, 28, suffix="%")
        self.watermark_scale = _add_slider(grid, 1, "相对尺寸", 3, 45, 16, suffix="%")
        layout.addLayout(grid)
        self.watermark_position = QComboBox()
        self.watermark_position.addItems(
            ("左上", "中上", "右上", "左中", "中", "右中", "左下", "中下", "右下", "自定义")
        )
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
        page.actions.addWidget(preview)
        page.actions.addStretch(1)
        page.actions.addWidget(cancel)
        page.actions.addWidget(apply_button)
        self.watermark_text.textChanged.connect(self.watermark_changed)
        self.watermark_opacity.valueChanged.connect(self.watermark_changed)
        self.watermark_scale.valueChanged.connect(self.watermark_changed)
        self.watermark_position.currentTextChanged.connect(self.watermark_changed)
        self.watermark_repeat.toggled.connect(self.watermark_changed)
        return page

    def _build_face_tab(self) -> QWidget:
        page = EditorPanel()
        layout = page.body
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
        self.beauty_smooth = _add_slider(grid, 0, "磨皮强度", 0, 100, 55, suffix="%")
        self.beauty_brighten = _add_slider(grid, 1, "面部提亮", -20, 30, 8)
        self.beauty_whiten = _add_slider(grid, 2, "自然美白", 0, 100, 0, suffix="%")
        self.beauty_slim = _add_slider(grid, 3, "瘦脸", 0, 100, 0, suffix="%")
        self.beauty_eyes = _add_slider(grid, 4, "大眼", 0, 100, 0, suffix="%")
        self.beauty_even_tone = _add_slider(grid, 6, "肤色均匀", 0, 100, 0, suffix="%")
        self.beauty_eye_detail = _add_slider(grid, 7, "眼部清晰", 0, 100, 0, suffix="%")
        self.beauty_lip_color = _add_slider(grid, 8, "唇色增强", 0, 100, 0, suffix="%")
        self.beauty_under_eye = _add_slider(grid, 5, "黑眼圈淡化", 0, 100, 0, suffix="%")
        layout.addLayout(grid)
        layout.addStretch(1)
        self.auto_beauty_button = QPushButton("自动美颜")
        self.auto_beauty_button.clicked.connect(self.auto_beauty_requested)
        preview = QPushButton("预览人脸美颜")
        preview.clicked.connect(lambda: self.beauty_preview_requested.emit(self.beauty_params()))
        apply_button = QPushButton("应用人脸美颜")
        apply_button.setObjectName("primaryButton")
        apply_button.clicked.connect(lambda: self.beauty_apply_requested.emit(self.beauty_params()))
        cancel = QPushButton("取消预览")
        cancel.setObjectName("secondaryButton")
        cancel.clicked.connect(self.cancel_requested)
        page.actions.addWidget(self.auto_beauty_button)
        page.actions.addWidget(preview)
        page.actions.addStretch(1)
        page.actions.addWidget(cancel)
        page.actions.addWidget(apply_button)
        return page

    def dehaze_operation(self) -> EditOperation:
        window = 2 * self.dehaze_window.value() + 1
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
        if params["position"] == "自定义":
            params["x_percent"], params["y_percent"] = self._watermark_coordinates
        kind = "图片" if image_path else "文字"
        return EditOperation("watermark", f"{kind}水印 {params['opacity']}%", params)

    def set_watermark_position(self, x_percent: float, y_percent: float) -> None:
        self._watermark_coordinates = (x_percent, y_percent)
        with QSignalBlocker(self.watermark_position):
            self.watermark_position.setCurrentText("自定义")
        self.watermark_changed.emit()

    def beauty_params(self) -> dict[str, int]:
        return {
            "smooth": self.beauty_smooth.value(),
            "brighten": self.beauty_brighten.value(),
            "whiten": self.beauty_whiten.value(),
            "slim": self.beauty_slim.value(),
            "enlarge_eyes": self.beauty_eyes.value(),
            "even_tone": self.beauty_even_tone.value(),
            "eye_detail": self.beauty_eye_detail.value(),
            "lip_color": self.beauty_lip_color.value(),
            "under_eye": self.beauty_under_eye.value(),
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
            with QSignalBlocker(self.watermark_text):
                self.watermark_image.setText(path)
                self.watermark_text.clear()
            self.watermark_changed.emit()

    def load_preview_values(self, kind: str, params: dict) -> None:
        with QSignalBlocker(self):
            if kind == "watermark" and params:
                self.watermark_text.setText(params["text"])
                self.watermark_image.setText(params["image_path"])
                self.watermark_opacity.setValue(params["opacity"])
                self.watermark_scale.setValue(params["scale"])
                self.watermark_position.setCurrentText(params["position"])
                self.watermark_repeat.setChecked(params["repeat"])
                self._watermark_coordinates = (params.get("x_percent", 50.0), params.get("y_percent", 50.0))
            elif kind == "dehaze" and params:
                self.dehaze_strength.setValue(params["strength"])
                self.dehaze_window.setValue((params["window"] - 1) // 2)
                self.dehaze_floor.setValue(params["min_transmission"])
            elif kind == "beauty" and params:
                self.beauty_smooth.setValue(params["smooth"])
                self.beauty_brighten.setValue(params["brighten"])
                self.beauty_whiten.setValue(params.get("whiten", 0))
                self.beauty_slim.setValue(params.get("slim", 0))
                self.beauty_eyes.setValue(params.get("enlarge_eyes", 0))
                self.beauty_even_tone.setValue(params.get("even_tone", 0))
                self.beauty_eye_detail.setValue(params.get("eye_detail", 0))
                self.beauty_lip_color.setValue(params.get("lip_color", 0))
                self.beauty_under_eye.setValue(params.get("under_eye", 0))


class GeometryPanel(EditorPanel):
    rotate_requested = Signal(int)
    angle_requested = Signal(int)
    angle_preview_requested = Signal(int)
    cancel_requested = Signal()
    crop_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = self.body
        title = QLabel("构图工具")
        title.setObjectName("panelTitle")
        layout.addWidget(title)
        hint = QLabel("拖动滑块预览旋转角度，点「应用任意角度」保存。")
        hint.setObjectName("panelHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        left = QPushButton("向左旋转 90°")
        left.clicked.connect(lambda: self.rotate_requested.emit(1))
        right = QPushButton("向右旋转 90°")
        right.clicked.connect(lambda: self.rotate_requested.emit(3))
        angle_grid = QGridLayout()
        self.angle = _add_slider(
            angle_grid, 0, "任意角度", -45, 45, 0, self._refresh_angle, suffix="°"
        )
        self.apply_angle = QPushButton("应用任意角度")
        self.apply_angle.setObjectName("primaryButton")
        self.apply_angle.clicked.connect(self._apply_angle)
        self.cancel_angle = QPushButton("取消预览")
        self.cancel_angle.setObjectName("secondaryButton")
        self.cancel_angle.clicked.connect(self._cancel_angle)
        crop = QPushButton("进入裁剪…")
        crop.clicked.connect(self.crop_requested)
        layout.addWidget(left)
        layout.addWidget(right)
        layout.addLayout(angle_grid)
        layout.addWidget(crop)
        layout.addStretch(1)
        self.actions.addStretch(1)
        self.actions.addWidget(self.cancel_angle)
        self.actions.addWidget(self.apply_angle)
        self.reset_values(emit=False)

    def _refresh_angle(self) -> None:
        angle = self.angle.value()
        self.apply_angle.setEnabled(bool(angle))
        self.cancel_angle.setEnabled(bool(angle))
        self.angle_preview_requested.emit(angle)

    def load_values(self, angle: int) -> None:
        with QSignalBlocker(self):
            self.angle.setValue(angle)

    def reset_values(self, emit: bool = False) -> None:
        if emit:
            self.angle.setValue(0)
        else:
            self.load_values(0)

    def _cancel_angle(self) -> None:
        self.reset_values()
        self.cancel_requested.emit()

    def _apply_angle(self) -> None:
        if self.angle.value():
            self.angle_requested.emit(self.angle.value())
            self.reset_values(emit=False)
