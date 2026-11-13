import matplotlib
matplotlib.use("Agg")
from types import SimpleNamespace
from matplotlib.backend_bases import MouseEvent
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from pytest import approx

from app.project import Project
from engine.installation import PRESETS_DIR
from ui.plots import PhasorPlot
from ui.zoom import ZoomPan


def setup(equal=False):
    fig = Figure(figsize=(6, 4))
    canvas = FigureCanvasAgg(fig)
    ax = fig.add_subplot(1, 1, 1)
    ax.plot([0, 10], [0, 100])
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 100)
    if equal:
        ax.set_aspect("equal")
    canvas.draw()
    return fig, canvas, ax, ZoomPan(canvas)


def at(canvas, ax, name, x, y, **kw):
    px, py = ax.transData.transform((x, y))
    return MouseEvent(name, canvas, px, py, **kw)


def wheel(zp, canvas, ax, x, y, step=1, key=None):
    zp.on_scroll(at(canvas, ax, "scroll_event", x, y, button="up" if step > 0 else "down", step=step, key=key))


def test_zoom_in_keeps_the_point_under_the_mouse_fixed():
    fig, canvas, ax, zp = setup()
    before = ax.transData.transform((4, 30))
    wheel(zp, canvas, ax, 4, 30)
    (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
    assert x0 == approx(4 - 4 / 1.2) and x1 == approx(4 + 6 / 1.2) and y0 == approx(30 - 30 / 1.2) and y1 == approx(30 + 70 / 1.2)
    assert all(abs(a - b) < 1e-6 for a, b in zip(ax.transData.transform((4, 30)), before))          # same pixel under the mouse


def test_you_can_not_zoom_out_beyond_the_full_view_and_zooming_out_undoes_a_move():
    fig, canvas, ax, zp = setup()
    wheel(zp, canvas, ax, 5, 50, step=-3)
    assert ax.get_xlim() == (0, 10) and ax.get_ylim() == (0, 100)
    wheel(zp, canvas, ax, 5, 50, step=2)
    zp.on_press(at(canvas, ax, "button_press_event", 5, 50, button=1))
    zp.on_motion(at(canvas, ax, "motion_notify_event", 7, 50))
    zp.on_release(None)
    wheel(zp, canvas, ax, 5, 50, step=-10)
    assert ax.get_xlim() == (0, 10)


def test_zoom_in_stops_at_two_percent_of_the_full_view():
    fig, canvas, ax, zp = setup()
    for _ in range(60):
        wheel(zp, canvas, ax, 5, 50)
    left, right = ax.get_xlim()
    assert right - left >= 0.02 * 10 - 1e-9 and right - left < 0.05 * 10


def test_ctrl_zooms_horizontally_shift_vertically_and_equal_axes_always_both():
    fig, canvas, ax, zp = setup()
    wheel(zp, canvas, ax, 5, 50, key="control")
    assert ax.get_xlim() != (0, 10) and ax.get_ylim() == (0, 100)
    fig, canvas, ax, zp = setup()
    wheel(zp, canvas, ax, 5, 50, key="shift")
    assert ax.get_xlim() == (0, 10) and ax.get_ylim() != (0, 100)
    fig, canvas, ax, zp = setup(equal=True)
    wheel(zp, canvas, ax, 5, 50, key="control")
    assert ax.get_xlim() != (0, 10) and ax.get_ylim() != (0, 100)


def test_dragging_moves_the_view_and_stops_when_the_button_is_released():
    fig, canvas, ax, zp = setup()
    wheel(zp, canvas, ax, 5, 50, step=3)
    start = ax.get_xlim()
    px, py = ax.transData.transform((5, 50))
    zp.on_press(MouseEvent("button_press_event", canvas, px, py, button=1))
    zp.on_motion(MouseEvent("motion_notify_event", canvas, px + 30, py))
    moved = ax.get_xlim()
    assert moved[0] < start[0] and moved[1] < start[1] and (moved[1] - moved[0]) == approx(start[1] - start[0])    # dragged right: view moves left
    zp.on_release(None)
    zp.on_motion(MouseEvent("motion_notify_event", canvas, px + 80, py))
    assert ax.get_xlim() == moved


def test_double_click_and_the_reset_button_restore_the_full_view():
    fig, canvas, ax, zp = setup()
    wheel(zp, canvas, ax, 3, 20, step=3)
    zp.on_press(at(canvas, ax, "button_press_event", 3, 20, button=1, dblclick=True))
    assert ax.get_xlim() == (0, 10) and ax.get_ylim() == (0, 100)
    wheel(zp, canvas, ax, 3, 20, step=3)
    zp.reset_view()
    assert ax.get_xlim() == (0, 10) and ax.get_ylim() == (0, 100)


def test_events_outside_the_axes_are_ignored():
    fig, canvas, ax, zp = setup()
    zp.on_scroll(MouseEvent("scroll_event", canvas, 1, 1, button="up", step=1))
    zp.on_press(MouseEvent("button_press_event", canvas, 1, 1, button=1))
    assert ax.get_xlim() == (0, 10) and zp.drag is None


def test_an_inverted_axis_keeps_its_orientation():
    fig, canvas, ax, zp = setup()
    ax.invert_yaxis()
    canvas.draw()
    wheel(zp, canvas, ax, 5, 50, step=2)
    bottom, top = ax.get_ylim()
    assert bottom > top and bottom < 100


def test_a_redrawn_chart_starts_again_from_its_new_full_view():
    fig, canvas, ax, zp = setup()
    wheel(zp, canvas, ax, 5, 50, step=3)
    fig.clear()
    ax2 = fig.add_subplot(1, 1, 1)
    ax2.set_xlim(0, 500)
    ax2.set_ylim(0, 20)
    canvas.draw()
    wheel(zp, canvas, ax2, 250, 10, step=-2)                      # zooming out cannot go beyond the NEW full view
    assert ax2.get_xlim() == (0, 500) and list(zp.homes) == [ax2]


def drawn_phasors():
    p = Project()
    p.load(PRESETS_DIR / "data_center.json")
    p.calculate()
    fig = Figure(figsize=(10, 5))
    canvas = FigureCanvasAgg(fig)
    plot = PhasorPlot(fig)
    plot.draw(*p.arrows)
    canvas.draw()
    return canvas, plot


def test_hover_radius_follows_the_visible_area_and_the_tooltip_goes_to_the_side_with_more_room():
    canvas, plot = drawn_phasors()
    left_panel, right_panel = plot.panels
    full = plot.hit_radius(left_panel)
    lo, hi = left_panel.ax.get_xlim()
    left_panel.ax.set_xlim(lo / 2, hi / 2)
    assert plot.hit_radius(left_panel) == approx(full / 2)            # zoomed in 2x: the hit radius halves
    left_panel.ax.set_xlim(lo, hi)
    for panel, expected in ((left_panel, "left"), (right_panel, "right")):          # "left" = box starts at the mouse and goes right
        centre = sum(panel.ax.get_xlim()) / 2
        plot.place_tooltip(panel, "x", SimpleNamespace(xdata=centre, ydata=0.0))
        assert panel.tooltip.get_ha() == expected
    panel = left_panel
    panel.ax.set_xlim(100, 300)                                       # still decided by the room in the figure, not by the data values
    plot.place_tooltip(panel, "x", SimpleNamespace(xdata=280.0, ydata=0.0))
    assert panel.tooltip.get_ha() in ("left", "right")
