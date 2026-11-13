import matplotlib
matplotlib.use("Agg")
from matplotlib.colors import to_rgb
from matplotlib.figure import Figure
from pytest import approx

from app.project import Project
from engine.installation import PRESETS_DIR, Circuit, Source
from engine.loads import power_from_s
from ui import theme
from ui.charts import CHART_NAMES, draw_chart


def calculated(circuits=None, source=None):
    p = Project()
    p.load(PRESETS_DIR / "data_center.json")
    if circuits is not None:
        p.circuits[:] = circuits
    if source is not None:
        p.source = source
    p.calculate()
    return p


def drawn(name, project):
    fig = Figure()
    draw_chart(fig, name, project)
    assert len(fig.axes) == 1 and fig.axes[0].get_title()
    return fig.axes[0]


def test_every_chart_draws_without_error_and_has_the_expected_number_of_bars():
    p = calculated()
    counts = {name: len(drawn(name, p).patches) for name in CHART_NAMES}
    assert counts == {"Sections des câbles": 56,            # 28 circuits x (computed, installed)
                      "Chutes de tension": 28,
                      "Puissances par tableau": 15,         # (3 boards + total + total after) x (P, Q, S)
                      "Courants par phase": 8,              # (L1, L2, L3, N) x (before, after)
                      "Facture MT par poste": 8}            # (fixed, energy, losses, reactive) x (before, after)


def test_bar_sizes_are_the_calculated_numbers():
    p = calculated()
    drops = [round(b.get_width(), 6) for b in drawn("Chutes de tension", p).patches]
    assert drops == [round(r.sizing.drop_pct, 6) for r in p.result.rows]
    heights = sorted(round(b.get_height(), 3) for b in drawn("Courants par phase", p).patches)
    expected = sorted(round(abs(c[n]), 3) for c in (p.result.currents_before, p.result.currents_after) for n in ("L1", "L2", "L3", "N"))
    assert heights == expected
    p_bars = [b.get_height() for b in drawn("Puissances par tableau", p).patches][:5]            # the P series: 3 boards, total, total after
    assert p_bars[3] == approx(p.result.totals["ALL"].p_kw) and p_bars[4] == approx(p.result.compensation.after.p_kw)


def test_a_circuit_above_its_voltage_drop_limit_is_drawn_in_red():
    long_line = Circuit("trop long", "B", 1, power_from_s(8.5, 0.95), length_m=3000)
    p = calculated([long_line, Circuit("ok", "B", 1, power_from_s(1, 0.9))])
    colors = [tuple(round(x, 6) for x in b.get_facecolor()[:3]) for b in drawn("Chutes de tension", p).patches]
    assert colors[0] == tuple(round(x, 6) for x in to_rgb(theme.palette()['danger'])) and colors[1] != colors[0]


def test_sections_chart_without_installed_sections_has_one_series():
    p = calculated([Circuit("a", "B", 1, power_from_s(2, 0.9)), Circuit("b", "B", 1, power_from_s(3, 0.9))])
    assert len(drawn("Sections des câbles", p).patches) == 2


def test_currents_chart_of_a_single_phase_source_shows_only_l1_and_neutral():
    p = calculated([Circuit("a", "B", 1, power_from_s(2, 0.9))], Source(phases=1))
    assert len(drawn("Courants par phase", p).patches) == 4


def test_billing_chart_without_a_bill_explains_why_instead_of_crashing():
    circuits = [Circuit("x", "B", 1, power_from_s(2, 0.9), hours_per_month=900, profile="jour")]             # impossible hours
    p = calculated(circuits)
    assert p.result.billing is None
    ax = drawn("Facture MT par poste", p)
    assert any("indisponible" in t.get_text() for t in ax.texts)
