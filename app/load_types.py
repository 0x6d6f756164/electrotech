"""The load types of the "add a load" dialog, and how each one becomes a Circuit.

Each type = a list of nameplate parameters + ONE function that turns them into (P kW, cos phi, phases, note).
The dialog builds its form from this list, so adding a load type means adding one entry here.
No Qt in this file: it is tested directly (tests/test_load_types.py).
"""
from dataclasses import dataclass
from math import sqrt
from typing import Callable, Optional

from app.assumptions import ASSUMPTIONS as A
from app.fields import choice, non_negative, number, positive, share, whole_number
from engine.billing import PROFILE_NAMES
from engine.installation import Circuit
from engine.loads import lamp, misc, motor, power_from_p, socket

TOLERANCE = 0.10        # a winding voltage within 10 % of the network voltage counts as "matching"


@dataclass(frozen=True)
class Param:
    key: str
    label: str
    default: str


@dataclass(frozen=True)
class LoadType:
    key: str
    label: str
    hint: str                       # what to read on the nameplate / what is provisional
    params: tuple                   # of Param
    unit: Callable                  # (values, source) -> (p_kw of ONE unit, cos_phi, phases, note)
    fixed_phases: Optional[int]     # 1 or 3, or None when the user chooses (misc)
    default_drop: float = A["drop_other_pct"]       # % : 3 for lighting, 5 for other uses (from the assumptions)


# ---------------------------------------------------------------- parsing helpers
COMMON_LABELS = {"profile": "Profil horaire", "load_factor": "Facteur de charge", "count": "Nombre d'unités", "length": "Longueur du câble (m)", "hours": "Heures de fonctionnement par mois",
                 "max_drop": "Chute de tension max (%)", "phase": "Phase", "material": "Matériau"}
LABELS = dict(COMMON_LABELS)        # completed below with every Param label


def read(values, key, parse=number):
    """Parse values[key]; the error message starts with the field's label so the user knows where to look."""
    try:
        return parse(values[key])
    except ValueError as e:
        raise ValueError(f"{LABELS[key]} : {e}") from None


def pos_number(text):
    return positive(number(text))


def cos_value(text):
    c = number(text)
    if not 0 < c <= 1:
        raise ValueError("doit être compris entre 0 (exclu) et 1")
    return c


def efficiency(text):
    """Accepts 90 (percent) or 0.9 (fraction)."""
    value = number(text)
    eta = value / 100 if value > 1 else value
    if not 0.3 <= eta <= 1:
        raise ValueError("doit être compris entre 30 % et 100 %")
    return eta


# ---------------------------------------------------------------- motors: stator winding vs network voltage
def close(a, b):
    return abs(a - b) <= TOLERANCE * b


def winding_connection(u_winding, phases, source):
    """Which connection makes the motor winding see its rated voltage on THIS network? Raises if none does.

    three-phase: winding rated = line voltage -> delta ; winding rated = line voltage / sqrt(3) -> star
    single-phase: winding rated = phase voltage
    """
    if phases == 1:
        if not close(u_winding, source.v_phase):
            raise ValueError(f"tension des enroulements {u_winding:g} V incompatible avec le réseau monophasé de {source.v_phase:g} V")
        return ""
    if close(u_winding, source.v_line):
        return "Couplage triangle"
    if close(u_winding * sqrt(3), source.v_line):
        return "Couplage étoile"
    raise ValueError(f"tension des enroulements {u_winding:g} V incompatible avec le réseau ({source.v_line:.0f} V entre phases) : "
                     f"attendu ≈ {source.v_line / sqrt(3):.0f} V (étoile) ou ≈ {source.v_line:.0f} V (triangle)")


def motor_unit(phases):
    def unit(v, source):
        p_mech = read(v, "p_mech", pos_number)
        eta = read(v, "eta", efficiency)
        cos_phi = read(v, "cos_phi", cos_value)
        note = winding_connection(read(v, "u_winding", pos_number), phases, source)
        p_kw, cos_phi = motor(p_mech, eta, cos_phi)             # electrical power = mechanical power / efficiency
        return p_kw, cos_phi, phases, note
    return unit


def lamp_unit(v, source):
    p_kw, cos_phi = lamp(read(v, "p_w", pos_number), read(v, "cos_phi", cos_value))
    return p_kw, cos_phi, 1, ""


def socket_unit(v, source):
    cos_phi = read(v, "cos_phi", cos_value)
    s_kva = read(v, "i_a", pos_number) * source.v_phase / 1000          # one socket at its rated current
    p_kw, cos_phi = socket(s_kva * cos_phi, cos_phi, read(v, "ku", share))
    return p_kw, cos_phi, 1, ""


def misc_unit(v, source):
    p_kw, cos_phi = misc(read(v, "p_kw", pos_number), read(v, "cos_phi", cos_value))
    return p_kw, cos_phi, read(v, "phases", lambda t: int(choice(t, ["1", "3"]))), ""


MOTOR_HINT = ("Lire la plaque signalétique : puissance utile (mécanique), rendement, cos φ, tension nominale des enroulements du stator. "
              "Le couplage étoile/triangle est déduit de la tension du réseau.")
PROVISIONAL = "Valeur par défaut PROVISOIRE : à remplacer par l'hypothèse retenue par l'équipe analyse." if A["provisional"] else \
    "Valeur par défaut issue des hypothèses de l'équipe analyse."

LOAD_TYPES = (
    LoadType("motor3", "Moteur triphasé", MOTOR_HINT, (
        Param("p_mech", "Puissance nominale mécanique (kW)", "7.5"), Param("eta", "Rendement η (% ou 0 à 1)", "90"),
        Param("cos_phi", "cos φ", "0.85"), Param("u_winding", "Tension nominale des enroulements (V)", "400")),
        motor_unit(3), 3),
    LoadType("motor1", "Moteur monophasé", MOTOR_HINT, (
        Param("p_mech", "Puissance nominale mécanique (kW)", "1.5"), Param("eta", "Rendement η (% ou 0 à 1)", "75"),
        Param("cos_phi", "cos φ", "0.8"), Param("u_winding", "Tension nominale des enroulements (V)", "230")),
        motor_unit(1), 1),
    LoadType("led", "Lampe LED", "cos φ du driver : " + PROVISIONAL, (
        Param("p_w", "Puissance par lampe (W)", "10"), Param("cos_phi", "cos φ", f"{A['cos_led']:g}")),
        lamp_unit, 1, default_drop=A["drop_lighting_pct"]),
    LoadType("lamp", "Lampe classique (incandescence, halogène)", "cos φ = 1 pour une charge purement résistive.", (
        Param("p_w", "Puissance par lampe (W)", "60"), Param("cos_phi", "cos φ", f"{A['cos_lamp']:g}")),
        lamp_unit, 1, default_drop=A["drop_lighting_pct"]),
    LoadType("socket", "Prise de courant", "Le facteur d'utilisation Ku tient compte du fait que toutes les prises ne servent pas en même temps. " + PROVISIONAL, (
        Param("i_a", "Courant assigné par prise (A)", "16"), Param("cos_phi", "cos φ", f"{A['cos_socket']:g}"),
        Param("ku", "Facteur d'utilisation Ku (0 à 1)", f"{A['ku_socket']:g}")),
        socket_unit, 1, default_drop=A["drop_other_pct"]),
    LoadType("misc", "Divers (autre charge)", "Charge donnée directement par sa puissance active.", (
        Param("p_kw", "Puissance active (kW)", "1"), Param("cos_phi", "cos φ", "0.9"), Param("phases", "Phases (1 ou 3)", "1")),
        misc_unit, None),
)
BY_KEY = {t.key: t for t in LOAD_TYPES}
LABELS.update({p.key: p.label for t in LOAD_TYPES for p in t.params})


def make_circuit(type_key, values, source):
    """values = the dialog's text fields (dict key -> text). Returns a Circuit or raises ValueError(readable message)."""
    t = BY_KEY[type_key]
    values = {"profile": "24h", "load_factor": "1", **values}          # optional in the dialog
    count = read(values, "count", whole_number)
    p_kw, cos_phi, phases, note = t.unit(values, source)
    if phases == 3 and source.phases == 1:
        raise ValueError("Une charge triphasée ne peut pas être alimentée par une source monophasée")
    return Circuit(
        name=values.get("name", "").strip() or t.label,
        board=values.get("board", "").strip() or "Principal",
        phases=phases,
        power=power_from_p(p_kw, cos_phi) * count,                       # count identical units
        phase=read(values, "phase", lambda x: choice(x, ["L1", "L2", "L3"])),
        length_m=read(values, "length", pos_number),
        material=read(values, "material", lambda x: choice(x, ["Cu", "Al"])).lower(),
        max_drop_pct=read(values, "max_drop", pos_number),
        hours_per_month=read(values, "hours", lambda x: non_negative(number(x))),
        profile=read(values, "profile", lambda x: choice(x, PROFILE_NAMES)),
        load_factor=read(values, "load_factor", share),
        note=note)
