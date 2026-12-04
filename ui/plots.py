"""Tracé matplotlib du diagramme vectoriel des courants et info-bulles au survol"""
from cmath import rect
from dataclasses import dataclass
from math import radians

from matplotlib import rc_context

from controllers.phasors import nearest_arrow
from ui import theme

LINE_WIDTH = {"load": 1.3, "capacitor": 1.6, "neutral": 2.2, "total": 2.8}
HOVER_FACTOR = 2.0
# Flèches fines pour les charges afin d'éviter l'encombrement lorsque de nombreux circuits sont chaînés.
ARROW_STYLE = {"load": "->,head_length=0.25,head_width=0.12"}


@dataclass
class Panel:
    ax: object
    arrows: list
    artists: list           # Une annotation matplotlib par flèche, dans le même ordre que `arrows`
    tooltip: object
    threshold: float        # Distance maximale (en ampères) entre le curseur et une flèche pour la sélectionner


class PhasorPlot:
    """Deux diagrammes (avant et après compensation). Chaque courant est représenté par une flèche ; les circuits d'une
    même phase sont mis bout à bout (somme vectorielle graphique), l'extrémité donnant le courant de phase résultant."""

    def __init__(self, fig):
        self.fig = fig
        self.panels = []
        self.hover = None               # Couple (indice_panneau, indice_flèche) survolé, ou None

    # ------------------------------------------------------------ tracé
    def draw(self, before, after):
        # Applique les paramètres graphiques du thème actif (clair ou sombre) pendant le tracé.
        with rc_context(theme.mpl_rc()):
            self._draw(before, after)

    def _draw(self, before, after):
        self.fig.clear()
        self.fig.set_facecolor(theme.palette()["surface"])
        self.panels, self.hover = [], None
        points = [p for arrows in (before, after) for a in arrows for p in (a.start, a.end)]
        # Conserve la même échelle sur les deux diagrammes pour faciliter la comparaison visuelle.
        limit = max((abs(p) for p in points), default=1.0) * 1.2 or 1.0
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
        # Trace le repère complexe, les axes et les directions de référence des tensions simples V1, V2 et V3.
        p = theme.palette()
        ax.set_xlim(-limit, limit)
        ax.set_ylim(-limit, limit)
        ax.set_aspect("equal")
        ax.axhline(0, color=p["border"], lw=0.8)
        ax.axvline(0, color=p["border"], lw=0.8)
        for name, degrees_ in (("V1", 0), ("V2", -120), ("V3", 120)):
            end = rect(0.92 * limit, radians(degrees_))
            ax.plot([0, end.real], [0, end.imag], color=p["muted"], ls=":", lw=1, alpha=0.7)
            ax.text(end.real, end.imag, name, color=p["muted"], fontsize=8)
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("Partie réelle (A)", fontsize=8)
        ax.set_ylabel("Partie imaginaire (A)", fontsize=8)
        ax.tick_params(labelsize=7)

    @staticmethod
    def draw_arrow(ax, a, index):
        # Dessine un vecteur de courant (charge, condensateur, neutre ou résultante de phase) et annote les totaux.
        p = theme.palette()
        color = p["capacitor"] if a.kind == "capacitor" else p["phase"][a.conductor]
        # Alterne légèrement l'opacité des charges successives pour distinguer les segments chaînés.
        alpha = 0.55 if a.kind == "load" and index % 2 else 1.0
        artist = ax.annotate("", xy=(a.end.real, a.end.imag), xytext=(a.start.real, a.start.imag),
                             arrowprops=dict(arrowstyle=ARROW_STYLE.get(a.kind, "->"), color=color, lw=LINE_WIDTH[a.kind], alpha=alpha,
                                             ls="--" if a.kind == "capacitor" else "-", shrinkA=0, shrinkB=0))
        if a.kind in ("total", "neutral"):
            ax.text(a.end.real, a.end.imag, f" {a.conductor} {abs(a.vector):.0f} A", color=color, fontsize=8, va="center")
        return artist

    # ------------------------------------------------------------ souris
    def on_move(self, event):
        """Traite un mouvement de curseur et indique si la figure doit être redessinée."""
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
            # Place le sous-graphe survolé au-dessus afin que son info-bulle ne soit pas masquée par l'autre panneau.
            panel.ax.set_zorder(5 if shown else 0)
            if shown:
                self.place_tooltip(panel, panel.arrows[hit[1]].text, event)
            elif panel.tooltip.get_visible():
                panel.tooltip.set_visible(False)
                changed = True
        # Maintient le redessin pendant le survol d'une flèche pour suivre le déplacement du curseur.
        return changed or hit is not None

    @staticmethod
    def hit_radius(panel):
        """Calcule le rayon de détection (en A) à 1,5 % de la largeur visible afin de rester précis après zoom."""
        left, right = panel.ax.get_xlim()
        return 0.015 * abs(right - left)

    @staticmethod
    def hit_radius(panel):
        """How close (in amperes) the mouse must be to an arrow: 1.5 % of the visible width, so it works when zoomed."""
        left, right = panel.ax.get_xlim()
        return 0.015 * abs(right - left)

    def on_leave(self, event=None):
        """Efface la surbrillance et masque les info-bulles lorsque le curseur quitte la figure."""
        was_active = self.hover is not None
        self.set_highlight(self.hover, False)
        self.hover = None
        for panel in self.panels:
            was_active = was_active or panel.tooltip.get_visible()
            panel.tooltip.set_visible(False)
            panel.ax.set_zorder(0)
        return was_active

    def set_highlight(self, hit, on):
        # Épaissit ou rétablit l'épaisseur de trait de la flèche ciblée.
        if hit is None:
            return
        p, a = hit
        arrow = self.panels[p].arrows[a]
        self.panels[p].artists[a].arrow_patch.set_linewidth(LINE_WIDTH[arrow.kind] * (HOVER_FACTOR if on else 1))

    @staticmethod
    def place_tooltip(panel, text, event):
<<<<<<< HEAD
        """The box goes to the side of the mouse that has more room in the FIGURE (so it never leaves the window),
        wherever the view is zoomed or moved."""
=======
        """Positionne l'info-bulle du côté offrant le plus d'espace dans la figure pour éviter tout rognage."""
>>>>>>> temp-final
        tip = panel.tooltip
        tip.set_text(text)
        tip.xy = (event.xdata, event.ydata)
        pixel_x = panel.ax.transData.transform((event.xdata, event.ydata))[0]
        more_room_on_the_right = pixel_x < panel.ax.figure.bbox.width / 2
        tip.set_position((12 if more_room_on_the_right else -12, 12))
        tip.set_ha("left" if more_room_on_the_right else "right")
<<<<<<< HEAD
        tip.set_visible(True)
=======
        tip.set_visible(True)
>>>>>>> temp-final
