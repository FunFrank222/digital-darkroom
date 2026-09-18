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
QListWidget {
    background: #171d23;
    border: none;
    outline: none;
    padding: 8px;
}
QListWidget::item {
    color: #75828b;
    padding: 9px 6px;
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
QMessageBox QPushButton {
    min-width: 80px;
    background: #d7a64a;
    color: #17130c;
    border: none;
    border-radius: 4px;
    padding: 7px 12px;
    font-weight: 600;
}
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

