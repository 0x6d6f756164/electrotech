"""Cable sizing: protection rating, corrected current capacity, voltage drop.

Method (NF C 15-100 / UTE C 15-105):
    Ib (load current) <= In (breaker) <= Iz (cable capacity)
    Iz = base capacity (insulation, installation method, material, loaded conductors) x k_temperature x k_grouping
and the voltage drop must stay under the limit (3 % lighting, 5 % other uses).
Numbers live in data/cables.json (currently PLACEHOLDERS, see the file); verified tables replace them without any code change.
"""
import json
from dataclasses import dataclass
from math import acos, sin
from pathlib import Path

from engine.installation import Conditions

TABLES = json.loads((Path(__file__).parent.parent / "data" / "cables.json").read_text(encoding="utf-8"))
SECTIONS = TABLES["sections_mm2"]
BREAKERS = TABLES["breakers_a"]
METHODS = TABLES["methods"]
INSULATIONS = list(TABLES["k_temperature"])
IZ_BASE = dict(zip(SECTIONS, TABLES["iz_base"]["values"]))
TABLES_ARE_PLACEHOLDERS = TABLES.get("_STATUS", "").startswith("PLACEHOLDER")      # shown as a warning in the GUI


def breaker_for(ib):
    """Smallest standard breaker rating that is >= the load current."""
    rating = next((r for r in BREAKERS if r >= ib), None)
    if rating is None:
        raise ValueError(f"{ib:.0f} A is above the largest standard breaker ({BREAKERS[-1]} A): split the circuit")
    return rating


# ---------------------------------------------------------------- current capacity
def base_capacity(section, material, method, insulation, loaded):
    """Capacity in free conditions (30 C, no grouping). Returns (amperes, derived).

    derived=True means no verified table covers this combination: the value is estimated from the one reference
    table with rough multipliers, so it is only good enough for prototyping.
    """
    for row in TABLES["iz_tables"]:
        if (row["insulation"], row["method"], row["material"], row["loaded_conductors"]) == (insulation, method, material, loaded):
            return row["values"][SECTIONS.index(section)], False
    f = TABLES["iz_derived_factors"]
    if method not in f["method"]:
        raise ValueError(f"Aucune valeur d'intensité admissible pour le mode de pose {method} (isolant {insulation}, {material}, "
                         f"{loaded} conducteurs chargés) : table à compléter dans data/cables.json")
    return IZ_BASE[section] * f["method"][method] * f["insulation"][insulation] * f["loaded_conductors"][str(loaded)] * f["material"][material], True


def k_temperature(insulation, ambient_c):
    """Correction factor for the ambient temperature (linear interpolation between the table rows)."""
    table = sorted((float(t), k) for t, k in TABLES["k_temperature"][insulation].items())
    (low, _), (high, _) = table[0], table[-1]
    if not low <= ambient_c <= high:
        raise ValueError(f"Température ambiante hors du tableau ({low:g} à {high:g} °C)")
    for (t0, k0), (t1, k1) in zip(table, table[1:]):
        if t0 <= ambient_c <= t1:
            return k0 + (k1 - k0) * (ambient_c - t0) / (t1 - t0)


def k_grouping(grouped, method):
    """Correction factor when `grouped` circuits share the same route. A count between two table rows takes the
    next row up (the smaller factor = the safe side); more than the last row takes the last one."""
    table = TABLES["k_grouping"].get(method, TABLES["k_grouping"]["default"])
    rows = sorted((int(n), k) for n, k in table.items())
    return next((k for n, k in rows if n >= grouped), rows[-1][1])


@dataclass(frozen=True)
class Capacity:
    iz_a: float               # corrected capacity (what is compared with the breaker)
    k_temperature: float
    k_grouping: float
    derived: bool             # True = base value estimated (no verified table)


def capacity(section, material="cu", conditions=Conditions(), loaded=3):
    if conditions.method not in METHODS or conditions.insulation not in INSULATIONS:
        raise ValueError(f"Mode de pose ({conditions.method}) ou isolant ({conditions.insulation}) inconnu")
    base, derived = base_capacity(section, material, conditions.method, conditions.insulation, loaded)
    kt, kg = k_temperature(conditions.insulation, conditions.ambient_c), k_grouping(conditions.grouped, conditions.method)
    return Capacity(base * kt * kg, kt, kg, derived)


def capacity_a(section, material="cu", conditions=Conditions(), loaded=3):
    """Corrected current capacity in amperes. Aluminium carries less than copper."""
    return capacity(section, material, conditions, loaded).iz_a


# ---------------------------------------------------------------- voltage drop
def voltage_drop(ib, length_m, section, material, cos_phi, phases, u0=230):
    """Voltage drop in volts and in % of the phase-neutral voltage u0.

    dU = b * (rho * L / S * cos_phi + lambda * L * sin_phi) * Ib
    b = 2 for single-phase (current goes out AND back), b = 1 for three-phase (per phase).
    """
    b = 2 if phases == 1 else 1
    resistance = TABLES["rho_ohm_mm2_per_m"][material] * length_m / section     # ohm
    reactance = TABLES["lambda_ohm_per_m"] * length_m                           # ohm
    du = b * (resistance * cos_phi + reactance * sin(acos(cos_phi))) * ib
    return du, 100 * du / u0


# ---------------------------------------------------------------- sizing
@dataclass(frozen=True)
class Sizing:
    ib: float             # load current (A)
    breaker_a: int        # chosen protection rating
    section_mm2: float    # chosen cable section
    drop_v: float
    drop_pct: float
    ok: bool              # voltage drop within the limit?
    limited_by: str       # which rule decided the section: "current capacity" or "voltage drop"
    iz_a: float = 0.0             # corrected capacity of the chosen cable
    k_temperature: float = 1.0
    k_grouping: float = 1.0
    provisional: bool = True      # True while the tables behind this result are not the verified ones


def size_circuit(ib, length_m, phases, material="cu", cos_phi=0.9, conditions=None, max_drop_pct=5.0, min_section=1.5):
    """Pick breaker + smallest cable that satisfies BOTH current capacity and voltage drop.

    A single-phase circuit has 2 loaded conductors, a three-phase one has 3.
    """
    conditions = conditions or Conditions()
    loaded = 3 if phases == 3 else 2
    in_a = breaker_for(ib)

    # Rule 1: capacity. Keep only sections whose CORRECTED capacity covers the breaker rating (Iz >= In).
    candidates = [s for s in SECTIONS if s >= min_section and capacity(s, material, conditions, loaded).iz_a >= in_a]
    if not candidates:
        raise ValueError("No standard section is enough: use parallel cables")

    # Rule 2: voltage drop. Take the first (smallest) candidate that stays under the limit;
    # if none does, fall back to the biggest one and report ok=False.
    def pct(s):
        return voltage_drop(ib, length_m, s, material, cos_phi, phases)[1]
    section = next((s for s in candidates if pct(s) <= max_drop_pct), candidates[-1])

    du, du_pct = voltage_drop(ib, length_m, section, material, cos_phi, phases)
    cap = capacity(section, material, conditions, loaded)
    return Sizing(ib, in_a, section, du, du_pct, du_pct <= max_drop_pct,
                  "current capacity" if section == candidates[0] else "voltage drop",
                  cap.iz_a, cap.k_temperature, cap.k_grouping, TABLES_ARE_PLACEHOLDERS or cap.derived)
