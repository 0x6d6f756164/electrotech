"""Ready-made variants of an installation, to compare it with itself ("what if...?"). Each one changes a COPY of the project."""
from dataclasses import replace

from engine.balancing import apply_balance, balance_phases


def balanced(p):
    apply_balance(p.circuits, balance_phases(p.circuits, p.source))


def aluminium(p):
    for c in p.circuits:
        c.material = "al"


def copper(p):
    for c in p.circuits:
        c.material = "cu"


def hotter(p):
    p.defaults = replace(p.defaults, ambient_c=min(60.0, p.defaults.ambient_c + 10))


def no_compensation(p):
    p.target_cos = 0.5                                  # any real installation is already above this: no capacitor bank


def high_power_factor(p):
    p.target_cos = 0.98


SCENARIOS = {
    "balanced": ("Phases équilibrées", balanced),
    "aluminium": ("Câbles en aluminium", aluminium),
    "copper": ("Câbles en cuivre", copper),
    "hotter": ("Température ambiante + 10 °C", hotter),
    "no_compensation": ("Sans compensation", no_compensation),
    "cos98": ("cos φ cible 0,98", high_power_factor),
}
