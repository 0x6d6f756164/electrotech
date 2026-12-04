"""Compensation de l'énergie réactive par batterie de condensateurs."""
from dataclasses import dataclass
from math import acos, ceil, pi, sqrt, tan

from models.loads import Power


@dataclass(frozen=True)
class Compensation:
    qc_needed_kvar: float       # Puissance réactive exacte à compenser (kvar)
    qc_installed_kvar: float    # Puissance réactive arrondie par excès au pas de gradin de la batterie (kvar)
    after: Power                # Bilan de puissance de l'installation après compensation
    c_delta_uf: float           # Capacité par condensateur en couplage triangle (ou unique en monophasé), en µF
    c_star_uf: float            # Capacité par condensateur en couplage étoile (µF)


def compensate(power, target_cos, source, step_kvar=5.0):
    """Calcule la batterie de condensateurs nécessaire pour atteindre `target_cos`.

    Qc = P * (tan(phi_avant) - tan(phi_cible)), soit Q_avant - P * tan(phi_cible).
    La valeur est arrondie au multiple supérieur de `step_kvar` afin d'atteindre au moins la cible.
    La capacité d'un condensateur vaut C = Qc / (n * omega * U^2), avec n condensateurs (3 en triphasé,
    1 en monophasé) et U la tension aux bornes d'un condensateur (tension composée en triangle, simple en étoile).
    """
    # Calcule la puissance réactive à compenser (nulle si le facteur de puissance est déjà suffisant).
    needed = max(0.0, power.q_kvar - power.p_kw * tan(acos(target_cos)))
    # Arrondit au gradin supérieur (avec une légère tolérance numérique) ou garde la valeur exacte si step_kvar vaut 0.
    installed = ceil(needed / step_kvar - 1e-9) * step_kvar if step_kvar else needed

    # Met à jour la puissance réactive et la puissance apparente résultante après compensation.
    q_after = power.q_kvar - installed
    after = Power(power.p_kw, q_after, sqrt(power.p_kw ** 2 + q_after ** 2))

    # Calcule les capacités en microfarads pour un montage triangle et pour un montage étoile.
    n, omega = source.phases, 2 * pi * source.freq_hz

    def c_uf(u):
        # Convertit kvar en var (* 1000) et farads en microfarads (* 1e6).
        return installed * 1000 / (n * omega * u ** 2) * 1e6

    return Compensation(needed, installed, after,
                        c_uf(source.v_line if n == 3 else source.v_phase), c_uf(source.v_phase))