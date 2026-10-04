"""Application-wide Qt style sheet."""

STYLESHEET = """
QWidget { background: #101820; color: #e5ecf2; font-size: 13px; }
QPushButton { background: #1c3540; border: 1px solid #34505a; padding: 9px; border-radius: 5px; }
QPushButton:hover { border-color: #61dfc1; }
QLineEdit, QComboBox, QSpinBox { padding: 8px; background: #182530; }
QTabBar::tab { padding: 14px; }
QTabBar::tab:selected { color: #61dfc1; }
QHeaderView::section { background: #1c2a38; padding: 10px; }
"""
