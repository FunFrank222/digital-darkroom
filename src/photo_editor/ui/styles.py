"""Application-wide visual tokens and Qt stylesheet."""

APPLICATION_STYLE = """
QWidget {
    background: #171d23;
    color: #d8e0e5;
    font-family: "Microsoft YaHei UI", "Segoe UI";
    font-size: 10pt;
}
QMainWindow::separator {
    background: #2a343d;
    width: 1px;
    height: 1px;
}
QMenuBar {
    background: #1d252c;
    border-bottom: 1px solid #303a43;
    padding: 3px 8px;
}
QMenuBar::item {
    padding: 6px 10px;
    background: transparent;
}
QMenuBar::item:selected, QMenu::item:selected {
    background: #34424d;
    color: #ffffff;
}
QMenu {
    background: #20282f;
    border: 1px solid #3a4650;
    padding: 6px;
}
QMenu::item {
    padding: 7px 28px 7px 12px;
}
QToolBar {
    background: #20282f;
    border: none;
    border-bottom: 1px solid #303a43;
    spacing: 5px;
    padding: 6px 10px;
}
QToolButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 6px 10px;
}
QToolButton:hover {
    background: #2d3942;
    border-color: #43515c;
}
QToolButton:pressed {
    background: #394750;
}
QToolButton:disabled {
    color: #65717b;
}
QToolButton#parameterStep {
    background: #20282f;
    border-color: #3b4852;
    padding: 2px 5px;
    min-width: 17px;
}
QToolButton#parameterStep:hover, QToolButton#parameterStep:focus {
    border-color: #d7a64a;
    color: #fff4dc;
}
QDockWidget {
    color: #eef2f4;
    font-weight: 600;
    titlebar-close-icon: none;
    titlebar-normal-icon: none;
}
QDockWidget::title {
    background: #20282f;
    border-bottom: 1px solid #303a43;
    padding: 10px 12px;
    text-align: left;
}
QLabel#eyebrow {
    color: #d7a64a;
    font-family: "Cascadia Mono", "Consolas";
    font-size: 8pt;
    font-weight: 600;
    letter-spacing: 1px;
    padding-bottom: 4px;
}
QPushButton#toolCategory {
    text-align: left;
    background: #20282f;
    color: #aeb9c1;
    border: 1px solid #303b44;
    border-radius: 5px;
    padding: 11px 12px;
}
QPushButton#toolCategory:disabled {
    color: #6f7c85;
    background: #1c2329;
}
QPushButton#toolCategory:checked {
    color: #fff4dc;
    background: #3a3326;
    border-color: #d7a64a;
}
QLabel#panelTitle {
    color: #eef2f4;
    font-size: 14pt;
    font-weight: 600;
    padding-bottom: 2px;
}
QLabel#panelHint {
    color: #84919a;
    line-height: 1.4;
    padding-bottom: 8px;
}
QSpinBox#parameterInput, QDoubleSpinBox#parameterInput {
    color: #d7a64a;
    font-family: "Cascadia Mono", "Consolas";
    background: #11171c;
    border: 1px solid #3a4650;
    border-radius: 4px;
    padding: 3px 4px;
}
QSpinBox#parameterInput:focus, QDoubleSpinBox#parameterInput:focus {
    border-color: #d7a64a;
}
QSlider#adjustmentSlider::groove:horizontal {
    height: 4px;
    background: #303b44;
    border-radius: 2px;
}
QSlider#adjustmentSlider::sub-page:horizontal {
    background: #b98b3d;
    border-radius: 2px;
}
QSlider#adjustmentSlider::handle:horizontal {
    width: 14px;
    margin: -6px 0;
    background: #f0c36c;
    border: 2px solid #6d5429;
    border-radius: 7px;
}
QPushButton {
    background: #252f37;
    color: #d8e0e5;
    border: 1px solid #3b4852;
    border-radius: 5px;
    padding: 9px 11px;
}
QPushButton:hover {
    background: #303c45;
    border-color: #55636d;
}
QPushButton#primaryButton, QDialogButtonBox QPushButton {
    background: #d7a64a;
    color: #18140d;
    border-color: #e5ba66;
    font-weight: 600;
}
QPushButton#primaryButton:hover, QDialogButtonBox QPushButton:hover {
    background: #e3b85e;
}
QPushButton#secondaryButton {
    background: transparent;
}
QPushButton#primaryButton:disabled, QPushButton#secondaryButton:disabled {
    background: #20282f;
    color: #65717b;
    border-color: #303b44;
}
QPushButton#compareButton {
    background: #2a333a;
    color: #d9e1e5;
    padding: 6px 11px;
    margin-left: 5px;
}
QPushButton#compareButton:pressed {
    background: #d7a64a;
    color: #18140d;
}
QLineEdit, QComboBox {
    background: #11171c;
    color: #e3e9ec;
    border: 1px solid #3a4650;
    border-radius: 4px;
    padding: 7px 9px;
    min-height: 20px;
}
QLineEdit:focus, QComboBox:focus {
    border-color: #d7a64a;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox QAbstractItemView {
    background: #20282f;
    color: #e3e9ec;
    selection-background-color: #3a3326;
    selection-color: #fff4dc;
    border: 1px solid #3a4650;
}
QTabWidget::pane {
    border: 1px solid #34404a;
    border-radius: 4px;
    background: #171d23;
}
QTabBar::tab {
    background: #20282f;
    color: #8f9ba4;
    border: 1px solid #34404a;
    border-bottom: none;
    padding: 7px 12px;
}
QTabBar::tab:selected {
    color: #fff4dc;
    background: #3a3326;
    border-color: #d7a64a;
}
QCheckBox {
    color: #c6d0d6;
    spacing: 8px;
    padding: 5px 0;
}
QLabel#faceStatus {
    color: #f0c36c;
    background: #242c32;
    border: 1px solid #3b4852;
    border-radius: 4px;
    padding: 9px;
}
QListWidget, QUndoView {
    background: #171d23;
    border: none;
    outline: none;
    padding: 8px;
}
QListWidget::item, QUndoView::item {
    color: #75828b;
    padding: 9px 6px;
}
QUndoView::item:selected {
    color: #fff4dc;
    background: #3a3326;
}
QStatusBar {
    background: #1d252c;
    border-top: 1px solid #303a43;
    color: #94a1aa;
}
QStatusBar QLabel {
    padding: 3px 9px;
}
QLabel#dataLabel {
    color: #b7c2c9;
    font-family: "Cascadia Mono", "Consolas";
    border-left: 1px solid #34404a;
}
QMessageBox QPushButton { min-width: 80px; }
QScrollBar:vertical, QScrollBar:horizontal {
    background: #11161b;
    border: none;
    margin: 0;
}
QScrollBar:vertical { width: 10px; }
QScrollBar:horizontal { height: 10px; }
QScrollBar::handle {
    background: #3b4852;
    border-radius: 4px;
    min-width: 24px;
    min-height: 24px;
}
QScrollBar::add-line, QScrollBar::sub-line {
    width: 0;
    height: 0;
}
"""

