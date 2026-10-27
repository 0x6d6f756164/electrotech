"""The installation model: a source and a list of circuits, loaded from a JSON preset."""
import json
from dataclasses import dataclass
from math import sqrt
from pathlib import Path
from typing import Optional

from engine.loads import Power, current_a, power_from_s

PRESETS_DIR = Path(__file__).resolve().parent.parent / "presets"     # works from any working directory


@dataclass
class Source:
    phases: int = 3             # 3 = three-phase (L1, L2, L3, N), 1 = single-phase (L1, N)
    v_phase: float = 230.0      # phase-neutral voltage
    freq_hz: float = 50.0

    @property
    def v_line(self):
        """Line-to-line voltage = sqrt(3) * phase voltage (about 400 V). Only meaningful for a three-phase source."""
        return self.v_phase * sqrt(3)


@dataclass(frozen=True)
class Conditions:
    """Installation conditions that change a cable's current capacity (NF C 15-100)."""
    method: str = "C"           # installation method letter (B, C, E, F...)
    insulation: str = "PVC"     # PVC or PR (cross-linked polyethylene)
    ambient_c: float = 30.0     # ambient air temperature
    grouped: int = 1            # number of circuits sharing the same route / conduit


@dataclass
class Circuit:
    name: str
    board: str
    phases: int                 # 1 or 3
    power: Power                # total power of the circuit (all its units)
    phase: str = "L1"           # which phase a SINGLE-phase circuit is on (ignored when phases == 3)
    length_m: float = 20.0
    material: str = "cu"
    max_drop_pct: float = 5.0   # 3 for lighting, 5 for other uses
    hours_per_month: float = 0.0                     # running time, used later by the billing
    installed_section_mm2: Optional[float] = None    # what the real installation has (for comparison)
    installed_breaker_a: Optional[int] = None
    note: str = ""                                   # free remark, e.g. the motor connection chosen ("Couplage triangle")
    method: Optional[str] = None                     # installation method; None = the installation's default
    insulation: Optional[str] = None                 # None = the installation's default
    grouped: int = 1                                 # circuits sharing the same route (reduces the cable capacity)
    profile: str = "24h"                             # hours of the day the circuit runs (see engine/billing.py PROFILES)
    load_factor: float = 1.0                         # share of the rated power really drawn while running (billing only)

    def current_a(self, source):
        u = source.v_phase if self.phases == 1 else source.v_line
        return current_a(self.power.s_kva, self.phases, u)


def conditions_of(c, defaults):
    """The conditions that apply to circuit c: its own method/insulation/grouping, else the installation defaults."""
    return Conditions(method=c.method or defaults.method, insulation=c.insulation or defaults.insulation,
                      ambient_c=defaults.ambient_c, grouped=c.grouped)


def validate(source, circuits):
    """Raise ValueError with a readable message if the installation makes no physical sense."""
    if source.phases not in (1, 3):
        raise ValueError("The source must be single-phase (1) or three-phase (3)")
    if source.phases == 1:
        bad = [c.name for c in circuits if c.phases == 3]
        if bad:
            raise ValueError("A single-phase source cannot supply three-phase circuits: " + ", ".join(bad))


def load_preset(path):
    """JSON file -> (Source, list of Circuit, raw dict)."""
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    source = Source(**raw["source"])
    circuits = [
        Circuit(name=c["name"], board=c["board"], phases=c["phases"],
                power=power_from_s(c["s_kva"], c["cos_phi"]),
                phase=c.get("phase", "L1"), length_m=c["length_m"], material=c["material"],
                max_drop_pct=c["max_drop_pct"], hours_per_month=c.get("hours_per_month", 0.0),
                installed_section_mm2=c.get("installed_section_mm2"),
                installed_breaker_a=c.get("installed_breaker_a"), note=c.get("note", ""),
                method=c.get("method"), insulation=c.get("insulation"), grouped=c.get("grouped", 1),
                profile=c.get("profile", "24h"), load_factor=c.get("load_factor", 1.0))
        for c in raw["circuits"]
    ]
    return source, circuits, raw


def circuit_to_dict(c):
    """Circuit -> the same JSON shape load_preset reads."""
    d = {"name": c.name, "board": c.board, "phases": c.phases,
         "s_kva": round(c.power.s_kva, 6), "cos_phi": round(c.power.cos_phi, 6),
         "length_m": c.length_m, "material": c.material, "max_drop_pct": c.max_drop_pct,
         "hours_per_month": c.hours_per_month}
    if c.phases == 1:
        d["phase"] = c.phase
    if c.installed_section_mm2 is not None:
        d["installed_section_mm2"] = c.installed_section_mm2
    if c.installed_breaker_a is not None:
        d["installed_breaker_a"] = c.installed_breaker_a
    if c.note:
        d["note"] = c.note
    if c.method:
        d["method"] = c.method
    if c.insulation:
        d["insulation"] = c.insulation
    if c.grouped != 1:
        d["grouped"] = c.grouped
    if c.profile != "24h":
        d["profile"] = c.profile
    if c.load_factor != 1.0:
        d["load_factor"] = c.load_factor
    return d


def save_preset(path, source, circuits, meta=None):
    """Write an installation to JSON. `meta` = the other keys of the original file (name, assumptions, ...)."""
    raw = dict(meta or {})
    raw["source"] = {"phases": source.phases, "v_phase": source.v_phase, "freq_hz": source.freq_hz}
    raw["circuits"] = [circuit_to_dict(c) for c in circuits]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(raw, f, indent=1, ensure_ascii=False)
