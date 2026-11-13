"""Compare two calculated installations (A and B): the same indicators for each, then the difference.

A and B can be two files (a data center and a mall), or an installation and a SCENARIO made from it (see app/scenarios.py).
Pure Python, no Qt. Indicators that depend on the floor area (W/m2...) only exist when the area is known for that installation.
"""
from dataclasses import dataclass
from typing import Optional

from engine.billing import MONTHS_PER_SEASON


@dataclass(frozen=True)
class Indicator:
    key: str
    label: str
    unit: str
    decimals: int
    better: Optional[str]       # "lower" or "higher" when one direction is clearly better, None when it is just information
    group: str


INDICATORS = (
    Indicator("n_circuits", "Nombre de circuits", "", 0, None, "Installation"),
    Indicator("p_kw", "Puissance active totale", "kW", 1, None, "Puissances"),
    Indicator("q_kvar", "Puissance réactive totale", "kvar", 1, None, "Puissances"),
    Indicator("s_kva", "Puissance apparente totale", "kVA", 1, None, "Puissances"),
    Indicator("cos_before", "cos φ avant compensation", "", 3, "higher", "Puissances"),
    Indicator("cos_after", "cos φ après compensation", "", 3, "higher", "Puissances"),
    Indicator("qc_bank", "Batterie de condensateurs", "kvar", 0, "lower", "Puissances"),
    Indicator("i_max", "Courant de phase maximal", "A", 1, "lower", "Courants"),
    Indicator("i_neutral", "Courant de neutre", "A", 1, "lower", "Courants"),
    Indicator("spread", "Écart entre phases", "A", 1, "lower", "Courants"),
    Indicator("spread_pct", "Déséquilibre des phases", "%", 1, "lower", "Courants"),
    Indicator("failing", "Circuits non conformes", "", 0, "lower", "Câbles"),
    Indicator("drop_max", "Chute de tension maximale", "%", 2, "lower", "Câbles"),
    Indicator("drop_mean", "Chute de tension moyenne", "%", 2, "lower", "Câbles"),
    Indicator("section_mean", "Section moyenne calculée", "mm²", 1, None, "Câbles"),
    Indicator("conductor_volume", "Volume de conducteurs", "dm³", 1, None, "Câbles"),
    Indicator("oversize", "Surdimensionnement moyen (installé / calculé)", "×", 2, None, "Câbles"),
    Indicator("annual_kwh", "Énergie annuelle (charges + pertes)", "kWh", 0, None, "Facture"),
    Indicator("annual_before", "Facture annuelle TTC sans compensation", "DH", 0, "lower", "Facture"),
    Indicator("annual_after", "Facture annuelle TTC avec compensation", "DH", 0, "lower", "Facture"),
    Indicator("saving", "Économie annuelle due à la compensation", "DH", 0, "higher", "Facture"),
    Indicator("cost_kwh", "Coût moyen du kWh", "DH/kWh", 3, "lower", "Facture"),
    Indicator("losses_pct", "Pertes du transformateur", "% de l'énergie", 2, "lower", "Facture"),
    Indicator("reactive_year", "Énergie réactive facturée par an", "DH", 0, "lower", "Facture"),
    Indicator("w_m2", "Puissance active par m²", "W/m²", 1, None, "Par m²"),
    Indicator("kwh_m2", "Énergie annuelle par m²", "kWh/m²/an", 1, None, "Par m²"),
    Indicator("cost_m2", "Facture annuelle par m²", "DH/m²/an", 1, "lower", "Par m²"),
)
BY_KEY = {i.key: i for i in INDICATORS}


@dataclass
class Slot:
    """One side of the comparison: a calculated project (a private copy), a display name and the floor area (None = unknown)."""
    project: object
    name: str
    surface_m2: Optional[float] = None


def indicator_values(project, surface_m2=None):
    """{indicator key: number or None} for a project whose result is calculated."""
    r, source = project.result, project.source
    total, comp = r.totals["ALL"], r.compensation
    live = ["L1", "L2", "L3"] if source.phases == 3 else ["L1"]
    magnitudes = [abs(r.currents_after[ph]) for ph in live]
    spread, mean = max(magnitudes) - min(magnitudes), sum(magnitudes) / len(magnitudes)
    sized = [row for row in r.rows if row.sizing]
    ratios = [row.circuit.installed_section_mm2 / row.sizing.section_mm2 for row in sized if row.circuit.installed_section_mm2]
    values = {
        "n_circuits": len(r.rows), "p_kw": total.p_kw, "q_kvar": total.q_kvar, "s_kva": total.s_kva,
        "cos_before": total.cos_phi, "cos_after": comp.after.cos_phi, "qc_bank": comp.qc_installed_kvar,
        "i_max": max(magnitudes), "i_neutral": abs(r.currents_after["N"]), "spread": spread, "spread_pct": 100 * spread / mean if mean else 0.0,
        "failing": sum(1 for row in r.rows if row.sizing is None or not row.sizing.ok),
        "drop_max": max((row.sizing.drop_pct for row in sized), default=None),
        "drop_mean": sum(row.sizing.drop_pct for row in sized) / len(sized) if sized else None,
        "section_mean": sum(row.sizing.section_mm2 for row in sized) / len(sized) if sized else None,
        "conductor_volume": sum(row.sizing.section_mm2 * row.circuit.length_m * (4 if row.circuit.phases == 3 else 2) for row in sized) / 1000 if sized else None,
        "oversize": sum(ratios) / len(ratios) if ratios else None,
    }
    b = r.billing
    values.update({k: None for k in ("annual_kwh", "annual_before", "annual_after", "saving", "cost_kwh", "losses_pct", "reactive_year")})
    if b is not None:
        load_kwh = MONTHS_PER_SEASON * sum(sum(bill.kwh_load.values()) for bill in b.after.values())
        loss_kwh = MONTHS_PER_SEASON * sum(sum(bill.kwh_loss.values()) for bill in b.after.values())
        values.update({"annual_kwh": load_kwh + loss_kwh, "annual_before": b.annual_ttc("before"), "annual_after": b.annual_ttc("after"),
                       "saving": b.saving_year_ttc, "cost_kwh": b.annual_ttc("after") / (load_kwh + loss_kwh) if load_kwh + loss_kwh else None,
                       "losses_pct": 100 * loss_kwh / load_kwh if load_kwh else None,
                       "reactive_year": MONTHS_PER_SEASON * sum(bill.reactive_dh for bill in b.after.values())})
    values.update({"w_m2": None, "kwh_m2": None, "cost_m2": None})
    if surface_m2 and surface_m2 > 0:
        values["w_m2"] = total.p_kw * 1000 / surface_m2
        if values["annual_kwh"] is not None:
            values["kwh_m2"] = values["annual_kwh"] / surface_m2
            values["cost_m2"] = values["annual_after"] / surface_m2
    return values


@dataclass(frozen=True)
class Row:
    indicator: Indicator
    a: Optional[float]
    b: Optional[float]
    delta: Optional[float]          # B - A
    pct: Optional[float]            # delta in % of A (None when A is 0 or unknown)
    verdict: Optional[str]          # "better", "worse" (for B, when the indicator has a direction), "same" or None


def compare_values(a, b, tolerance=0.005):
    """Rows for every indicator that at least one side has. Differences smaller than 0.5 % count as 'same'."""
    rows = []
    for ind in INDICATORS:
        va, vb = a.get(ind.key), b.get(ind.key)
        if va is None and vb is None:
            continue
        delta = vb - va if va is not None and vb is not None else None
        pct = 100 * delta / abs(va) if delta is not None and va else None
        verdict = None
        if delta is not None:
            if abs(delta) <= max(1e-9, tolerance * max(abs(va), abs(vb))):
                verdict = "same"
            elif ind.better:
                verdict = "better" if (delta < 0) == (ind.better == "lower") else "worse"
        rows.append(Row(ind, va, vb, delta, pct, verdict))
    return rows


@dataclass
class Comparison:
    a: Slot
    b: Slot
    values_a: dict
    values_b: dict
    rows: list


class ComparisonState:
    """The two sides chosen by the user. A comparison exists only when both are set."""

    def __init__(self):
        self.a = None
        self.b = None

    def set(self, which, slot):
        setattr(self, which.lower(), slot)

    def comparison(self):
        if self.a is None or self.b is None:
            return None
        va, vb = indicator_values(self.a.project, self.a.surface_m2), indicator_values(self.b.project, self.b.surface_m2)
        return Comparison(self.a, self.b, va, vb, compare_values(va, vb))
