"""Application-wide visual tokens and Qt stylesheet."""

CANVAS_COLOR = "#121316"
PLOT_BORDER = "#34353d"
ACCENT_COLOR = "#d9ceff"
MUTED_TEXT = "#b6b7c1"

APPLICATION_STYLE = """
QWidget {
    background: #1b1c21;
    color: #f5f5f8;
    font-family: "Microsoft YaHei UI", "Segoe UI";
    font-size: 10pt;
}
QMainWindow::separator {
    background: #2a2b32;
    width: 1px;
    height: 1px;
}
QMenuBar {
    background: #17181d;
    border-bottom: 1px solid #34353d;
    padding: 3px 8px;
}
QMenuBar::item {
    padding: 6px 10px;
    background: transparent;
}
QMenuBar::item:selected, QMenu::item:selected {
    background: #373246;
    color: #ffffff;
}
QMenu {
    background: #23242b;
    border: 1px solid #41424c;
    padding: 6px;
}
QMenu::item {
    padding: 7px 28px 7px 12px;
}
QToolBar {
    background: #23242b;
    border: none;
    border-bottom: 1px solid #34353d;
    spacing: 5px;
    padding: 6px 10px;
}
QToolBar::separator {
    background: #34353d;
    width: 1px;
    margin: 4px 5px;
}
QLabel#workspaceBrand {
    background: transparent;
    font-weight: 600;
    font-size: 13pt;
    padding: 0 6px;
}
QLabel#workspaceFilename {
    background: transparent;
    color: #b6b7c1;
}
QWidget#workspaceCanvas { background: #121316; }
QWidget#canvasBar, QWidget#toolNavigation {
    background: #17181d;
    border-top: 1px solid #34353d;
}
QWidget#workspaceTools {
    background: #1b1c21;
}
QSplitter#workspaceSplitter::handle:vertical {
    background: #23242b;
}
QSplitter#workspaceSplitter::handle:vertical:hover {
    background: #373246;
}
QFrame#parameterGrip {
    background: #9486b6;
    border-radius: 1px;
}
QWidget#panelFooter {
    background: #1b1c21;
    border-top: 1px solid #34353d;
}
QToolButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 6px 10px;
}
QToolButton:hover {
    background: #2a2b32;
    border-color: #52545d;
}
QToolButton:pressed {
    background: #373246;
}
QToolButton:disabled {
    color: #82838f;
}
QToolButton#parameterStep {
    background: #23242b;
    border-color: #41424c;
    padding: 2px 5px;
    min-width: 17px;
}
QToolButton#parameterStep:hover, QToolButton#parameterStep:focus {
    border-color: #d9ceff;
    color: #f3edff;
}
QDockWidget {
    color: #f5f5f8;
    font-weight: 600;
}
QDockWidget::title {
    background: #23242b;
    border-bottom: 1px solid #34353d;
    padding: 10px 12px;
    text-align: left;
}
QPushButton#toolCategory, QPushButton#parameterChoice {
    background: transparent;
    color: #b6b7c1;
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 7px 13px;
}
QPushButton#parameterChoice {
    background: #2a2b32;
    border-color: #34353d;
    padding: 5px 7px;
}
QPushButton#newTextButton {
    color: #d9ceff;
    border-color: #73649b;
}
QPushButton#toolCategory:hover, QPushButton#parameterChoice:hover {
    color: #f5f5f8;
    background: #2a2b32;
}
QPushButton#toolCategory:disabled {
    color: #82838f;
    background: transparent;
}
QPushButton#toolCategory:checked, QPushButton#parameterChoice:checked, QToolButton:checked {
    color: #d9ceff;
    background: #373246;
    border-color: #73649b;
    font-weight: 600;
}
QPushButton#toolCategory:focus, QPushButton#parameterChoice:focus {
    border-color: #d9ceff;
}
QLabel#panelTitle {
    color: #f5f5f8;
    font-size: 14pt;
    font-weight: 600;
    padding-bottom: 2px;
}
QLabel#panelHint {
    color: #b6b7c1;
    line-height: 1.4;
    padding-bottom: 8px;
}
QSpinBox#parameterInput, QDoubleSpinBox#parameterInput {
    color: #d9ceff;
    font-family: "Cascadia Mono", "Consolas";
    background: #121316;
    border: 1px solid #41424c;
    border-radius: 4px;
    padding: 3px 4px;
}
QSpinBox#parameterInput:focus, QDoubleSpinBox#parameterInput:focus {
    border-color: #d9ceff;
}
QSlider#adjustmentSlider::groove:horizontal {
    height: 4px;
    background: #34353d;
    border-radius: 2px;
}
QSlider#adjustmentSlider::sub-page:horizontal {
    background: #a998e0;
    border-radius: 2px;
}
QSlider#adjustmentSlider::handle:horizontal {
    width: 14px;
    margin: -6px 0;
    background: #d9ceff;
    border: 2px solid #73649b;
    border-radius: 7px;
}
QPushButton {
    background: #2a2b32;
    color: #f5f5f8;
    border: 1px solid #41424c;
    border-radius: 5px;
    padding: 9px 11px;
}
QPushButton:hover {
    background: #373246;
    border-color: #615772;
}
QPushButton#primaryButton, QPushButton#exportButton, QDialogButtonBox QPushButton {
    background: #d9ceff;
    color: #241d39;
    border-color: #d9ceff;
    border-radius: 9px;
    font-weight: 600;
}
QPushButton#exportButton {
    padding: 6px 18px;
}
QPushButton#primaryButton:hover, QPushButton#exportButton:hover, QDialogButtonBox QPushButton:hover {
    background: #e6defe;
}
QPushButton#secondaryButton {
    background: transparent;
}
QPushButton#quietButton {
    background: transparent;
    border-color: transparent;
    color: #b6b7c1;
}
QPushButton#quietButton:hover {
    background: #2a2b32;
}
QPushButton#primaryButton:disabled, QPushButton#exportButton:disabled, QPushButton#secondaryButton:disabled {
    background: #23242b;
    color: #82838f;
    border-color: #34353d;
}
QPushButton#compareButton {
    background: #23242b;
    color: #f5f5f8;
    padding: 6px 11px;
    margin-left: 5px;
}
QPushButton#compareButton:pressed {
    background: #d9ceff;
    color: #241d39;
}
QPushButton#compareButton:disabled {
    background: transparent;
    border-color: #34353d;
    color: #82838f;
}
QLineEdit, QComboBox {
    background: #121316;
    color: #f5f5f8;
    border: 1px solid #41424c;
    border-radius: 4px;
    padding: 7px 9px;
    min-height: 20px;
}
QLineEdit:focus, QComboBox:focus {
    border-color: #d9ceff;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox#textEntries:disabled {
    color: #82838f;
}
QComboBox QAbstractItemView {
    background: #23242b;
    color: #f5f5f8;
    selection-background-color: #373246;
    selection-color: #f3edff;
    border: 1px solid #41424c;
}
QTabWidget::pane {
    border: 1px solid #34353d;
    border-radius: 4px;
    background: #1b1c21;
}
QTabBar::tab {
    background: #23242b;
    color: #b6b7c1;
    border: 1px solid #34353d;
    border-bottom: none;
    padding: 7px 12px;
}
QTabBar::tab:selected {
    color: #f3edff;
    background: #373246;
    border-color: #d9ceff;
}
QCheckBox {
    color: #d8d8e0;
    spacing: 8px;
    padding: 5px 0;
}
QLabel#faceStatus {
    color: #d9ceff;
    background: #23242b;
    border: 1px solid #41424c;
    border-radius: 4px;
    padding: 9px;
}
QListWidget, QUndoView {
    background: #1b1c21;
    border: none;
    outline: none;
    padding: 8px;
}
QListWidget::item, QUndoView::item {
    color: #b6b7c1;
    padding: 9px 6px;
}
QUndoView::item:selected {
    color: #f3edff;
    background: #373246;
}
QStatusBar {
    background: #17181d;
    border-top: 1px solid #34353d;
    color: #b6b7c1;
}
QStatusBar QLabel {
    padding: 3px 9px;
}
QLabel#dataLabel {
    color: #c8c8d2;
    font-family: "Cascadia Mono", "Consolas";
    border-left: 1px solid #34353d;
}
QMessageBox QPushButton { min-width: 80px; }
QScrollBar:vertical, QScrollBar:horizontal {
    background: #121316;
    border: none;
    margin: 0;
}
QScrollBar:vertical { width: 10px; }
QScrollBar:horizontal { height: 10px; }
QScrollBar::handle {
    background: #41424c;
    border-radius: 4px;
    min-width: 24px;
    min-height: 24px;
}
QScrollBar::add-line, QScrollBar::sub-line {
    width: 0;
    height: 0;
}
"""

