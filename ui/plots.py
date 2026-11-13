"""Matplotlib drawing of the current diagram + hover tooltips. No Qt here (the window forwards the mouse events),
so it can be tested with a plain matplotlib figure.
"""
from cmath import rect
from dataclasses import dataclass
from math import radians

from matplotlib import rc_context

from app.phasors import nearest_arrow
from ui import theme

LINE_WIDTH = {"load": 1.3, "capacitor": 1.6, "neutral": 2.2, "total": 2.8}
HOVER_FACTOR = 2.0
ARROW_STYLE = {"load": "->,head_length=0.25,head_width=0.12"}              # small heads: many loads are chained


@dataclass
class Panel:
    ax: object
    arrows: list
    artists: list           # one matplotlib annotation per arrow (same order as `arrows`)
    tooltip: object
    threshold: float        # how close (in amperes) the mouse must be to an arrow to select it


class PhasorPlot:
    """Two diagrams (before / after compensation). Each current is an arrow; the circuits of a phase are chained
    head-to-tail, so the end of the chain is the phase current (graphical vector sum)."""

    def __init__(self, fig):
        self.fig = fig
        self.panels = []
        self.hover = None               # (panel index, arrow index) under the mouse, or None

    # ------------------------------------------------------------ drawing
    def draw(self, before, after):
        with rc_context(theme.mpl_rc()):                     # colors of the current theme (light / dark)
            self._draw(before, after)

    def _draw(self, before, after):
        self.fig.clear()
        self.fig.set_facecolor(theme.palette()["surface"])
        self.panels, self.hover = [], None
        points = [p for arrows in (before, after) for a in arrows for p in (a.start, a.end)]
        limit = max((abs(p) for p in points), default=1.0) * 1.2 or 1.0         # same scale on both diagrams
        for k, (title, arrows) in enumerate((("Avant compensation", before), ("Après compensation", after)), start=1):
            ax = self.fig.add_subplot(1, 2, k)
            self.draw_axes(ax, title, limit)
            artists = [self.draw_arrow(ax, a, i) for i, a in enumerate(arrows)]
            p = theme.palette()
            tooltip = ax.annotate("", xy=(0, 0), xytext=(12, 12), textcoords="offset points", fontsize=8, zorder=10,
                                  bbox=dict(boxstyle="round", fc=p["surface"], ec=p["muted"]), visible=False)
            self.panels.append(Panel(ax, arrows, artists, tooltip, 0.03 * limit))
        self.fig.tight_layout()

    @staticmethod
    def draw_axes(ax, title, limit):
        p = theme.palette()
        ax.set_xlim(-limit, limit)
        ax.set_ylim(-limit, limit)
        ax.set_aspect("equal")
        ax.axhline(0, color=p["border"], lw=0.8)
        ax.axvline(0, color=p["border"], lw=0.8)
        for name, degrees_ in (("V1", 0), ("V2", -120), ("V3", 120)):           # voltage references
            end = rect(0.92 * limit, radians(degrees_))
            ax.plot([0, end.real], [0, end.imag], color=p["muted"], ls=":", lw=1, alpha=0.7)
            ax.text(end.real, end.imag, name, color=p["muted"], fontsize=8)
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("Partie réelle (A)", fontsize=8)
        ax.set_ylabel("Partie imaginaire (A)", fontsize=8)
        ax.tick_params(labelsize=7)

    @staticmethod
    def draw_arrow(ax, a, index):
        p = theme.palette()
        color = p["capacitor"] if a.kind == "capacitor" else p["phase"][a.conductor]
        alpha = 0.55 if a.kind == "load" and index % 2 else 1.0                  # alternate shades to tell chained loads apart
        artist = ax.annotate("", xy=(a.end.real, a.end.imag), xytext=(a.start.real, a.start.imag),
                             arrowprops=dict(arrowstyle=ARROW_STYLE.get(a.kind, "->"), color=color, lw=LINE_WIDTH[a.kind], alpha=alpha,
                                             ls="--" if a.kind == "capacitor" else "-", shrinkA=0, shrinkB=0))
        if a.kind in ("total", "neutral"):
            ax.text(a.end.real, a.end.imag, f" {a.conductor} {abs(a.vector):.0f} A", color=color, fontsize=8, va="center")
        return artist

    # ------------------------------------------------------------ mouse
    def on_move(self, event):
        """Call with every mouse-move event. Returns True when the figure must be redrawn."""
        hit = None
        if event.inaxes is not None and event.xdata is not None:
            for p, panel in enumerate(self.panels):
                if panel.ax is event.inaxes:
                    a = nearest_arrow(panel.arrows, complex(event.xdata, event.ydata), self.hit_radius(panel))
                    hit = None if a is None else (p, a)
        changed = hit != self.hover
        if changed:
            self.set_highlight(self.hover, False)
            self.set_highlight(hit, True)
            self.hover = hit
        for p, panel in enumerate(self.panels):
            shown = hit is not None and hit[0] == p
            panel.ax.set_zorder(5 if shown else 0)
            if shown:
                self.place_tooltip(panel, panel.arrows[hit[1]].text, event)
            elif panel.tooltip.get_visible():
                panel.tooltip.set_visible(False)
                changed = True
        return changed or hit is not None                # the tooltip follows the mouse while it is over an arrow

    @staticmethod
    def hit_radius(panel):
        """How close (in amperes) the mouse must be to an arrow: 1.5 % of the visible width, so it works when zoomed."""
        left, right = panel.ax.get_xlim()
        return 0.015 * abs(right - left)

    def on_leave(self, event=None):
        """The mouse left the figure."""
        was_active = self.hover is not None
        self.set_highlight(self.hover, False)
        self.hover = None
        for panel in self.panels:
            was_active = was_active or panel.tooltip.get_visible()
            panel.tooltip.set_visible(False)
            panel.ax.set_zorder(0)
        return was_active

    def set_highlight(self, hit, on):
        if hit is None:
            return
        p, a = hit
        arrow = self.panels[p].arrows[a]
        self.panels[p].artists[a].arrow_patch.set_linewidth(LINE_WIDTH[arrow.kind] * (HOVER_FACTOR if on else 1))

    @staticmethod
    def place_tooltip(panel, text, event):
        """The box goes to the side of the mouse that has more room in the FIGURE (so it never leaves the window),
        wherever the view is zoomed or moved."""
        tip = panel.tooltip
        tip.set_text(text)
        tip.xy = (event.xdata, event.ydata)
        pixel_x = panel.ax.transData.transform((event.xdata, event.ydata))[0]
        more_room_on_the_right = pixel_x < panel.ax.figure.bbox.width / 2
        tip.set_position((12 if more_room_on_the_right else -12, 12))
        tip.set_ha("left" if more_room_on_the_right else "right")
        tip.set_visible(True)
