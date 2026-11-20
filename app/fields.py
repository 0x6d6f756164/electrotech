"""Description de chaque colonne du tableau des circuits : en-tête, affichage et lecture d'une modification.

Le modèle de tableau (ui/circuit_table_model.py) parcourt simplement FIELDS, ce qui permet d'ajouter
une colonne en ajoutant une seule entrée ici.
"""
import re
from dataclasses import dataclass
from typing import Callable

from engine.billing import PROFILE_NAMES
from engine.cables import INSULATIONS, METHODS
from engine.installation import Circuit
from engine.loads import power_from_s


# ---------------------------------------------------------------- fonctions de saisie (lèvent ValueError avec un message clair)
def number(text):
    # Convertit une chaîne en flottant en acceptant la virgule comme séparateur décimal.
    try:
        return float(text.strip().replace(",", "."))
    except ValueError:
        raise ValueError(f"« {text} » n'est pas un nombre") from None


def positive(value):
    # Vérifie que la valeur numérique est strictement positive.
    if value <= 0:
        raise ValueError("doit être strictement positif")
    return value


def non_negative(value):
    # Vérifie que la valeur numérique est positive ou nulle.
    if value < 0:
        raise ValueError("ne peut pas être négatif")
    return value


def whole_number(text):
    # Vérifie que le texte correspond à un entier supérieur ou égal à 1.
    n = number(text)
    if n != int(n) or n < 1:
        raise ValueError("doit être un entier supérieur ou égal à 1")
    return int(n)


def share(text):
    # Vérifie qu'une proportion ou un facteur est compris dans l'intervalle ]0, 1].
    k = number(text)
    if not 0 < k <= 1:
        raise ValueError("doit être compris entre 0 (exclu) et 1")
    return k


def optional_choice(text, options):
    # Retourne None si le champ est vide, sinon valide le choix parmi les options.
    return None if not text.strip() else choice(text, options)


def optional_number(text):
    # Retourne None si le champ est vide, sinon convertit le texte en nombre.
    return None if not text.strip() else number(text)


def choice(text, options):
    # Recherche une correspondance insensible à la casse dans la liste des options autorisées.
    match = next((o for o in options if o.lower() == text.strip().lower()), None)
    if match is None:
        raise ValueError("choisir parmi : " + ", ".join(options))
    return match


# ---------------------------------------------------------------- affectations nécessitant plusieurs étapes
def set_s(c, text):
    # Met à jour la puissance apparente du circuit tout en conservant son facteur de puissance actuel.
    c.power = power_from_s(positive(number(text)), c.power.cos_phi)


def set_cos(c, text):
    # Met à jour le cos φ du circuit en validant sa plage via power_from_s.
    c.power = power_from_s(c.power.s_kva, number(text))


CABLE_TEXT = re.compile(r"^\s*(?:\d+\s*[xX×gG]\s*)?(\d+(?:[.,]\d+)?)\s*(?:mm²|mm2)?\s*$")
POSE_NUMBERS = {"43": "E", "21": "C"}
WIRING = re.compile(r"^(3P|P)(\+N)?(\+PE)?$", re.I)


def cable_section(text):
    """Extrait la section d'un seul conducteur (ex. '6', '4x6', '3x2,5', '3G10', '2 x 6 mm²')."""
    # Retourne None si aucune section n'est saisie.
    text = text.strip()
    if not text:
        return None
    m = CABLE_TEXT.match(text)
    if not m:
        raise ValueError(f"« {text} » n'est pas une section (exemples : 6, 4x6, 3G10)")
    # Récupère la valeur numérique de la section unitaire et normalise la virgule.
    return float(m.group(1).replace(",", "."))


def set_section(c, text):
    # Enregistre la section installée du câble à partir du texte saisi.
    c.installed_section_mm2 = cable_section(text)


def set_phase(c, text):
    """Définit la phase (L1/L2/L3) ou ignore une mention de câblage ('3P+N', 'P+N'...) qui ne précise pas la phase."""
    # Conserve la phase actuelle si l'utilisateur saisit uniquement une notation de câblage.
    if WIRING.match(text.replace(" ", "")):
        return
    c.phase = choice(text, ["L1", "L2", "L3"])


def set_method(c, text):
    # Convertit un code NF C 15-100 si nécessaire puis vérifie qu'il correspond à un mode de pose connu.
    text = text.strip()
    c.method = optional_choice(POSE_NUMBERS.get(text, text), METHODS)


def set_ambient(c, text):
    # Enregistre la température ambiante propre au circuit, ou None pour revenir à la valeur par défaut.
    c.ambient_c = optional_number(text)


def set_breaker(c, text):
    # Enregistre le calibre du disjoncteur installé sous forme d'entier, ou None si laissé vide.
    value = optional_number(text)
    c.installed_breaker_a = None if value is None else int(value)


def blank_if_none(value):
    # Formate une valeur optionnelle en chaîne vide lorsqu'elle vaut None.
    return "" if value is None else f"{value:g}"


@dataclass(frozen=True)
class Field:
    header: str
    get: Callable[[Circuit], str]            # Extrait le texte à afficher dans la cellule à partir du circuit
    set: Callable[[Circuit, str], None]      # Applique la saisie utilisateur au circuit ou lève ValueError


# Définit l'ordre et le comportement de chaque colonne éditable du tableau des circuits.
FIELDS = [
    Field("Circuit", lambda c: c.name, lambda c, t: setattr(c, "name", t.strip() or c.name)),
    Field("Tableau", lambda c: c.board, lambda c, t: setattr(c, "board", t.strip() or c.board)),
    Field("Phases", lambda c: str(c.phases), lambda c, t: setattr(c, "phases", int(choice(t, ["1", "3"])))),
    Field("S (kVA)", lambda c: f"{c.power.s_kva:.4g}", set_s),
    Field("cos φ", lambda c: f"{c.power.cos_phi:.4g}", set_cos),
    Field("Phase", lambda c: c.phase, set_phase),
    Field("Longueur (m)", lambda c: f"{c.length_m:g}", lambda c, t: setattr(c, "length_m", positive(number(t)))),
    Field("Matériau", lambda c: c.material.capitalize(), lambda c, t: setattr(c, "material", choice(t, ["Cu", "Al"]).lower())),
    Field("Chute max (%)", lambda c: f"{c.max_drop_pct:g}", lambda c, t: setattr(c, "max_drop_pct", positive(number(t)))),
    Field("Chute amont (%)", lambda c: f"{c.upstream_drop_pct:g}", lambda c, t: setattr(c, "upstream_drop_pct", non_negative(number(t)))),
    Field("Section mini (mm²)", lambda c: f"{c.min_section_mm2:g}", lambda c, t: setattr(c, "min_section_mm2", positive(number(t)))),
    Field("Heures/mois", lambda c: f"{c.hours_per_month:g}", lambda c, t: setattr(c, "hours_per_month", non_negative(number(t)))),
    Field("Profil horaire", lambda c: c.profile, lambda c, t: setattr(c, "profile", choice(t, PROFILE_NAMES))),
    Field("Facteur de charge", lambda c: f"{c.load_factor:g}", lambda c, t: setattr(c, "load_factor", share(t))),
    Field("Mode de pose", lambda c: c.method or "", set_method),
    Field("Isolant", lambda c: c.insulation or "", lambda c, t: setattr(c, "insulation", optional_choice(t, INSULATIONS))),
    Field("Température (°C)", lambda c: blank_if_none(c.ambient_c), set_ambient),
    Field("Groupés", lambda c: str(c.grouped), lambda c, t: setattr(c, "grouped", whole_number(t))),
    Field("Section installée (mm²)", lambda c: blank_if_none(c.installed_section_mm2), set_section),
    Field("Calibre installé (A)", lambda c: blank_if_none(c.installed_breaker_a), set_breaker),
    Field("Remarque", lambda c: c.note, lambda c, t: setattr(c, "note", t.strip())),
]