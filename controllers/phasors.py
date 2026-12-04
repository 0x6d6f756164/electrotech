"""Décrit ce qu'affiche le diagramme des courants : une flèche par circuit, mises bout à bout sur chaque phase.

L'enchaînement correspond à la somme vectorielle graphique : l'extrémité de la dernière flèche d'une phase
DONNE le courant de phase. Le texte d'info-bulle et la géométrie de survol sont placés ici
"""
from cmath import phase as angle_of
from dataclasses import dataclass
from math import acos, degrees

from models.totals import capacitor_phasors, circuit_phasors, live_phases


@dataclass(frozen=True)
class Arrow:
    label: str
    conductor: str      # Conducteur concerné ("L1", "L2", "L3" ou "N")
    start: complex      # Point de départ de la flèche (fin de la précédente dans la chaîne), en ampères
    vector: complex     # Phaseur du courant représenté par la flèche
    kind: str           # Type de flèche ("load", "capacitor", "total" pour un courant de phase, ou "neutral")
    text: str           # Texte affiché au survol de la souris

    @property
    def end(self):
        # Calcule l'extrémité de la flèche à partir de son origine et de son vecteur.
        return self.start + self.vector


def deg(value):
    # Convertit l'angle d'un nombre complexe de radians en degrés.
    return degrees(angle_of(value))


def build_arrows(circuits, source, currents, qc_kvar=0.0):
    """Construit les flèches d'un diagramme à partir des courants calculés (avec ou sans batterie)."""
    live = live_phases(source)
    # Calcule les phaseurs de courant de chaque circuit une seule fois.
    per_circuit = [(c, circuit_phasors(c, source)) for c in circuits]
    mean = sum(abs(currents[ph]) for ph in live) / len(live)
    arrows = []

    for ph in live:
        # Rassemble les contributions des circuits présents sur la phase courante.
        loads = [(c, p[ph]) for c, p in per_circuit if ph in p]
        modulus_sum = sum(abs(i) for _, i in loads) or 1.0
        position = 0j
        # Chaîne les flèches des charges bout à bout en faisant avancer la position courante.
        for c, i in loads:
            arrows.append(Arrow(c.name, ph, position, i, "load", load_text(c, ph, i, abs(i) / modulus_sum)))
            position += i
        # Ajoute la flèche de courant réactif de la batterie de condensateurs à la suite des charges.
        if qc_kvar:
            i_cap = capacitor_phasors(qc_kvar, source)[ph]
            arrows.append(Arrow("Batterie de condensateurs", ph, position, i_cap, "capacitor",
                                f"Batterie de condensateurs : {qc_kvar:.0f} kvar\n{abs(i_cap):.1f} A par phase, "
                                f"en avance de 90° sur la tension de {ph}"))
        # Ajoute la flèche résultante du courant de ligne sur la phase s'il y a au moins une contribution.
        if loads or qc_kvar:
            gap = f"\nÉcart à la moyenne des phases : {100 * (abs(currents[ph]) / mean - 1):+.0f} %" if len(live) > 1 and mean else ""
            arrows.append(Arrow(ph, ph, 0j, currents[ph], "total",
                                f"Courant de ligne {ph} : {abs(currents[ph]):.1f} A ∠ {deg(currents[ph]):.0f}°\n"
                                f"Somme de {len(loads)} circuit(s){' + batterie' if qc_kvar else ''}{gap}"))

    # Ajoute la flèche du courant de neutre lorsqu'il n'est pas nul.
    if abs(currents["N"]) > 0.01:
        arrows.append(Arrow("N", "N", 0j, currents["N"], "neutral",
                            f"Neutre : {abs(currents['N']):.1f} A\n= −(I1 + I2 + I3), nul si les phases sont équilibrées"))
    return arrows


def load_text(c, ph, i, share):
    # Compose les lignes descriptives affichées lorsqu'on survole la flèche d'un circuit.
    lines = [c.name, f"Phase {ph} : {abs(i):.1f} A ∠ {deg(i):.0f}° (référence : tension de L1)",
             f"cos φ = {c.power.cos_phi:.2f} : courant en retard de {degrees(acos(c.power.cos_phi)):.0f}° sur la tension",
             f"Part du courant de {ph} : {100 * share:.0f} % (somme des modules)"]
    if c.phases == 3:
        lines.insert(2, "Circuit triphasé : même courant sur L1, L2 et L3")
    return "\n".join(lines)


# ---------------------------------------------------------------- géométrie de survol
# Donne la priorité aux charges lorsque plusieurs flèches se superposent sous le curseur.
PRIORITY = {"load": 0, "capacitor": 1, "neutral": 2, "total": 3}


def distance_to_segment(p, a, b):
    """Calcule la distance entre le point p et le segment [a, b] dans le plan complexe."""
    ab = b - a
    if ab == 0:
        return abs(p - a)
    # Projette p sur le segment en bornant le paramètre t entre 0 et 1.
    t = max(0.0, min(1.0, ((p - a) * ab.conjugate()).real / abs(ab) ** 2))
    return abs(p - (a + t * ab))


def nearest_arrow(arrows, point, threshold):
    """Retourne l'indice de la flèche sous `point` (à moins de `threshold` ampères), ou None.

    La flèche la plus proche l'emporte ; à distance quasi égale, PRIORITY départage (charges avant totaux).
    """
    # Calcule la distance au pointeur pour chaque flèche et ne garde que celles dans le seuil.
    close = [(index, distance_to_segment(point, a.start, a.end)) for index, a in enumerate(arrows)]
    close = [(index, d) for index, d in close if d <= threshold]
    if not close:
        return None
    best = min(d for _, d in close)
    # Regroupe les flèches presque à égalité puis sélectionne celle de plus haute priorité.
    near_best = [(PRIORITY[arrows[index].kind], d, index) for index, d in close if d <= best + 0.1 * threshold]
    return min(near_best)[2]