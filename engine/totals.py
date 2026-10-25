"""Installation totals: powers, power factor, and phase currents as phasors."""
from cmath import rect
from math import acos, pi, radians

from engine.installation import validate
from engine.loads import Power

# Phase voltages are 120 degrees apart. L1 is the angle reference (0 degrees).
PHASE_ANGLE = {"L1": 0, "L2": -120, "L3": 120}


def total_power(circuits, board=None):
    """Sum P and Q of every circuit (optionally only one board). S is recomputed by Power.__add__."""
    return sum((c.power for c in circuits if board in (None, c.board)), Power(0, 0, 0))


def phase_currents(circuits, source, qc_kvar=0.0):
    """Current phasors {"L1", "L2", "L3", "N"} in amperes (complex numbers: magnitude + angle).

    * An inductive load draws a current that LAGS its voltage by phi.
    * A single-phase circuit loads one phase; a three-phase circuit loads all three equally.
      (On a single-phase SOURCE everything is on L1.)
    * A capacitor bank (qc_kvar, split equally over the live phases) draws a current that LEADS by 90 degrees.
    * The neutral carries minus the sum of the phase currents (zero if perfectly balanced).
    """
    validate(source, circuits)
    live = list(PHASE_ANGLE) if source.phases == 3 else ["L1"]
    i = {"L1": 0j, "L2": 0j, "L3": 0j}
    for c in circuits:
        phi = acos(c.power.cos_phi)
        loaded = live if c.phases == 3 else [c.phase if source.phases == 3 else "L1"]
        for ph in loaded:
            i[ph] += rect(c.current_a(source), radians(PHASE_ANGLE[ph]) - phi)
    if qc_kvar:
        i_cap = qc_kvar * 1000 / (len(live) * source.v_phase)
        for ph in live:
            i[ph] += rect(i_cap, radians(PHASE_ANGLE[ph]) + pi / 2)
    i["N"] = -(i["L1"] + i["L2"] + i["L3"])
    return i
