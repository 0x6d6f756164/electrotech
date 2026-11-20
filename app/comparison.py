"""Compare deux installations calculées (A et B) : affiche les mêmes indicateurs pour chacune, puis la différence.

A et B peuvent être deux fichiers (un centre de données et un centre commercial), ou une installation et un SCÉNARIO qui en est dérivé (voir app/scenarios.py).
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
    better: Optional[str]       # "lower" ou "higher" quand un sens est préférable, None quand il s'agit d'une simple information
    group: str


# Définit la liste ordonnée des indicateurs techniques, économiques et surfaciques comparés.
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
# Associe chaque clé d'indicateur à sa définition pour un accès direct.
BY_KEY = {i.key: i for i in INDICATORS}


@dataclass
class Slot:
    project: object
    name: str
    surface_m2: Optional[float] = None


def indicator_values(project, surface_m2=None):
    """Retourne {clé_indicateur: valeur ou None} pour un projet dont les résultats sont calculés."""
    # Récupère les résultats de calcul et la source d'alimentation du projet.
    r, source = project.result, project.source
    total, comp = r.totals["ALL"], r.compensation

    # Calcule les amplitudes de courant sur les phases actives et l'écart entre la phase la plus et la moins chargée.
    live = ["L1", "L2", "L3"] if source.phases == 3 else ["L1"]
    magnitudes = [abs(r.currents_after[ph]) for ph in live]
    spread, mean = max(magnitudes) - min(magnitudes), sum(magnitudes) / len(magnitudes)

    # Regroupe les circuits dimensionnés et le rapport entre section installée et section calculée.
    sized = [row for row in r.rows if row.sizing]
    ratios = [row.circuit.installed_section_mm2 / row.sizing.section_mm2 for row in sized if row.circuit.installed_section_mm2]

    # Calcule les indicateurs de puissances, de courants et de dimensionnement des câbles.
    values = {
        "n_circuits": len(r.rows), "p_kw": total.p_kw, "q_kvar": total.q_kvar, "s_kva": total.s_kva,
        "cos_before": total.cos_phi, "cos_after": comp.after.cos_phi, "qc_bank": comp.qc_installed_kvar,
        "i_max": max(magnitudes), "i_neutral": abs(r.currents_after["N"]), "spread": spread, "spread_pct": 100 * spread / mean if mean else 0.0,
        "failing": sum(1 for row in r.rows if row.sizing is None or not row.sizing.ok),
        "drop_max": max((row.sizing.total_pct for row in sized), default=None),
        "drop_mean": sum(row.sizing.total_pct for row in sized) / len(sized) if sized else None,
        "section_mean": sum(row.sizing.section_mm2 for row in sized) / len(sized) if sized else None,
        "conductor_volume": sum(row.sizing.section_mm2 * row.circuit.length_m * (4 if row.circuit.phases == 3 else 2) for row in sized) / 1000 if sized else None,
        "oversize": sum(ratios) / len(ratios) if ratios else None,
    }

    # Renseigne les indicateurs de facturation annuelle si les données tarifaires sont disponibles.
    b = r.billing
    values.update({k: None for k in ("annual_kwh", "annual_before", "annual_after", "saving", "cost_kwh", "losses_pct", "reactive_year")})
    if b is not None:
        load_kwh = MONTHS_PER_SEASON * sum(sum(bill.kwh_load.values()) for bill in b.after.values())
        loss_kwh = MONTHS_PER_SEASON * sum(sum(bill.kwh_loss.values()) for bill in b.after.values())
        values.update({"annual_kwh": load_kwh + loss_kwh, "annual_before": b.annual_ttc("before"), "annual_after": b.annual_ttc("after"),
                       "saving": b.saving_year_ttc, "cost_kwh": b.annual_ttc("after") / (load_kwh + loss_kwh) if load_kwh + loss_kwh else None,
                       "losses_pct": 100 * loss_kwh / load_kwh if load_kwh else None,
                       "reactive_year": MONTHS_PER_SEASON * sum(bill.reactive_dh for bill in b.after.values())})

    # Ajoute les ratios rapportés à la surface lorsque celle-ci est renseignée et positive.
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
    delta: Optional[float]          # Différence B - A
    pct: Optional[float]            # Écart en % par rapport à A (None si A vaut 0 ou est inconnu)
    verdict: Optional[str]          # "better", "worse" (pour B, quand l'indicateur a un sens), "same" ou None


def compare_values(a, b, tolerance=0.005):
    """Construit une ligne pour chaque indicateur présent sur au moins un côté. Un écart inférieur à 0,5 % est jugé équivalent ('same')."""
    rows = []
    for ind in INDICATORS:
        va, vb = a.get(ind.key), b.get(ind.key)
        # Ignore l'indicateur s'il est absent des deux côtés.
        if va is None and vb is None:
            continue
        delta = vb - va if va is not None and vb is not None else None
        pct = 100 * delta / abs(va) if delta is not None and va else None
        verdict = None
        if delta is not None:
            # Classe l'écart comme négligeable, favorable ou défavorable pour B.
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
    """Les deux côtés sélectionnés par l'utilisateur. La comparaison n'est complète que si les deux sont définis."""

    def __init__(self):
        # Initialise les deux emplacements A et B comme vides.
        self.a = None
        self.b = None

    def set(self, which, slot):
        # Enregistre le slot dans l'attribut correspondant ('a' ou 'b').
        setattr(self, which.lower(), slot)

    def comparison(self):
        # Retourne None tant qu'un des deux projets à comparer manque.
        if self.a is None or self.b is None:
            return None
        # Calcule les indicateurs des deux projets puis génère les lignes de comparaison.
        va, vb = indicator_values(self.a.project, self.a.surface_m2), indicator_values(self.b.project, self.b.surface_m2)
        return Comparison(self.a, self.b, va, vb, compare_values(va, vb))