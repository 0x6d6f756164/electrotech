"""One call that runs the whole study. The GUI and demo.py both use it, so there is ONE place to explain."""
from dataclasses import dataclass
from typing import Optional

from engine.billing import BillingResult, compute_billing
from engine.cables import Sizing, size_circuit
from engine.compensation import Compensation, compensate
from engine.installation import Circuit, Conditions, conditions_of, validate
from engine.totals import phase_currents, total_power


@dataclass
class Row:
    circuit: Circuit
    ib: float                   # load current (A)
    sizing: Optional[Sizing]    # None when no standard breaker/cable can handle this circuit
    error: str = ""


@dataclass
class Analysis:
    rows: list                  # one Row per circuit
    totals: dict                # {board name: Power, ..., "ALL": Power}
    compensation: Compensation
    currents_before: dict       # phasors {"L1", "L2", "L3", "N"}
    currents_after: dict
    billing: Optional[BillingResult] = None
    billing_error: str = ""     # why there is no bill (e.g. impossible running hours); the rest of the study still works


def size_row(c, source, defaults):
    ib = c.current_a(source)
    try:
        sizing = size_circuit(ib, c.length_m, c.phases, c.material, c.power.cos_phi,
                              conditions=conditions_of(c, defaults), max_drop_pct=c.max_drop_pct)
        return Row(c, ib, sizing)
    except ValueError as e:                  # e.g. current above the largest breaker
        return Row(c, ib, None, str(e))


def analyze(source, circuits, target_cos=0.95, step_kvar=5.0, defaults=None, tariff=None, transformer=None):
    """defaults = the installation-wide Conditions (ambient temperature, default method and insulation)."""
    validate(source, circuits)
    defaults = defaults or Conditions()
    rows = [size_row(c, source, defaults) for c in circuits]
    totals = {board: total_power(circuits, board) for board in dict.fromkeys(c.board for c in circuits)}
    totals["ALL"] = total_power(circuits)
    comp = compensate(totals["ALL"], target_cos, source, step_kvar)
    result = Analysis(rows, totals, comp,
                      phase_currents(circuits, source),
                      phase_currents(circuits, source, comp.qc_installed_kvar))
    try:
        result.billing = compute_billing(circuits, comp.qc_installed_kvar, tariff, transformer)
    except ValueError as e:
        result.billing_error = str(e)
    return result
