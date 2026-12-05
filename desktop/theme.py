"""One application palette for widgets, their viewports, and separately created popup windows."""

from PySide6.QtGui import QColor, QPalette
from PySide6.QtCore import Qt


def apply_theme(app):
    app.setStyle("Fusion")
    # A partial stylesheet otherwise leaves dark macOS Window/Base colors underneath dark text.
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    palette = QPalette()
    colors = {
        "Window": "#f5f7f3",
        "WindowText": "#17352a",
        "Base": "#ffffff",
        "AlternateBase": "#edf3ee",
        "Text": "#192f26",
        "Button": "#ffffff",
        "ButtonText": "#19372a",
        "PlaceholderText": "#52665a",
        "Highlight": "#23664e",
        "HighlightedText": "#ffffff",
        "Link": "#155f47",
        "LinkVisited": "#504e80",
        "ToolTipBase": "#203e32",
        "ToolTipText": "#ffffff",
        "BrightText": "#ffffff",
        "Light": "#ffffff",
        "Midlight": "#dce6de",
        "Mid": "#9baea2",
        "Dark": "#6b8174",
        "Shadow": "#415448",
    }
    for name, color in colors.items():
        palette.setColor(getattr(QPalette.ColorRole, name), QColor(color))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        palette.setColor(QPalette.Disabled, role, QColor("#5c6b62"))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)


STYLE = """
QWidget {font-family: 'Inter','Segoe UI','Helvetica Neue',sans-serif;font-size:14px;color:#19372a}
QMainWindow,QDialog,QTabWidget::pane,QScrollArea,#inspectorPane {background:#f5f7f3}
#header {background:#183e34;padding:5px}
#brand {color:white;font-size:18px;font-weight:650;padding:3px 12px}
#header QPushButton {background:#e1eee6}
#rail {background:#e8eee8}
#title {font-size:20px;font-weight:600}
QPushButton,QComboBox,QLineEdit {background:#fff;color:#19372a;border:1px solid #98ab9f;border-radius:5px;padding:5px}
QComboBox {combobox-popup:0}
QComboBox QAbstractItemView {background-color:#fff;color:#172f25;selection-background-color:#23664e;selection-color:#fff}
QPushButton:hover {background:#e2efe6;border-color:#52816e}
QPushButton:pressed {background:#c4dfd0}
QLineEdit:focus,QComboBox:focus,QPushButton:focus {border:2px solid #367958}
QTabBar::tab {background:#e9efea;padding:8px 10px}
QTabBar::tab:selected {background:white;color:#145c49;border-bottom:2px solid #39816c}
QListWidget,QTableWidget,QPlainTextEdit {background:white;color:#19372a;border:1px solid #bccbbf;border-radius:5px}
QListWidget::item {padding:5px}
QListWidget::item:selected,QComboBox QAbstractItemView::item:selected {background:#23664e;color:#fff}
QHeaderView::section,QStatusBar {background:#e7efe9;color:#233e30}
QToolTip {background:#203e32;color:white;border:1px solid #607568;padding:4px}
"""
