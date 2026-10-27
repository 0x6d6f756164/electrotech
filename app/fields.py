"""One description of every column of the circuit table: header, how to show it, how to parse an edit.

The table model (ui/circuit_table_model.py) is generic and just loops over FIELDS, so adding a column
means adding ONE line here. No Qt in this file, so it is tested directly.
"""
from dataclasses import dataclass
from typing import Callable

from engine.billing import PROFILE_NAMES
from engine.cables import INSULATIONS, METHODS
from engine.installation import Circuit
from engine.loads import power_from_s


# ---------------------------------------------------------------- parsing helpers (raise ValueError with a readable message)
def number(text):
    try:
        return float(text.strip().replace(",", "."))             # accept "0,95" as well as "0.95"
    except ValueError:
        raise ValueError(f"« {text} » n'est pas un nombre") from None


def positive(value):
    if value <= 0:
        raise ValueError("doit être strictement positif")
    return value


def non_negative(value):
    if value < 0:
        raise ValueError("ne peut pas être négatif")
    return value


def whole_number(text):
    n = number(text)
    if n != int(n) or n < 1:
        raise ValueError("doit être un entier supérieur ou égal à 1")
    return int(n)


def share(text):
    k = number(text)
    if not 0 < k <= 1:
        raise ValueError("doit être compris entre 0 (exclu) et 1")
    return k


def optional_choice(text, options):
    return None if not text.strip() else choice(text, options)


def optional_number(text):
    return None if not text.strip() else number(text)


def choice(text, options):
    match = next((o for o in options if o.lower() == text.strip().lower()), None)
    if match is None:
        raise ValueError("choisir parmi : " + ", ".join(options))
    return match


# ---------------------------------------------------------------- setters that need more than one line
def set_s(c, text):
    c.power = power_from_s(positive(number(text)), c.power.cos_phi)


def set_cos(c, text):
    c.power = power_from_s(c.power.s_kva, number(text))          # power_from_s checks 0 < cos_phi <= 1


def set_section(c, text):
    c.installed_section_mm2 = optional_number(text)


def set_breaker(c, text):
    value = optional_number(text)
    c.installed_breaker_a = None if value is None else int(value)


def blank_if_none(value):
    return "" if value is None else f"{value:g}"


@dataclass(frozen=True)
class Field:
    header: str
    get: Callable[[Circuit], str]            # circuit -> text shown in the cell
    set: Callable[[Circuit, str], None]      # (circuit, text typed by the user) -> modifies the circuit, or raises ValueError


FIELDS = [
    Field("Circuit", lambda c: c.name, lambda c, t: setattr(c, "name", t.strip() or c.name)),
    Field("Tableau", lambda c: c.board, lambda c, t: setattr(c, "board", t.strip() or c.board)),
    Field("Phases", lambda c: str(c.phases), lambda c, t: setattr(c, "phases", int(choice(t, ["1", "3"])))),
    Field("S (kVA)", lambda c: f"{c.power.s_kva:.4g}", set_s),
    Field("cos φ", lambda c: f"{c.power.cos_phi:.4g}", set_cos),
    Field("Phase", lambda c: c.phase, lambda c, t: setattr(c, "phase", choice(t, ["L1", "L2", "L3"]))),
    Field("Longueur (m)", lambda c: f"{c.length_m:g}", lambda c, t: setattr(c, "length_m", positive(number(t)))),
    Field("Matériau", lambda c: c.material.capitalize(), lambda c, t: setattr(c, "material", choice(t, ["Cu", "Al"]).lower())),
    Field("Chute max (%)", lambda c: f"{c.max_drop_pct:g}", lambda c, t: setattr(c, "max_drop_pct", positive(number(t)))),
    Field("Heures/mois", lambda c: f"{c.hours_per_month:g}", lambda c, t: setattr(c, "hours_per_month", non_negative(number(t)))),
    Field("Profil horaire", lambda c: c.profile, lambda c, t: setattr(c, "profile", choice(t, PROFILE_NAMES))),
    Field("Facteur de charge", lambda c: f"{c.load_factor:g}", lambda c, t: setattr(c, "load_factor", share(t))),
    Field("Mode de pose", lambda c: c.method or "", lambda c, t: setattr(c, "method", optional_choice(t, METHODS))),
    Field("Isolant", lambda c: c.insulation or "", lambda c, t: setattr(c, "insulation", optional_choice(t, INSULATIONS))),
    Field("Groupés", lambda c: str(c.grouped), lambda c, t: setattr(c, "grouped", whole_number(t))),
    Field("Section installée (mm²)", lambda c: blank_if_none(c.installed_section_mm2), set_section),
    Field("Calibre installé (A)", lambda c: blank_if_none(c.installed_breaker_a), set_breaker),
    Field("Remarque", lambda c: c.note, lambda c, t: setattr(c, "note", t.strip())),
]
