"""Cable sizing: protection rating, current capacity, voltage drop.

Method (NF C 15-100 / UTE C 15-105):
    Ib (load current) <= In (breaker) <= Iz (cable capacity, after correction factor k)
and the voltage drop must stay under the limit (3 % lighting, 5 % other uses).
Numbers live in data/cables.json (currently PLACEHOLDERS, see the file).
"""
import json
from dataclasses import dataclass
from math import acos, sin
from pathlib import Path

TABLES = json.loads((Path(__file__).parent.parent / "data" / "cables.json").read_text(encoding="utf-8"))
SECTIONS = TABLES["sections_mm2"]
IZ_CU = dict(zip(SECTIONS, TABLES["iz_cu_a"]))   # {section: capacity}, copper
BREAKERS = TABLES["breakers_a"]
TABLES_ARE_PLACEHOLDERS = TABLES.get("_STATUS", "").startswith("PLACEHOLDER")   # shown as a warning in the GUI


def breaker_for(ib):
    """Smallest standard breaker rating that is >= the load current."""
    rating = next((r for r in BREAKERS if r >= ib), None)
    if rating is None:
        raise ValueError(f"{ib:.0f} A is above the largest standard breaker ({BREAKERS[-1]} A): split the circuit")
    return rating


def capacity_a(section, material="cu"):
    """Current a cable can carry. Aluminium carries less than copper (al_factor)."""
    return IZ_CU[section] * (TABLES["al_factor"] if material == "al" else 1)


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


@dataclass(frozen=True)
class Sizing:
    ib: float             # load current (A)
    breaker_a: int        # chosen protection rating
    section_mm2: float    # chosen cable section
    drop_v: float
    drop_pct: float
    ok: bool              # voltage drop within the limit?
    limited_by: str       # which rule decided the section: "current capacity" or "voltage drop"


def size_circuit(ib, length_m, phases, material="cu", cos_phi=0.9,
                 k=1.0, max_drop_pct=5.0, min_section=1.5):
    """Pick breaker + smallest cable that satisfies BOTH current capacity and voltage drop.

    k = global correction factor (temperature, grouping...). Use 1.0 until the real factors are added.
    """
    in_a = breaker_for(ib)

    # Rule 1: capacity. Keep only sections that can carry the breaker rating (Iz * k >= In).
    candidates = [s for s in SECTIONS if s >= min_section and capacity_a(s, material) * k >= in_a]
    if not candidates:
        raise ValueError("No standard section is enough: use parallel cables")

    # Rule 2: voltage drop. Take the first (smallest) candidate that stays under the limit;
    # if none does, fall back to the biggest one and report ok=False.
    def pct(s):
        return voltage_drop(ib, length_m, s, material, cos_phi, phases)[1]
    section = next((s for s in candidates if pct(s) <= max_drop_pct), candidates[-1])

    du, du_pct = voltage_drop(ib, length_m, section, material, cos_phi, phases)
    return Sizing(ib, in_a, section, du, du_pct, du_pct <= max_drop_pct,
                  "current capacity" if section == candidates[0] else "voltage drop")
