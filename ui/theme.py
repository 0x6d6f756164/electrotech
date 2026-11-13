"""The look of the application: ONE place for every color, the Qt stylesheet and the chart style (no Qt import).

Two themes: "clair" and "sombre". The window, the charts, the phasor diagrams, the PDF report and the Excel export all
read their colors here, so changing a color is one edit. tests/test_theme.py checks the contrast of every text/background
pair (WCAG: 4.5 for text, 3 for chart lines and bars).
"""
from contextlib import contextmanager
from pathlib import Path

from cycler import cycler

ICON_DIR = Path(__file__).resolve().parent / "icons"      # arrow images (tools/make_icons.py), one per theme

FONT_FAMILY = '"Segoe UI", "Inter", "Helvetica Neue", Arial, sans-serif'

THEMES = {
    "clair": {
        "bg": "#F3F5F8", "surface": "#FFFFFF", "surface_alt": "#F6F8FB", "border": "#CBD3DE",
        "text": "#1B2430", "muted": "#566274",
        "accent": "#1B5FBF", "accent_hover": "#164E9C", "accent_text": "#FFFFFF",
        "header_bg": "#1F4E78", "header_text": "#FFFFFF",
        "selection": "#CFE0FA", "selection_text": "#0F2A52",
        "danger": "#B3261E", "danger_bg": "#FBE3E0", "warning": "#8A5300",
        "series": ["#0072B2", "#C77700", "#007F5F", "#B8461B", "#4C8FC0", "#A8527F"],
        "phase": {"L1": "#8B5A2B", "L2": "#1B2430", "L3": "#6B7686", "N": "#1B5FBF"},
        "capacitor": "#007F5F",
    },
    "sombre": {
        "bg": "#12161C", "surface": "#1B212A", "surface_alt": "#202733", "border": "#3A4555",
        "text": "#E6EBF2", "muted": "#A3AEBD",
        "accent": "#6AA6FF", "accent_hover": "#8DBBFF", "accent_text": "#0B1220",
        "header_bg": "#2B4F77", "header_text": "#FFFFFF",
        "selection": "#2C4A78", "selection_text": "#FFFFFF",
        "danger": "#FF8A7A", "danger_bg": "#4D2724", "warning": "#F0B25A",
        "series": ["#56B4E9", "#E8A33D", "#3DC9A0", "#F28B5B", "#8FB8E0", "#D58FB5"],
        "phase": {"L1": "#C9915A", "L2": "#E6EBF2", "L3": "#9AA6B6", "N": "#6AA6FF"},
        "capacitor": "#3DC9A0",
    },
}
THEME_NAMES = list(THEMES)
_current = "clair"


def current_name():
    return _current


def set_theme(name):
    global _current
    if name not in THEMES:
        raise ValueError(f"Thème inconnu : {name}")
    _current = name


def palette(name=None):
    return THEMES[name or _current]


@contextmanager
def using(name):
    """Temporarily draw with another theme (the PDF report is always light, whatever the window shows)."""
    global _current
    previous, _current = _current, name
    try:
        yield
    finally:
        _current = previous


# ---------------------------------------------------------------- contrast (WCAG 2)
def luminance(hex_color):
    channels = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    """Contrast ratio between two colors, from 1 (identical) to 21 (black on white). 4.5 is the minimum for body text."""
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# QPalette role -> palette key. The window applies it, so unstyled parts of Qt widgets use the theme's colors, not the system's.
QT_PALETTE_ROLES = {"Window": "bg", "WindowText": "text", "Base": "surface", "AlternateBase": "surface_alt", "Text": "text",
                    "Button": "surface", "ButtonText": "text", "Highlight": "selection", "HighlightedText": "selection_text",
                    "ToolTipBase": "surface", "ToolTipText": "text", "PlaceholderText": "muted", "Link": "accent"}
QT_DISABLED_ROLES = {"Text": "muted", "ButtonText": "muted", "WindowText": "muted"}


# ---------------------------------------------------------------- matplotlib
_CHART_FONTS = None


def chart_fonts():
    """The preferred chart fonts that are really installed (asking matplotlib for a missing one prints a warning every time)."""
    global _CHART_FONTS
    if _CHART_FONTS is None:
        from matplotlib import font_manager
        installed = {f.name for f in font_manager.fontManager.ttflist}
        _CHART_FONTS = [f for f in ("Segoe UI", "Inter", "Helvetica Neue", "Arial") if f in installed] + ["DejaVu Sans"]
    return _CHART_FONTS


def mpl_rc(name=None):
    """rcParams for the charts, used with matplotlib.rc_context(...) so nothing global is changed."""
    p = palette(name)
    return {"figure.facecolor": p["surface"], "axes.facecolor": p["surface"], "savefig.facecolor": p["surface"],
            "text.color": p["text"], "axes.labelcolor": p["text"], "axes.edgecolor": p["border"],
            "xtick.color": p["muted"], "ytick.color": p["muted"], "grid.color": p["border"], "axes.titlecolor": p["text"],
            "axes.spines.top": False, "axes.spines.right": False, "axes.titleweight": "bold", "axes.titlesize": 11,
            "axes.labelsize": 9, "font.family": chart_fonts(), "axes.prop_cycle": cycler(color=p["series"]),
            "legend.facecolor": p["surface"], "legend.edgecolor": p["border"], "legend.labelcolor": p["text"], "legend.frameon": True}


# ---------------------------------------------------------------- Qt stylesheet
QSS = """
* { font-family: @font@; font-size: 10pt; }
QMainWindow, QDialog, QWidget#centralwidget { background: @bg@; }
QWidget { color: @text@; }
QLabel { background: transparent; }
QLabel#titleLabel { font-size: 16pt; font-weight: 600; }
QLabel#phasorHintLabel, QLabel#chartHintLabel, QLabel#comparisonHintLabel, QLabel#billingLabel, QLabel#compensationLabel, QLabel#hintLabel, QLabel#themeLabel { color: @muted@; }
QLabel#errorLabel { color: @danger@; font-weight: 600; }
QGroupBox { background: @surface@; border: 1px solid @border@; border-radius: 8px; margin-top: 14px; padding: 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 4px; color: @muted@; font-weight: 600; }
QTabWidget::pane { border: 1px solid @border@; border-radius: 8px; background: @surface@; top: -1px; }
QTabBar::tab { background: transparent; color: @muted@; padding: 8px 16px; margin-right: 2px; border-bottom: 3px solid transparent; }
QTabBar::tab:selected { color: @accent@; border-bottom: 3px solid @accent@; font-weight: 600; }
QTabBar::tab:hover:!selected { color: @text@; }
QPushButton { background: @surface@; color: @text@; border: 1px solid @border@; border-radius: 6px; padding: 6px 14px; }
QPushButton:hover { border-color: @accent@; }
QPushButton:pressed { background: @selection@; }
QPushButton:disabled { color: @muted@; }
QPushButton#calculateButton { background: @accent@; color: @accent_text@; border: 1px solid @accent@; font-weight: 600; padding: 7px 22px; }
QPushButton#calculateButton:hover { background: @accent_hover@; border-color: @accent_hover@; }
QLineEdit, QDoubleSpinBox, QComboBox { background: @surface@; border: 1px solid @border@; border-radius: 6px; padding: 4px 8px; selection-background-color: @selection@; selection-color: @selection_text@; }
QLineEdit:focus, QDoubleSpinBox:focus, QComboBox:focus, QComboBox:on { border: 1px solid @accent@; }
QComboBox { padding-right: 30px; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: center right; width: 26px; border: none; background: transparent; }
QComboBox::down-arrow { image: url("@arrow_down@"); width: 12px; height: 12px; }
QDoubleSpinBox { padding-right: 26px; }
QDoubleSpinBox::up-button { subcontrol-origin: border; subcontrol-position: top right; width: 22px; border: none; background: transparent; }
QDoubleSpinBox::down-button { subcontrol-origin: border; subcontrol-position: bottom right; width: 22px; border: none; background: transparent; }
QDoubleSpinBox::up-arrow { image: url("@arrow_up@"); width: 10px; height: 10px; }
QDoubleSpinBox::down-arrow { image: url("@arrow_down@"); width: 10px; height: 10px; }
QComboBox QAbstractItemView { background: @surface@; border: 1px solid @border@; outline: none; selection-background-color: @selection@; selection-color: @selection_text@; }
QAbstractScrollArea { background: @surface@; }
QTextBrowser { background: @surface@; border: 1px solid @border@; border-radius: 6px; padding: 10px; selection-background-color: @selection@; selection-color: @selection_text@; }
QLabel#comparisonIntroLabel { background: @surface_alt@; border: 1px solid @border@; border-radius: 6px; padding: 8px 12px; }
QWidget#tabInstallation, QWidget#tabCables, QWidget#tabPower, QWidget#tabCurrents, QWidget#tabBilling, QWidget#tabCharts, QWidget#tabComparison,
QWidget#currentsHost, QWidget#chartsHost, QWidget#paramsHost, QWidget#comparisonChartHost { background: @surface@; }
QTableView, QTableWidget { background: @surface@; alternate-background-color: @surface_alt@; gridline-color: @border@; border: 1px solid @border@; border-radius: 6px; selection-background-color: @selection@; selection-color: @selection_text@; }
QHeaderView { background: @header_bg@; border: none; }
QHeaderView::section { background: @header_bg@; color: @header_text@; padding: 6px; border: none; border-right: 1px solid @border@; font-weight: 600; }
QTableCornerButton::section { background: @header_bg@; border: none; }
QStatusBar { background: @surface@; color: @muted@; border-top: 1px solid @border@; }
QToolTip { background: @surface@; color: @text@; border: 1px solid @border@; padding: 4px; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 0; }
QScrollBar::handle:vertical { background: @border@; border-radius: 5px; min-height: 24px; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 0; }
QScrollBar::handle:horizontal { background: @border@; border-radius: 5px; min-width: 24px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QMessageBox { background: @bg@; }
"""


def qss(name=None):
    """The application stylesheet for a theme (every @color@ placeholder replaced by the theme's color)."""
    p = palette(name)
    icon = lambda direction: (ICON_DIR / f"arrow_{direction}_{name or _current}.png").as_posix()      # quoted in the stylesheet: paths may contain spaces
    text = QSS.replace("@font@", FONT_FAMILY).replace("@arrow_down@", icon("down")).replace("@arrow_up@", icon("up"))
    for key, value in p.items():
        if isinstance(value, str):
            text = text.replace(f"@{key}@", value)
    return text
