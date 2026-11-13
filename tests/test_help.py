import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

from app.comparison import Slot
from app.fields import FIELDS
from app.help_text import FIELD_HELP, SURFACE_HELP, TOOLTIPS, comparison_hint, help_html, help_sections
from app.load_types import LOAD_TYPES
from app.readers import EXTENSIONS
from app.scenarios import SCENARIOS
from engine.billing import PROFILE_NAMES
from ui import theme

VOID = {"br", "hr", "img"}


class Balanced(HTMLParser):
    """Checks that every opened tag is closed in the right order (a broken guide would render badly in Qt)."""

    def __init__(self):
        super().__init__()
        self.stack, self.problems = [], []

    def handle_starttag(self, tag, attrs):
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            self.problems.append(tag)


def ui_names():
    root = ET.parse("ui/main_window.ui").getroot()
    return {w.get("name") for w in list(root.iter("widget")) + list(root.iter("layout"))}


def tab_titles():
    return [t.find("string").text for t in ET.parse("ui/main_window.ui").getroot().iter("attribute") if t.get("name") == "title"]


def test_the_guide_is_well_formed_html_in_both_themes():
    for name in theme.THEME_NAMES:
        parser = Balanced()
        parser.feed(help_html(theme.palette(name)))
        assert parser.problems == [] and parser.stack == [], (name, parser.problems, parser.stack)
        assert theme.palette(name)["accent"] in help_html(theme.palette(name))


def test_the_table_of_contents_links_to_sections_that_exist():
    html = help_html(theme.palette("clair"))
    anchors = set(re.findall(r'<a name="(\w+)"></a>', html))
    links = re.findall(r'href="#(\w+)"', html)
    assert links and set(links) == anchors and len(anchors) == len(help_sections())


def test_the_guide_mentions_every_tab_every_column_and_everything_the_code_offers():
    html = help_html(theme.palette("clair"))
    titles = [t for t in tab_titles() if t]
    assert len(titles) >= 7
    for title in titles:                                                  # every tab of the window is explained
        assert title in html, title
    for field in FIELDS:
        assert field.header in FIELD_HELP and FIELD_HELP[field.header].rstrip(".") in html, field.header
    for ext in EXTENSIONS + [".json"]:
        assert ext in html, ext
    for label, _ in SCENARIOS.values():
        assert label in html, label
    for t in LOAD_TYPES:
        assert t.label in html, t.label
    for profile in PROFILE_NAMES:
        assert f"<b>{profile}</b>" in html, profile


def test_the_guide_has_no_leftover_python_values_or_placeholders():
    html = help_html(theme.palette("clair"))
    for bad in ("None", "{", "}", "&amp;amp;"):
        assert bad not in html, bad


def test_the_surface_explanation_says_it_is_optional_and_what_it_is_for():
    assert "Facultatif" in SURFACE_HELP and "m²" in SURFACE_HELP and "par m²" in SURFACE_HELP and "inconnue" in SURFACE_HELP
    assert "Surface (facultatif)" in help_html(theme.palette("clair"))


def test_every_tooltip_belongs_to_a_widget_that_exists():
    names = ui_names()
    for name, text in TOOLTIPS.items():
        assert name in names and len(text) > 15, name
    for important in ("useCurrentAButton", "surfaceASpin", "surfaceBSpin", "applyScenarioButton", "calculateButton", "helpButton"):
        assert important in TOOLTIPS


def test_the_comparison_hint_follows_the_steps():
    class P:                                                              # a stand-in for a Slot: only the surface is read
        pass
    a, b = Slot(P(), "A"), Slot(P(), "B")
    assert comparison_hint(None, None).startswith("Étape 1 sur 3")
    assert comparison_hint(a, None).startswith("Étape 2 sur 3")
    assert comparison_hint(None, b).startswith("Choisissez aussi la référence A")
    without = comparison_hint(a, b)
    assert without.startswith("Étape 3 sur 3") and "surface" in without and "Vert" in without
    a.surface_m2, b.surface_m2 = 4000.0, 6000.0
    assert "surface" not in comparison_hint(a, b)                         # nothing more to ask once both are known


def test_the_help_widgets_exist_in_the_ui_file_and_are_styled():
    names = ui_names()
    for name in ("helpButton", "comparisonIntroLabel"):
        assert name in names, name
    for selector in ("QTextBrowser", "QLabel#comparisonIntroLabel"):
        assert selector in theme.qss(), selector
