import matplotlib
matplotlib.use("Agg")
from matplotlib.backend_bases import MouseEvent
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from pytest import approx

from app.phasors import build_arrows, distance_to_segment, nearest_arrow
from app.project import Project
from engine.installation import PRESETS_DIR, Circuit, Source
from engine.loads import power_from_p
from engine.totals import circuit_phasors, phase_currents
from ui.plots import PhasorPlot


def calculated():
    p = Project()
    p.load(PRESETS_DIR / "data_center.json")
    p.calculate()
    return p


def test_circuit_phasors_three_phase_vs_single_phase():
    three = circuit_phasors(Circuit("t", "B", 3, power_from_p(30, 0.8)), Source())
    assert set(three) == {"L1", "L2", "L3"} and abs(three["L1"]) == approx(abs(three["L2"]))
    one = circuit_phasors(Circuit("o", "B", 1, power_from_p(2.3, 1.0), phase="L3"), Source())
    assert list(one) == ["L3"] and abs(one["L3"]) == approx(10.0)
    assert list(circuit_phasors(Circuit("o", "B", 1, power_from_p(2.3, 1.0), phase="L3"), Source(phases=1))) == ["L1"]


def test_the_chain_of_each_phase_ends_on_the_phase_current():
    p = calculated()
    for arrows, currents in zip(p.arrows, (p.result.currents_before, p.result.currents_after)):
        for ph in ("L1", "L2", "L3"):
            chain = [a for a in arrows if a.conductor == ph and a.kind in ("load", "capacitor")]
            total = next(a for a in arrows if a.conductor == ph and a.kind == "total")
            assert chain[-1].end == approx(currents[ph]) and total.end == approx(currents[ph])
            assert chain[0].start == 0


def test_capacitor_arrows_only_after_compensation_and_loads_are_all_there():
    before, after = calculated().arrows
    assert not [a for a in before if a.kind == "capacitor"] and len([a for a in after if a.kind == "capacitor"]) == 3
    loads_on_l1 = [a for a in before if a.conductor == "L1" and a.kind == "load"]
    assert len(loads_on_l1) > 10                   # the three-phase CLIM circuits + many single-phase ones


def test_neutral_arrow_matches_the_neutral_current():
    p = calculated()
    neutral = next(a for a in p.arrows[0] if a.kind == "neutral")
    assert neutral.vector == approx(p.result.currents_before["N"]) and "Neutre" in neutral.text


def test_tooltip_texts_contain_the_useful_numbers():
    before, _ = calculated().arrows
    pdu = next(a for a in before if a.label == "PDU 1.1")
    assert "PDU 1.1" in pdu.text and "cos φ = 0.95" in pdu.text and "Part du courant de L1" in pdu.text
    total = next(a for a in before if a.kind == "total" and a.conductor == "L1")
    assert "Courant de ligne L1" in total.text and "Écart à la moyenne" in total.text


def test_single_phase_source_has_only_l1():
    src = Source(phases=1)
    circuits = [Circuit("a", "B", 1, power_from_p(2.3, 1.0))]
    arrows = build_arrows(circuits, src, phase_currents(circuits, src))
    assert {a.conductor for a in arrows} == {"L1", "N"}


# ---- geometry
def test_distance_to_segment():
    assert distance_to_segment(1 + 1j, 0j, 2 + 0j) == approx(1.0)          # perpendicular
    assert distance_to_segment(3 + 0j, 0j, 2 + 0j) == approx(1.0)          # beyond the end: distance to the end point
    assert distance_to_segment(1 + 1j, 0j, 0j) == approx(abs(1 + 1j))      # zero-length arrow


def test_nearest_arrow_prefers_a_load_over_the_total_and_respects_the_threshold():
    before, _ = calculated().arrows
    load = next(a for a in before if a.kind == "load")
    index = nearest_arrow(before, (load.start + load.end) / 2, 1.0)
    assert before[index].kind == "load"
    assert nearest_arrow(before, 10_000 + 0j, 1.0) is None


# ---- the real matplotlib figure, with real mouse events
def hover_figure():
    p = calculated()
    fig = Figure(figsize=(10, 5))
    canvas = FigureCanvasAgg(fig)
    plot = PhasorPlot(fig)
    plot.draw(*p.arrows)
    canvas.draw()                                        # needed so the coordinate transforms exist
    return p, plot, canvas


def mouse_at(canvas, ax, point):
    x, y = ax.transData.transform((point.real, point.imag))
    return MouseEvent("motion_notify_event", canvas, x, y)


def test_hovering_a_load_shows_its_tooltip_and_leaving_hides_it():
    p, plot, canvas = hover_figure()
    panel = plot.panels[0]
    pdu = next(i for i, a in enumerate(panel.arrows) if a.label == "PDU 3.1")
    a = panel.arrows[pdu]
    assert plot.on_move(mouse_at(canvas, panel.ax, (a.start + a.end) / 2)) is True
    assert plot.hover == (0, pdu) and panel.tooltip.get_visible() and "PDU 3.1" in panel.tooltip.get_text()
    assert panel.ax.get_zorder() > plot.panels[1].ax.get_zorder()             # drawn on top of the other diagram
    far = complex(-0.9 * panel.ax.get_xlim()[1], 0.9 * panel.ax.get_ylim()[0])
    assert plot.on_move(mouse_at(canvas, panel.ax, far)) is True              # leaving the arrow: needs a redraw to hide it
    assert plot.hover is None and not panel.tooltip.get_visible()
    assert plot.on_move(mouse_at(canvas, panel.ax, far)) is False             # nothing changes: no redraw


def test_hovering_the_second_diagram_and_the_figure_leave_event():
    p, plot, canvas = hover_figure()
    panel = plot.panels[1]
    cap = next(i for i, a in enumerate(panel.arrows) if a.kind == "capacitor")
    a = panel.arrows[cap]
    plot.on_move(mouse_at(canvas, panel.ax, (a.start + a.end) / 2))
    assert plot.hover == (1, cap) and "Batterie" in panel.tooltip.get_text() and not plot.panels[0].tooltip.get_visible()
    assert plot.on_leave() is True and plot.hover is None and not panel.tooltip.get_visible()
    assert plot.on_leave() is False
