"""Paramètres de modélisation du projet (température ambiante, cos phi par défaut selon le type de charge, limites de chute de tension...).
"""
import json
from pathlib import Path

# Localise le dossier data à la racine du projet.
DATA = Path(__file__).resolve().parent.parent / "data"

# Définit les valeurs par défaut si une hypothèse est absente du fichier JSON.
DEFAULTS = {"ambient_c": 30.0, "method": "C", "insulation": "PVC", "drop_lighting_pct": 3.0, "drop_other_pct": 5.0,
            "target_cos": 0.95, "cos_led": 0.9, "cos_lamp": 1.0, "cos_socket": 0.9, "ku_socket": 0.5, "ks": None}


def load_assumptions(path=DATA / "assumptions.json"):
    """Charge les valeurs par défaut puis applique celles du fichier. `provisional` vaut True tant que le statut est PLACEHOLDER."""
    try:
        # Lit et décode le fichier JSON en UTF-8.
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        # Utilise un dictionnaire vide si le fichier n'existe pas encore.
        raw = {}
    # Fusionne les valeurs par défaut avec les clés non vides qui ne commencent pas par '_'.
    values = {**DEFAULTS, **{k: v for k, v in raw.items() if not k.startswith("_") and v is not None}}
    # Indique si les hypothèses sont encore provisoires.
    values["provisional"] = raw.get("_STATUS", "PLACEHOLDER").startswith("PLACEHOLDER")
    return values


# Charge les hypothèses une fois au démarrage du module.
ASSUMPTIONS = load_assumptions()