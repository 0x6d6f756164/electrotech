<<<<<<< HEAD
"""Mouse zoom and pan for any matplotlib canvas (no Qt: it only uses matplotlib events, so it is tested with a plain figure).

    mouse wheel          zoom in / out around the pointer
    Ctrl + wheel         zoom horizontally only      (diagrams with equal axes always zoom both ways)
    Shift + wheel        zoom vertically only
    drag with the left button   move the view
    double-click         back to the full view

You can never zoom out beyond the full view (the one drawn when the chart was created), and the view is remembered
per set of axes: when a chart is redrawn its zoom starts again from the full view.
=======
"""Zoom et panoramique à la souris pour tout canevas matplotlib 

    molette souris          zoom avant / arrière centré sur le curseur
    Ctrl + molette         zoom horizontal uniquement  (les diagrammes à axes orthonormés zooment toujours dans les deux axes)
    Maj + molette          zoom vertical uniquement
    glisser bouton gauche  déplacer la vue (panoramique)
    double-clic            retour à la vue initiale
    
>>>>>>> temp-final
"""


class ZoomPan:
<<<<<<< HEAD
    FACTOR = 1.2            # zoom per wheel notch
    MIN_FRACTION = 0.02     # you cannot zoom in beyond 2 % of the full view
=======
    FACTOR = 1.2            # Facteur de zoom par cran de molette
    MIN_FRACTION = 0.02     # Zoom maximal limité à 2 % de l'amplitude initiale
>>>>>>> temp-final

    def __init__(self, canvas):
        self.canvas = canvas
        self.fig = canvas.figure
<<<<<<< HEAD
        self.homes = {}             # axes -> (xlim, ylim) of the full view
        self.drag = None            # (axes, last mouse pixel) while the left button is down
=======
        self.homes = {}             # Correspondance axe -> (xlim, ylim) de la vue initiale
        self.drag = None            # État en cours (axe, position souris en pixels) lorsque le bouton gauche est maintenu
>>>>>>> temp-final
        for name, handler in (("scroll_event", self.on_scroll), ("button_press_event", self.on_press),
                              ("motion_notify_event", self.on_motion), ("button_release_event", self.on_release)):
            canvas.mpl_connect(name, handler)

<<<<<<< HEAD
    # ------------------------------------------------------------ the full view of each axes
    def home(self, ax):
        self.homes = {a: h for a, h in self.homes.items() if a in self.fig.axes}      # forget axes that were redrawn
        return self.homes.setdefault(ax, (ax.get_xlim(), ax.get_ylim()))

    def reset_axes(self, ax):
=======
    # ------------------------------------------------------------ vue initiale de chaque axe
    def home(self, ax):
        # Purge les axes supprimés ou redessinés puis enregistre si besoin les limites initiales de `ax`.
        self.homes = {a: h for a, h in self.homes.items() if a in self.fig.axes}
        return self.homes.setdefault(ax, (ax.get_xlim(), ax.get_ylim()))

    def reset_axes(self, ax):
        # Rétablit les limites initiales enregistrées pour l'axe `ax`.
>>>>>>> temp-final
        xlim, ylim = self.home(ax)
        ax.set_xlim(*xlim)
        ax.set_ylim(*ylim)

    def reset_view(self):
<<<<<<< HEAD
        """Back to the full view on every axes (the 'Réinitialiser la vue' button)."""
=======
        """Rétablit la vue initiale sur tous les axes de la figure (action du bouton « Réinitialiser la vue »)."""
>>>>>>> temp-final
        for ax in self.fig.axes:
            if ax in self.homes:
                self.reset_axes(ax)
        self.canvas.draw_idle()

    # ------------------------------------------------------------ zoom
    def zoomed(self, lim, center, scale, home):
<<<<<<< HEAD
        """New (low, high) after scaling around `center`; never wider than `home`, never narrower than MIN_FRACTION of it."""
=======
        """Calcule les nouvelles bornes (min, max) autour de `center` sans dépasser la vue initiale ni descendre sous MIN_FRACTION."""
>>>>>>> temp-final
        lo, hi = lim
        new = (center + (lo - center) * scale, center + (hi - center) * scale)
        home_range, new_range = abs(home[1] - home[0]), abs(new[1] - new[0])
        if new_range >= home_range:
            return home
        if new_range < self.MIN_FRACTION * home_range:
            return lim
        return new

    def on_scroll(self, event):
<<<<<<< HEAD
=======
        # Applique un zoom centré sur le curseur en respectant les touches de modification et l'aspect des axes.
>>>>>>> temp-final
        ax = event.inaxes
        if ax is None or event.xdata is None:
            return
        step = event.step or (1 if event.button == "up" else -1)
<<<<<<< HEAD
        scale = 1 / self.FACTOR ** step                          # one notch up (step > 0) = zoom in
        home_x, home_y = self.home(ax)
        equal = ax.get_aspect() in ("equal", 1.0)                # a diagram with equal axes must keep its proportions
        key = event.key or ""
        if equal or "shift" not in key:                          # shift = vertical only
            ax.set_xlim(*self.zoomed(ax.get_xlim(), event.xdata, scale, home_x))
        if equal or "control" not in key:                        # ctrl = horizontal only
            ax.set_ylim(*self.zoomed(ax.get_ylim(), event.ydata, scale, home_y))
        self.canvas.draw_idle()

    # ------------------------------------------------------------ pan
    def on_press(self, event):
=======
        scale = 1 / self.FACTOR ** step
        home_x, home_y = self.home(ax)
        # Conserve un zoom identique sur X et Y pour les diagrammes à axes orthonormés afin de préserver les proportions.
        equal = ax.get_aspect() in ("equal", 1.0)
        key = event.key or ""
        if equal or "shift" not in key:
            ax.set_xlim(*self.zoomed(ax.get_xlim(), event.xdata, scale, home_x))
        if equal or "control" not in key:
            ax.set_ylim(*self.zoomed(ax.get_ylim(), event.ydata, scale, home_y))
        self.canvas.draw_idle()

    # ------------------------------------------------------------ panoramique
    def on_press(self, event):
        # Réinitialise l'axe sur double-clic gauche ou démarre un déplacement au clic simple.
>>>>>>> temp-final
        if event.button != 1 or event.inaxes is None:
            return
        self.home(event.inaxes)
        if event.dblclick:
            self.reset_axes(event.inaxes)
            self.canvas.draw_idle()
        else:
            self.drag = (event.inaxes, (event.x, event.y))

    def on_motion(self, event):
<<<<<<< HEAD
=======
        # Décale les limites des axes selon le déplacement du curseur en coordonnées données.
>>>>>>> temp-final
        if self.drag is None or event.x is None:
            return
        ax, (last_x, last_y) = self.drag
        inverse = ax.transData.inverted()
        (x0, y0), (x1, y1) = inverse.transform((last_x, last_y)), inverse.transform((event.x, event.y))
        (left, right), (bottom, top) = ax.get_xlim(), ax.get_ylim()
        ax.set_xlim(left - (x1 - x0), right - (x1 - x0))
        ax.set_ylim(bottom - (y1 - y0), top - (y1 - y0))
        self.drag = (ax, (event.x, event.y))
        self.canvas.draw_idle()

    def on_release(self, event):
<<<<<<< HEAD
        self.drag = None
=======
        # Termine l'opération de panoramique au relâchement du bouton de la souris.
        self.drag = None
>>>>>>> temp-final
