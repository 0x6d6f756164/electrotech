"""Dimensionnement des câbles : calibre de protection, intensité admissible corrigée et chute de tension.

Méthode (NF C 15-100 / UTE C 15-105) :
    Ib (courant d'emploi) <= In (disjoncteur) <= Iz (intensité admissible du câble)
    Iz = intensité de base (isolant, mode de pose, matériau, conducteurs chargés) * k_température * k_groupement
et la chute de tension (sur ce circuit + celle déjà consommée en amont) doit rester sous la limite du circuit.
Les valeurs proviennent de data/cables.json. Lorsqu'une combinaison n'a pas de ligne dédiée dans les tables,
elle est ESTIMÉE à l'aide des coefficients approchés de « iz_derived_factors ».
"""
import json
from dataclasses import dataclass
from math import acos, sin
from pathlib import Path

from engine.installation import Conditions

# Charge les tables de câbles, calibres et facteurs correctifs depuis data/cables.json.
TABLES = json.loads((Path(__file__).parent.parent / "data" / "cables.json").read_text(encoding="utf-8"))
SECTIONS = TABLES["sections_mm2"]
BREAKERS = TABLES["breakers_a"]
METHODS = TABLES["methods"]
INSULATIONS = list(TABLES["k_temperature"])
IZ_BASE = dict(zip(SECTIONS, TABLES["iz_base"]["values"]))
TABLES_ARE_PLACEHOLDERS = TABLES.get("_STATUS", "").startswith("PLACEHOLDER")


def breaker_for(ib):
    """Sélectionne le plus petit calibre de disjoncteur normalisé supérieur ou égal au courant d'emploi."""
    rating = next((r for r in BREAKERS if r >= ib), None)
    if rating is None:
        raise ValueError(f"{ib:.0f} A dépasse le plus gros calibre normalisé ({BREAKERS[-1]} A) : divisez le circuit")
    return rating


# ---------------------------------------------------------------- intensité admissible
def base_capacity(section, material, method, insulation, loaded):
    """Calcule l'intensité admissible de base (30 °C, sans groupement) et retourne (ampères, estimée)."""
    # Recherche d'abord une valeur tabulée exacte pour la combinaison demandée.
    for row in TABLES["iz_tables"]:
        if (row["insulation"], row["method"], row["material"], row["loaded_conductors"]) == (insulation, method, material, loaded):
            value = row["values"][SECTIONS.index(section)]
            return (0.0 if value is None else value), False
    # Écarte les sections d'aluminium inférieures à 2,5 mm² non fabriquées dans ce matériau.
    if material == "al" and section < 2.5:
        return 0.0, True
    # Estime la capacité à partir de la table de base et des facteurs multiplicateurs approchés si aucune table n'existe.
    f = TABLES["iz_derived_factors"]
    if method not in f["method"]:
        raise ValueError(f"Aucune valeur d'intensité admissible pour le mode de pose {method} (isolant {insulation}, {material}, "
                         f"{loaded} conducteurs chargés) : table à compléter dans data/cables.json")
    return IZ_BASE[section] * f["method"][method] * f["insulation"][insulation] * f["loaded_conductors"][str(loaded)] * f["material"][material], True


def k_temperature(insulation, ambient_c):
    """Calcule le facteur de correction de température ambiante par interpolation linéaire entre deux lignes du tableau."""
    table = sorted((float(t), k) for t, k in TABLES["k_temperature"][insulation].items())
    (low, _), (high, _) = table[0], table[-1]
    if not low <= ambient_c <= high:
        raise ValueError(f"Température ambiante hors du tableau ({low:g} à {high:g} °C)")
    for (t0, k0), (t1, k1) in zip(table, table[1:]):
        if t0 <= ambient_c <= t1:
            return k0 + (k1 - k0) * (ambient_c - t0) / (t1 - t0)


def k_grouping(grouped, method):
    """Détermine le facteur de groupement lorsque `grouped` circuits partagent le même parcours.

    Entre deux valeurs tabulées, retient le seuil supérieur (facteur plus faible, côté sécuritaire) ;
    au-delà de la dernière valeur, conserve le dernier facteur connu.
    """
    table = TABLES["k_grouping"].get(method, TABLES["k_grouping"]["default"])
    rows = sorted((int(n), k) for n, k in table.items())
    return next((k for n, k in rows if n >= grouped), rows[-1][1])


@dataclass(frozen=True)
class Capacity:
    iz_a: float               # Intensité admissible corrigée (comparée au calibre du disjoncteur)
    k_temperature: float
    k_grouping: float
    derived: bool             # True si la capacité de base a été estimée (table absente)


def capacity(section, material="cu", conditions=Conditions(), loaded=3):
    # Vérifie les paramètres puis applique les corrections de température et de groupement à la capacité de base.
    if conditions.method not in METHODS or conditions.insulation not in INSULATIONS:
        raise ValueError(f"Mode de pose ({conditions.method}) ou isolant ({conditions.insulation}) inconnu")
    base, derived = base_capacity(section, material, conditions.method, conditions.insulation, loaded)
    kt, kg = k_temperature(conditions.insulation, conditions.ambient_c), k_grouping(conditions.grouped, conditions.method)
    return Capacity(base * kt * kg, kt, kg, derived)


def capacity_a(section, material="cu", conditions=Conditions(), loaded=3):
    """Retourne uniquement l'intensité admissible corrigée en ampères."""
    return capacity(section, material, conditions, loaded).iz_a


# ---------------------------------------------------------------- chute de tension
def voltage_drop(ib, length_m, section, material, cos_phi, phases, u0=230):
    """Calcule la chute de tension en volts et en pourcentage de la tension simple u0.

    dU = b * (rho * L / S * cos_phi + lambda * L * sin_phi) * Ib
    avec b = 2 en monophasé (aller et retour) et b = 1 en triphasé (par phase).
    """
    b = 2 if phases == 1 else 1
    resistance = TABLES["rho_ohm_mm2_per_m"][material] * length_m / section
    reactance = TABLES["lambda_ohm_per_m"] * length_m
    du = b * (resistance * cos_phi + reactance * sin(acos(cos_phi))) * ib
    return du, 100 * du / u0


# ---------------------------------------------------------------- dimensionnement
@dataclass(frozen=True)
class Sizing:
    ib: float             # Courant d'emploi (A)
    breaker_a: int        # Calibre de protection retenu (A)
    section_mm2: float    # Section de câble retenue (mm²)
    drop_v: float
    drop_pct: float
    ok: bool              # Indique si la chute de tension totale respecte la limite fixée
    limited_by: str       # Critère ayant imposé la section ("current capacity" ou "voltage drop")
    iz_a: float = 0.0             # Intensité admissible corrigée du câble retenu (A)
    k_temperature: float = 1.0
    k_grouping: float = 1.0
    provisional: bool = True      # True tant que les tables utilisées restent provisoires
    upstream_pct: float = 0.0     # Chute de tension déjà consommée en amont du circuit (%)

    @property
    def total_pct(self):
        """Retourne la chute de tension cumulée depuis la source jusqu'au récepteur (amont + circuit)."""
        return self.drop_pct + self.upstream_pct


def size_circuit(ib, length_m, phases, material="cu", cos_phi=0.9, conditions=None, max_drop_pct=5.0, min_section=1.5, u0=230.0, upstream_pct=0.0):
    """Choisit le disjoncteur et la plus petite section satisfaisant à la fois la capacité admissible et la chute de tension.

    Un circuit monophasé compte 2 conducteurs chargés, un circuit triphasé en compte 3.
    """
    conditions = conditions or Conditions()
    loaded = 3 if phases == 3 else 2
    in_a = breaker_for(ib)

    # Filtre d'abord les sections normalisées dont la capacité corrigée couvre le calibre du disjoncteur (Iz >= In).
    candidates = [s for s in SECTIONS if s >= min_section and capacity(s, material, conditions, loaded).iz_a >= in_a]
    if not candidates:
        raise ValueError("Aucune section normalisée ne suffit : prévoyez des câbles en parallèle")

    # Retient la première section respectant la limite de chute de tension totale, ou la plus grosse en signalant ok=False.
    def pct(s):
        return voltage_drop(ib, length_m, s, material, cos_phi, phases, u0)[1]
    section = next((s for s in candidates if pct(s) + upstream_pct <= max_drop_pct), candidates[-1])

    du, du_pct = voltage_drop(ib, length_m, section, material, cos_phi, phases, u0)
    cap = capacity(section, material, conditions, loaded)
    return Sizing(ib, in_a, section, du, du_pct, du_pct + upstream_pct <= max_drop_pct,
                  "current capacity" if section == candidates[0] else "voltage drop",
                  cap.iz_a, cap.k_temperature, cap.k_grouping, TABLES_ARE_PLACEHOLDERS, upstream_pct)