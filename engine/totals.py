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


def live_phases(source):
    """Phases that exist: L1, L2, L3 on a three-phase source, only L1 on a single-phase one."""
    return list(PHASE_ANGLE) if source.phases == 3 else ["L1"]


def circuit_phasors(c, source):
    """Current phasors of ONE circuit: {phase: complex amperes}.

    * An inductive load draws a current that LAGS its voltage by phi.
    * A single-phase circuit loads one phase (L1 on a single-phase source); a three-phase one loads all three equally.
    """
    phi = acos(c.power.cos_phi)
    loaded = live_phases(source) if c.phases == 3 else [c.phase if source.phases == 3 else "L1"]
    return {ph: rect(c.current_a(source), radians(PHASE_ANGLE[ph]) - phi) for ph in loaded}


def capacitor_phasors(qc_kvar, source):
    """A capacitor bank (qc_kvar, split equally over the live phases) draws a current that LEADS the voltage by 90 degrees."""
    live = live_phases(source)
    i_cap = qc_kvar * 1000 / (len(live) * source.v_phase)
    return {ph: rect(i_cap, radians(PHASE_ANGLE[ph]) + pi / 2) for ph in live}


def phase_currents(circuits, source, qc_kvar=0.0):
    """Current phasors {"L1", "L2", "L3", "N"} in amperes: the sum of every circuit (and of the capacitor bank).

    The neutral carries minus the sum of the phase currents (zero if perfectly balanced).
    """
    validate(source, circuits)
    i = {"L1": 0j, "L2": 0j, "L3": 0j}
    for c in circuits:
        for ph, value in circuit_phasors(c, source).items():
            i[ph] += value
    if qc_kvar:
        for ph, value in capacitor_phasors(qc_kvar, source).items():
            i[ph] += value
    i["N"] = -(i["L1"] + i["L2"] + i["L3"])
    return i
