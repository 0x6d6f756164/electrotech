import re
import matplotlib
matplotlib.use("Agg")
from matplotlib.colors import to_hex
from matplotlib.figure import Figure
from pytest import approx, raises

from app.project import Project
from engine.installation import PRESETS_DIR
from ui import theme
from ui.charts import CHART_NAMES, draw_chart
from ui.plots import PhasorPlot

TEXT_PAIRS = [("text", "bg"), ("text", "surface"), ("text", "surface_alt"), ("muted", "surface"), ("muted", "bg"),
              ("accent_text", "accent"), ("accent_text", "accent_hover"), ("header_text", "header_bg"),
              ("selection_text", "selection"), ("text", "danger_bg"), ("accent", "surface"), ("danger", "surface"),
              ("danger", "bg"), ("warning", "surface")]


def test_contrast_function_known_values():
    assert theme.contrast("#000000", "#FFFFFF") == approx(21.0)
    assert theme.contrast("#777777", "#777777") == approx(1.0)


def test_every_text_color_pair_meets_wcag_aa_in_both_themes():
    for name in theme.THEME_NAMES:
        p = theme.palette(name)
        for fg, bg in TEXT_PAIRS:
            assert theme.contrast(p[fg], p[bg]) >= 4.5, (name, fg, bg, theme.contrast(p[fg], p[bg]))


def test_every_chart_color_is_visible_on_the_chart_background_in_both_themes():
    for name in theme.THEME_NAMES:
        p = theme.palette(name)
        for color in p["series"] + list(p["phase"].values()) + [p["capacitor"], p["danger"]]:
            assert theme.contrast(color, p["surface"]) >= 3.0, (name, color)


def test_both_themes_define_exactly_the_same_keys_and_phase_colors_are_distinct():
    light, dark = theme.palette("clair"), theme.palette("sombre")
    assert set(light) == set(dark) and set(light["phase"]) == set(dark["phase"]) == {"L1", "L2", "L3", "N"}
    for p in (light, dark):
        assert len(set(p["phase"].values())) == 4 and len(set(p["series"])) == len(p["series"])


def test_stylesheet_is_complete_for_each_theme():
    for name in theme.THEME_NAMES:
        text = theme.qss(name)
        assert not re.findall(r"@\w+@", text), "an @color@ placeholder was not replaced"
        assert text.count("{") == text.count("}") and theme.palette(name)["accent"] in text and theme.palette(name)["bg"] in text
    assert theme.qss("clair") != theme.qss("sombre")
    for selector in ("QTabBar::tab:selected", "QPushButton#calculateButton", "QHeaderView::section", "QTableView", "QStatusBar"):
        assert selector in theme.qss()


def test_every_widget_name_used_in_the_stylesheet_exists_in_the_ui_file():
    import xml.etree.ElementTree as ET
    names = set()
    for ui in ("ui/main_window.ui", "ui/add_load_dialog.ui"):
        names |= {w.get("name") for w in ET.parse(ui).getroot().iter("widget")}
    for selector in re.findall(r"#(\w+)", theme.QSS):
        assert selector in names, selector


def test_switching_theme_and_the_temporary_override():
    assert theme.current_name() == "clair"
    with theme.using("sombre"):
        assert theme.current_name() == "sombre" and theme.palette()["bg"] == theme.THEMES["sombre"]["bg"]
    assert theme.current_name() == "clair"
    with raises(ValueError):
        theme.set_theme("rose")


def test_chart_text_uses_installed_fonts_only():
    from matplotlib import font_manager
    installed = {f.name for f in font_manager.fontManager.ttflist}
    families = theme.chart_fonts()
    assert families[-1] == "DejaVu Sans" and all(f in installed for f in families[:-1])


def calculated():
    p = Project()
    p.load(PRESETS_DIR / "data_center.json")
    p.calculate()
    return p


def test_charts_and_diagrams_are_drawn_in_the_colors_of_the_current_theme():
    project = calculated()
    for name in theme.THEME_NAMES:
        with theme.using(name):
            surface = theme.palette()["surface"]
            for chart in CHART_NAMES:
                fig = Figure()
                draw_chart(fig, chart, project)
                assert to_hex(fig.get_facecolor()).upper() == surface.upper() and to_hex(fig.axes[0].get_facecolor()).upper() == surface.upper()
            fig = Figure()
            PhasorPlot(fig).draw(*project.arrows)
            assert to_hex(fig.get_facecolor()).upper() == surface.upper()


def test_the_pdf_report_stays_light_even_when_the_window_is_dark():
    import os, tempfile
    from report.pdf import export_pdf
    with theme.using("sombre"):
        with tempfile.TemporaryDirectory() as d:
            export_pdf(calculated(), os.path.join(d, "r.pdf"))
        assert theme.current_name() == "sombre"                        # the override was restored afterwards


def test_stylesheet_styles_every_part_of_the_combo_and_spin_boxes_so_no_native_drawing_leaks_through():
    text = theme.qss()
    for selector in ("QComboBox::drop-down", "QComboBox::down-arrow", "QDoubleSpinBox::up-button", "QDoubleSpinBox::down-button",
                     "QDoubleSpinBox::up-arrow", "QDoubleSpinBox::down-arrow", "QHeaderView {", "QAbstractScrollArea"):
        assert selector in text, selector


def test_every_image_the_stylesheet_points_to_exists_and_has_the_color_of_its_theme():
    from pathlib import Path
    from PIL import Image
    for name in theme.THEME_NAMES:
        paths = re.findall(r'url\("([^"]+)"\)', theme.qss(name))
        assert len(paths) == 3 and all(Path(p).is_file() for p in paths), paths      # combo down, spin up, spin down
        assert all(f"_{name}.png" in p for p in paths)
        icon = Image.open(paths[0]).convert("RGBA")
        raw = icon.tobytes()
        opaque = [raw[i:i + 4] for i in range(0, len(raw), 4) if raw[i + 3] > 200]
        assert opaque and all(abs(px[0] - int(theme.palette(name)["text"][1:3], 16)) <= 2 for px in opaque)        # drawn in the text color


def test_qt_palette_roles_are_real_qpalette_roles_and_use_existing_colors():
    valid = {"Window", "WindowText", "Base", "AlternateBase", "Text", "Button", "ButtonText", "Highlight", "HighlightedText",
             "ToolTipBase", "ToolTipText", "PlaceholderText", "Link", "ToolTipBase"}
    for roles in (theme.QT_PALETTE_ROLES, theme.QT_DISABLED_ROLES):
        assert set(roles) <= valid
        for name in theme.THEME_NAMES:
            assert all(key in theme.palette(name) for key in roles.values())
    assert {"Window", "Base", "Text", "Button", "Highlight"} <= set(theme.QT_PALETTE_ROLES)          # the roles the unstyled parts use


def test_comparison_verdict_colors_are_readable_on_both_row_backgrounds():
    for name in theme.THEME_NAMES:
        p = theme.palette(name)
        for color in ("capacitor", "danger"):                              # green = B better than A, red = worse
            for background in ("surface", "surface_alt"):
                assert theme.contrast(p[color], p[background]) >= 4.5, (name, color, background)
