"""The project's modelling choices (ambient temperature, default cos phi per load type, voltage-drop limits...).
They come from data/assumptions.json, which tools/intake.py fills from the 'Hypothèses' sheet of the team's workbook.
"""
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
DEFAULTS = {"ambient_c": 30.0, "method": "C", "insulation": "PVC", "drop_lighting_pct": 3.0, "drop_other_pct": 5.0,
            "target_cos": 0.95, "cos_led": 0.9, "cos_lamp": 1.0, "cos_socket": 0.9, "ku_socket": 0.5, "ks": None}


def load_assumptions(path=DATA / "assumptions.json"):
    """Defaults, overridden by the file. `provisional` is True while the file still carries the PLACEHOLDER status."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raw = {}
    values = {**DEFAULTS, **{k: v for k, v in raw.items() if not k.startswith("_") and v is not None}}
    values["provisional"] = raw.get("_STATUS", "PLACEHOLDER").startswith("PLACEHOLDER")
    return values


ASSUMPTIONS = load_assumptions()
