"""Reactive power compensation with a capacitor bank."""
from dataclasses import dataclass
from math import acos, ceil, pi, sqrt, tan

from engine.loads import Power


@dataclass(frozen=True)
class Compensation:
    qc_needed_kvar: float       # exact reactive power to remove
    qc_installed_kvar: float    # rounded up to the bank's step size
    after: Power                # installation power after compensation
    c_delta_uf: float           # capacitance per capacitor if wired in delta (single-phase source: the one capacitor)
    c_star_uf: float            # ... or in star (3x bigger on a three-phase source)


def compensate(power, target_cos, source, step_kvar=5.0):
    """Capacitor bank needed to bring the power factor up to target_cos.

    Qc = P * (tan(phi_before) - tan(phi_target))   -> equivalently: Q_before - P * tan(phi_target)
    Rounded UP to a multiple of step_kvar (real banks come in steps), so the target is always reached.
    C = Qc / (n * omega * U^2): n capacitors (3, or 1 on a single-phase source), U = voltage across ONE capacitor
        (line voltage in delta, phase voltage in star).
    """
    needed = max(0.0, power.q_kvar - power.p_kw * tan(acos(target_cos)))
    installed = ceil(needed / step_kvar - 1e-9) * step_kvar if step_kvar else needed
    q_after = power.q_kvar - installed
    after = Power(power.p_kw, q_after, sqrt(power.p_kw ** 2 + q_after ** 2))

    n, omega = source.phases, 2 * pi * source.freq_hz

    def c_uf(u):
        return installed * 1000 / (n * omega * u ** 2) * 1e6
    return Compensation(needed, installed, after,
                        c_uf(source.v_line if n == 3 else source.v_phase), c_uf(source.v_phase))
