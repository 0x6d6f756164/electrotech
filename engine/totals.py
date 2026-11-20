"""Totaux de l'installation : puissances, facteur de puissance et courants de phase sous forme de phaseurs."""
from cmath import rect
from math import acos, pi, radians

from engine.installation import validate
from engine.loads import Power

# Les tensions simples sont déphasées de 120° entre elles ; L1 sert de référence d'angle (0°).
PHASE_ANGLE = {"L1": 0, "L2": -120, "L3": 120}


def total_power(circuits, board=None):
    """Calcule la somme des puissances actives et réactives des circuits (éventuellement sur un seul tableau), S étant recalculée."""
    return sum((c.power for c in circuits if board in (None, c.board)), Power(0, 0, 0))


def live_phases(source):
    """Retourne les phases actives disponibles : L1, L2, L3 en triphasé, ou L1 uniquement en monophasé."""
    return list(PHASE_ANGLE) if source.phases == 3 else ["L1"]


def circuit_phasors(c, source):
    """Calcule les phaseurs de courant d'un circuit ({phase: courant_complexe_en_A}).

    - Une charge inductive présente un courant en retard d'un angle phi sur la tension de phase.
    - Un circuit monophasé charge une seule phase (L1 sur source monophasée), un circuit triphasé charge les trois phases de façon équilibrée.
    """
    phi = acos(c.power.cos_phi)
    loaded = live_phases(source) if c.phases == 3 else [c.phase if source.phases == 3 else "L1"]
    # Soustrait phi à l'angle de tension de référence pour traduire le retard inductif du courant.
    return {ph: rect(c.current_a(source), radians(PHASE_ANGLE[ph]) - phi) for ph in loaded}


def capacitor_phasors(qc_kvar, source):
    """Calcule les phaseurs de courant d'une batterie de condensateurs (répartie également sur les phases actives, en avance de 90°)."""
    live = live_phases(source)
    i_cap = qc_kvar * 1000 / (len(live) * source.v_phase)
    # Ajoute +90° (+pi/2 rad) à la tension de chaque phase pour représenter l'avance du courant capacitif.
    return {ph: rect(i_cap, radians(PHASE_ANGLE[ph]) + pi / 2) for ph in live}


def phase_currents(circuits, source, qc_kvar=0.0):
    """Calcule les phaseurs de courant {"L1", "L2", "L3", "N"} en ampères en sommant les circuits et la batterie éventuelle.

    Le courant de neutre correspond à l'opposé de la somme vectorielle des courants de phase (nul en équilibre parfait).
    """
    validate(source, circuits)
    i = {"L1": 0j, "L2": 0j, "L3": 0j}
    # Cumule la contribution vectorielle de chaque circuit sur ses phases d'alimentation.
    for c in circuits:
        for ph, value in circuit_phasors(c, source).items():
            i[ph] += value
    # Ajoute la contribution capacitive de la batterie de condensateurs lorsqu'elle est active.
    if qc_kvar:
        for ph, value in capacitor_phasors(qc_kvar, source).items():
            i[ph] += value
    # Déduit le courant de neutre par loi des nœuds sur les trois conducteurs de phase.
    i["N"] = -(i["L1"] + i["L2"] + i["L3"])
    return i