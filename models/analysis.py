"""Un seul appel qui exécute l'ensemble de l'étude."""
from dataclasses import dataclass
from typing import Optional

from models.billing import BillingResult, compute_billing
from models.cables import Sizing, size_circuit
from models.compensation import Compensation, compensate
from models.installation import Circuit, Conditions, conditions_of, validate
from models.totals import phase_currents, total_power


@dataclass
class Row:
    circuit: Circuit
    ib: float                   # Courant d'emploi du circuit (A)
    sizing: Optional[Sizing]    # Résultat de dimensionnement (None si aucun disjoncteur ou câble standard ne convient)
    error: str = ""


@dataclass
class Analysis:
    rows: list                  # Une entrée Row par circuit
    totals: dict                # Bilans de puissance par tableau et au total ({nom_tableau: Power, ..., "ALL": Power})
    compensation: Compensation
    currents_before: dict       # Phaseurs des courants avant compensation ({"L1", "L2", "L3", "N"})
    currents_after: dict
    billing: Optional[BillingResult] = None
    billing_error: str = ""     # Motif d'absence de facture (heures incompatibles, etc.) ; le reste de l'étude reste valide


def size_row(c, source, defaults):
    # Calcule le courant d'emploi puis dimensionne le câble et la protection du circuit.
    ib = c.current_a(source)
    try:
        sizing = size_circuit(ib, c.length_m, c.phases, c.material, c.power.cos_phi,
                              conditions=conditions_of(c, defaults), max_drop_pct=c.max_drop_pct, u0=source.v_phase,
                              min_section=c.min_section_mm2, upstream_pct=c.upstream_drop_pct)
        return Row(c, ib, sizing)
    except ValueError as e:
        # Enregistre l'erreur de dimensionnement (par exemple un courant dépassant le plus gros calibre disponible).
        return Row(c, ib, None, str(e))


def analyze(source, circuits, target_cos=0.95, step_kvar=5.0, defaults=None, tariff=None, transformer=None):
    """Exécute l'étude complète : validation, câbles, bilans de puissance, compensation, courants et facturation."""
    # Vérifie la cohérence de la source et des circuits avant de lancer les calculs.
    validate(source, circuits)
    defaults = defaults or Conditions()

    # Dimensionne chaque circuit individuellement puis calcule les puissances par tableau et globales.
    rows = [size_row(c, source, defaults) for c in circuits]
    totals = {board: total_power(circuits, board) for board in dict.fromkeys(c.board for c in circuits)}
    totals["ALL"] = total_power(circuits)

    # Dimensionne la batterie de condensateurs puis calcule les courants avant et après compensation.
    comp = compensate(totals["ALL"], target_cos, source, step_kvar)
    result = Analysis(rows, totals, comp,
                      phase_currents(circuits, source),
                      phase_currents(circuits, source, comp.qc_installed_kvar))

    # Calcule la facture moyenne tension tout en conservant le reste de l'étude si la facturation échoue.
    try:
        result.billing = compute_billing(circuits, comp.qc_installed_kvar, tariff, transformer)
    except ValueError as e:
        result.billing_error = str(e)
    return result