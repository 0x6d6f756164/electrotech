"""Variantes prêtes à l'emploi d'une installation pour se comparer à elle-même (« et si... ? »). Chacune modifie une COPIE du projet.

Un scénario peut comporter UNE valeur réglable (par exemple un écart de température) : `Scenario.param` la décrit
et la fenêtre affiche un champ dédié. 

`change(project, value)` reçoit toujours la valeur (None sans paramètre).
"""
from dataclasses import dataclass, replace
from typing import Callable, Optional

from models.balancing import apply_balance, balance_phases

# Plafond correspondant à la dernière ligne du tableau de correction de température dans data/cables.json.
MAX_AMBIENT_C = 60.0


@dataclass(frozen=True)
class Param:
    """Valeur réglable d'un scénario : libellé du champ et plage autorisée."""
    label: str
    default: float
    minimum: float
    maximum: float
    decimals: int = 0
    prefix: str = ""
    suffix: str = ""


@dataclass(frozen=True)
class Scenario:
    label: str                          # Intitulé dans la liste ; « {v} » est remplacé par la valeur choisie dans le titre de B
    change: Callable                    # Fonction change(project, value) qui modifie la copie du projet
    param: Optional[Param] = None

    def title(self, value=None):
        # Insère la valeur choisie dans le libellé du scénario lorsqu'il possède un paramètre.
        return self.label.format(v=f"{value:g}") if self.param and value is not None else self.label


def balanced(p, value=None):
    # Équilibre les circuits monophasés sur les phases de la copie du projet.
    apply_balance(p.circuits, balance_phases(p.circuits, p.source))


def aluminium(p, value=None):
    # Passe tous les câbles de la copie en aluminium.
    for c in p.circuits:
        c.material = "al"


def copper(p, value=None):
    # Passe tous les câbles de la copie en cuivre.
    for c in p.circuits:
        c.material = "cu"


def hotter(p, value):
    # Augmente la température ambiante par défaut tout en restant sous le plafond de la table.
    p.defaults = replace(p.defaults, ambient_c=min(MAX_AMBIENT_C, p.defaults.ambient_c + value))


def load_growth(p, value):
    # Applique une hausse en pourcentage à la puissance de chaque circuit.
    for c in p.circuits:
        c.power = c.power * (1 + value / 100)


def no_compensation(p, value=None):
    # Abaisse le cos φ cible sous les valeurs usuelles afin d'éviter l'ajout d'une batterie de condensateurs.
    p.target_cos = 0.5


def other_power_factor(p, value):
    # Définit le facteur de puissance cible demandé pour la variante.
    p.target_cos = value


# Catalogue des scénarios de simulation disponibles dans l'onglet de comparaison.
SCENARIOS = {
    "balanced": Scenario("Phases équilibrées", balanced),
    "aluminium": Scenario("Câbles en aluminium", aluminium),
    "copper": Scenario("Câbles en cuivre", copper),
    "hotter": Scenario("Température ambiante + {v} °C", hotter,
                       Param("Degrés à ajouter à la température ambiante", 10, 1, 30, 0, "+ ", " °C")),
    "growth": Scenario("Charges + {v} %", load_growth, Param("Augmentation de toutes les charges", 20, 1, 100, 0, "+ ", " %")),
    "no_compensation": Scenario("Sans compensation", no_compensation),
    "cos_target": Scenario("cos φ cible {v}", other_power_factor,
                           Param("cos φ cible du scénario", 0.98, 0.80, 1.00, 2)),
}