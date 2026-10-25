"""Matplotlib drawing only (no Qt here), so it can be tested without a window."""
from cmath import phase

COLORS = {"L1": "tab:brown", "L2": "black", "L3": "tab:red", "N": "tab:blue"}


def draw_phasors(fig, before, after):
    """Two polar diagrams side by side: phase currents before and after compensation.

    Each current is an arrow: its LENGTH is the magnitude (A), its ANGLE is the phase shift.
    """
    fig.clear()
    rmax = max(abs(v) for d in (before, after) for v in d.values()) * 1.25 or 1     # same scale on both plots
    for k, (title, currents) in enumerate((("Avant compensation", before), ("Après compensation", after)), start=1):
        ax = fig.add_subplot(1, 2, k, projection="polar")
        ax.set_title(title, fontsize=10)
        ax.set_ylim(0, rmax)
        for name, value in currents.items():
            if abs(value) < 0.01:                       # nothing to draw (e.g. neutral of a balanced load)
                continue
            ax.annotate("", xy=(phase(value), abs(value)), xytext=(0, 0),
                        arrowprops=dict(arrowstyle="->", color=COLORS[name], lw=2))
            ax.text(phase(value), abs(value) * 1.08, f"{name} {abs(value):.0f} A",
                    color=COLORS[name], ha="center", va="center", fontsize=8)
    fig.tight_layout()
