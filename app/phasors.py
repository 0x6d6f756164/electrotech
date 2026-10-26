"""What the current diagram shows: one arrow per circuit, chained head-to-tail on each phase.

Chaining is the graphical vector sum: the end of the last arrow of a phase IS the phase current. The tooltip text
and the hover geometry are here (no Qt, no matplotlib) so they can be tested directly; ui/plots.py only draws.
"""
from cmath import phase as angle_of
from dataclasses import dataclass
from math import acos, degrees

from engine.totals import PHASE_ANGLE, capacitor_phasors, circuit_phasors, live_phases


@dataclass(frozen=True)
class Arrow:
    label: str
    conductor: str      # "L1", "L2", "L3" or "N"
    start: complex      # where the arrow begins (the end of the previous one in the chain), in amperes
    vector: complex     # the current phasor itself
    kind: str           # "load", "capacitor", "total" (a phase current) or "neutral"
    text: str           # shown when the mouse is over it

    @property
    def end(self):
        return self.start + self.vector


def deg(value):
    return degrees(angle_of(value))


def build_arrows(circuits, source, currents, qc_kvar=0.0):
    """Arrows for one diagram. `currents` = the phase_currents() result for the same situation (with or without the bank)."""
    live = live_phases(source)
    per_circuit = [(c, circuit_phasors(c, source)) for c in circuits]
    mean = sum(abs(currents[ph]) for ph in live) / len(live)
    arrows = []
    for ph in live:
        loads = [(c, p[ph]) for c, p in per_circuit if ph in p]
        modulus_sum = sum(abs(i) for _, i in loads) or 1.0
        position = 0j
        for c, i in loads:
            arrows.append(Arrow(c.name, ph, position, i, "load", load_text(c, ph, i, abs(i) / modulus_sum)))
            position += i
        if qc_kvar:
            i_cap = capacitor_phasors(qc_kvar, source)[ph]
            arrows.append(Arrow("Batterie de condensateurs", ph, position, i_cap, "capacitor",
                                f"Batterie de condensateurs : {qc_kvar:.0f} kvar\n{abs(i_cap):.1f} A par phase, "
                                f"en avance de 90° sur la tension de {ph}"))
        if loads or qc_kvar:
            gap = f"\nÉcart à la moyenne des phases : {100 * (abs(currents[ph]) / mean - 1):+.0f} %" if len(live) > 1 and mean else ""
            arrows.append(Arrow(ph, ph, 0j, currents[ph], "total",
                                f"Courant de ligne {ph} : {abs(currents[ph]):.1f} A ∠ {deg(currents[ph]):.0f}°\n"
                                f"Somme de {len(loads)} circuit(s){' + batterie' if qc_kvar else ''}{gap}"))
    if abs(currents["N"]) > 0.01:
        arrows.append(Arrow("N", "N", 0j, currents["N"], "neutral",
                            f"Neutre : {abs(currents['N']):.1f} A\n= −(I1 + I2 + I3), nul si les phases sont équilibrées"))
    return arrows


def load_text(c, ph, i, share):
    lines = [c.name, f"Phase {ph} : {abs(i):.1f} A ∠ {deg(i):.0f}° (référence : tension de L1)",
             f"cos φ = {c.power.cos_phi:.2f} : courant en retard de {degrees(acos(c.power.cos_phi)):.0f}° sur la tension",
             f"Part du courant de {ph} : {100 * share:.0f} % (somme des modules)"]
    if c.phases == 3:
        lines.insert(2, "Circuit triphasé : même courant sur L1, L2 et L3")
    return "\n".join(lines)


# ---------------------------------------------------------------- hover geometry
PRIORITY = {"load": 0, "capacitor": 1, "neutral": 2, "total": 3}      # when several arrows are under the mouse, loads win


def distance_to_segment(p, a, b):
    """Distance from point p to the segment a-b (all complex numbers)."""
    ab = b - a
    if ab == 0:
        return abs(p - a)
    t = max(0.0, min(1.0, ((p - a) * ab.conjugate()).real / abs(ab) ** 2))
    return abs(p - (a + t * ab))


def nearest_arrow(arrows, point, threshold):
    """Index of the arrow under `point` (within `threshold` amperes), or None.

    The closest arrow wins. When several are almost equally close (for example a load segment lying on the
    straight line of its phase total), the PRIORITY order decides: loads before totals.
    """
    close = [(index, distance_to_segment(point, a.start, a.end)) for index, a in enumerate(arrows)]
    close = [(index, d) for index, d in close if d <= threshold]
    if not close:
        return None
    best = min(d for _, d in close)
    near_best = [(PRIORITY[arrows[index].kind], d, index) for index, d in close if d <= best + 0.1 * threshold]
    return min(near_best)[2]
