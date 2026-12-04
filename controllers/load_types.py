"""Types de charges de la boîte de dialogue « Ajouter une charge », et conversion de chacun en objet Circuit.

Chaque type associe une liste de paramètres de plaque signalétique à une fonction qui produit (P kW, cos phi, phases, note).
La boîte de dialogue génère son formulaire à partir de cette liste, ce qui permet d'ajouter un type en une entrée.
"""
from dataclasses import dataclass
from math import sqrt
from typing import Callable, Optional

from controllers.assumptions import ASSUMPTIONS as A
from controllers.fields import choice, non_negative, number, positive, share, whole_number
from models.billing import PROFILE_NAMES
from models.installation import Circuit
from models.loads import lamp, misc, motor, power_from_p, socket

# Tolérance relative acceptée entre la tension d'enroulement et la tension du réseau.
TOLERANCE = 0.10


@dataclass(frozen=True)
class Param:
    key: str
    label: str
    default: str


@dataclass(frozen=True)
class LoadType:
    key: str
    label: str
    hint: str                       # Indications de lecture de plaque ou précision sur le caractère provisoire
    params: tuple                   # Tuple de Param propres au type de charge
    unit: Callable                  # Calcule (p_kw d'une unité, cos_phi, phases, note) à partir des valeurs et de la source
    fixed_phases: Optional[int]     # 1 ou 3 si fixe, ou None lorsque l'utilisateur choisit le nombre de phases
    default_drop: float = A["drop_other_pct"]       # Chute de tension limite par défaut (%) selon les hypothèses
    min_section: float = 2.5                        # Section minimale autorisée (mm²) selon l'usage


# ---------------------------------------------------------------- aides d'analyse des champs
COMMON_LABELS = {"profile": "Profil horaire", "load_factor": "Facteur de charge", "count": "Nombre d'unités", "length": "Longueur du câble (m)", "hours": "Heures de fonctionnement par mois",
                 "max_drop": "Chute de tension max (%)", "phase": "Phase", "material": "Matériau"}
# Complété ensuite avec les libellés de chaque paramètre spécifique.
LABELS = dict(COMMON_LABELS)


def read(values, key, parse=number):
    """Lit et valide values[key] en préfixant l'erreur par le libellé du champ concerné."""
    try:
        return parse(values[key])
    except ValueError as e:
        raise ValueError(f"{LABELS[key]} : {e}") from None


def pos_number(text):
    # Convertit le texte en nombre strictement positif.
    return positive(number(text))


def cos_value(text):
    # Vérifie que le facteur de puissance est compris entre 0 (exclu) et 1.
    c = number(text)
    if not 0 < c <= 1:
        raise ValueError("doit être compris entre 0 (exclu) et 1")
    return c


def efficiency(text):
    """Convertit un rendement saisi en pourcentage (ex. 90) ou en fraction (ex. 0,9) et vérifie sa plage."""
    value = number(text)
    eta = value / 100 if value > 1 else value
    if not 0.3 <= eta <= 1:
        raise ValueError("doit être compris entre 30 % et 100 %")
    return eta


# ---------------------------------------------------------------- moteurs : tension d'enroulement vs tension réseau
def close(a, b):
    # Vérifie si deux tensions sont suffisamment proches dans la limite de tolérance.
    return abs(a - b) <= TOLERANCE * b


def winding_connection(u_winding, phases, source):
    """Détermine le couplage adapté au réseau et à la tension d'enroulement, ou lève une erreur si incompatible.

    En triphasé : tension d'enroulement ≈ tension composée -> triangle ; ≈ tension composée / sqrt(3) -> étoile.
    En monophasé : tension d'enroulement ≈ tension simple.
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
    # Construit la fonction de calcul unitaire pour un moteur monophasé ou triphasé.
    def unit(v, source):
        p_mech = read(v, "p_mech", pos_number)
        eta = read(v, "eta", efficiency)
        cos_phi = read(v, "cos_phi", cos_value)
        note = winding_connection(read(v, "u_winding", pos_number), phases, source)
        # Calcule la puissance active absorbée à partir de la puissance mécanique utile et du rendement.
        p_kw, cos_phi = motor(p_mech, eta, cos_phi)
        return p_kw, cos_phi, phases, note
    return unit


def lamp_unit(v, source):
    # Calcule la puissance active et le cos φ d'une lampe à partir de sa puissance en watts.
    p_kw, cos_phi = lamp(read(v, "p_w", pos_number), read(v, "cos_phi", cos_value))
    return p_kw, cos_phi, 1, ""


def socket_unit(v, source):
    # Calcule la puissance active d'une prise à partir de son courant assigné, de la tension simple et du facteur d'utilisation.
    cos_phi = read(v, "cos_phi", cos_value)
    s_kva = read(v, "i_a", pos_number) * source.v_phase / 1000
    p_kw, cos_phi = socket(s_kva * cos_phi, cos_phi, read(v, "ku", share))
    return p_kw, cos_phi, 1, ""


def misc_unit(v, source):
    # Calcule une charge générique définie directement par sa puissance active, son cos φ et son nombre de phases.
    p_kw, cos_phi = misc(read(v, "p_kw", pos_number), read(v, "cos_phi", cos_value))
    return p_kw, cos_phi, read(v, "phases", lambda t: int(choice(t, ["1", "3"]))), ""


MOTOR_HINT = ("Lire la plaque signalétique : puissance utile (mécanique), rendement, cos φ, tension nominale des enroulements du stator. "
              "Le couplage étoile/triangle est déduit de la tension du réseau.")
PROVISIONAL = "Valeur par défaut PROVISOIRE : à remplacer par l'hypothèse retenue par l'équipe analyse." if A["provisional"] else \
    "Valeur par défaut issue des hypothèses de l'équipe analyse."

# Catalogue des types de charges proposés dans la boîte de dialogue d'ajout.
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
        lamp_unit, 1, default_drop=A["drop_lighting_pct"], min_section=1.5),
    LoadType("lamp", "Lampe classique (incandescence, halogène)", "cos φ = 1 pour une charge purement résistive.", (
        Param("p_w", "Puissance par lampe (W)", "60"), Param("cos_phi", "cos φ", f"{A['cos_lamp']:g}")),
        lamp_unit, 1, default_drop=A["drop_lighting_pct"], min_section=1.5),
    LoadType("socket", "Prise de courant", "Le facteur d'utilisation Ku tient compte du fait que toutes les prises ne servent pas en même temps. " + PROVISIONAL, (
        Param("i_a", "Courant assigné par prise (A)", "16"), Param("cos_phi", "cos φ", f"{A['cos_socket']:g}"),
        Param("ku", "Facteur d'utilisation Ku (0 à 1)", f"{A['ku_socket']:g}")),
        socket_unit, 1, default_drop=A["drop_other_pct"]),
    LoadType("misc", "Divers (autre charge)", "Charge donnée directement par sa puissance active.", (
        Param("p_kw", "Puissance active (kW)", "1"), Param("cos_phi", "cos φ", "0.9"), Param("phases", "Phases (1 ou 3)", "1")),
        misc_unit, None),
)
# Indexe les types de charges par clé et complète le dictionnaire des libellés de champs.
BY_KEY = {t.key: t for t in LOAD_TYPES}
LABELS.update({p.key: p.label for t in LOAD_TYPES for p in t.params})


def make_circuit(type_key, values, source):
    """Construit un Circuit à partir des champs saisis (dict clé -> texte) ou lève ValueError avec un message clair."""
    t = BY_KEY[type_key]
    # Applique des valeurs par défaut pour les champs facultatifs non fournis par la boîte de dialogue.
    values = {"profile": "24h", "load_factor": "1", **values}
    count = read(values, "count", whole_number)
    p_kw, cos_phi, phases, note = t.unit(values, source)
    # Refuse d'affecter une charge triphasée à une alimentation monophasée.
    if phases == 3 and source.phases == 1:
        raise ValueError("Une charge triphasée ne peut pas être alimentée par une source monophasée")
    return Circuit(
        name=values.get("name", "").strip() or t.label,
        board=values.get("board", "").strip() or "Principal",
        phases=phases,
        # Multiplie la puissance d'une unité par le nombre d'unités identiques.
        power=power_from_p(p_kw, cos_phi) * count,
        phase=read(values, "phase", lambda x: choice(x, ["L1", "L2", "L3"])),
        length_m=read(values, "length", pos_number),
        material=read(values, "material", lambda x: choice(x, ["Cu", "Al"])).lower(),
        max_drop_pct=read(values, "max_drop", pos_number),
        hours_per_month=read(values, "hours", lambda x: non_negative(number(x))),
        profile=read(values, "profile", lambda x: choice(x, PROFILE_NAMES)),
        load_factor=read(values, "load_factor", share),
        min_section_mm2=t.min_section,
        note=note)