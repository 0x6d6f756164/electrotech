"""Loads: turn nameplate data into electrical power (P, Q, S) and current.

No Qt in here. Pure physics, so it can be tested and explained on its own.
"""
from dataclasses import dataclass
from math import acos, sqrt, tan


# ---------------------------------------------------------------- nameplate -> (P_kW, cos_phi)
# One small function per load type: "each load type is handled by its specifics".

def motor(p_mech_kw, eta, cos_phi):
    """The nameplate gives the SHAFT power (output), so the grid supplies more: P = P_mech / efficiency."""
    return p_mech_kw / eta, cos_phi


def lamp(p_w, cos_phi=1.0):
    """Incandescent: cos_phi = 1. LED drivers are lower (about 0.9)."""
    return p_w / 1000, cos_phi


def socket(p_kw, cos_phi=0.9, ku=1.0):
    """Sockets are rarely all used at once: ku (utilization factor) scales the rated power."""
    return p_kw * ku, cos_phi


def misc(p_kw, cos_phi):
    """Any other load given directly as active power."""
    return p_kw, cos_phi


# The UI will look a load type up in this dict instead of using if/elif chains.
LOAD_KINDS = {"motor": motor, "lamp": lamp, "socket": socket, "misc": misc}


# ---------------------------------------------------------------- power triangle
@dataclass(frozen=True)
class Power:
    p_kw: float      # active power
    q_kvar: float    # reactive power (positive = inductive)
    s_kva: float     # apparent power

    @property
    def cos_phi(self):
        return self.p_kw / self.s_kva if self.s_kva else 1.0     # an empty installation counts as cos_phi = 1

    def __add__(self, other):
        """Total of two loads: P and Q ADD, but S does not (it is recomputed from P and Q)."""
        p, q = self.p_kw + other.p_kw, self.q_kvar + other.q_kvar
        return Power(p, q, sqrt(p * p + q * q))

    def __mul__(self, n):
        """n identical units."""
        return Power(self.p_kw * n, self.q_kvar * n, self.s_kva * n)


def power_from_p(p_kw, cos_phi):
    """P and cos_phi -> full power triangle. Q = P * tan(phi)."""
    if not 0 < cos_phi <= 1:
        raise ValueError(f"cos_phi must be in ]0, 1], got {cos_phi}")
    return Power(p_kw, p_kw * tan(acos(cos_phi)), p_kw / cos_phi)


def power_from_s(s_kva, cos_phi):
    """When the schema gives kVA (like the data center one)."""
    return power_from_p(s_kva * cos_phi, cos_phi)


def unit_power(kind, **nameplate):
    """Power of ONE unit of a given load kind, e.g. unit_power("motor", p_mech_kw=7.5, eta=0.9, cos_phi=0.85)."""
    p_kw, cos_phi = LOAD_KINDS[kind](**nameplate)
    return power_from_p(p_kw, cos_phi)


# ---------------------------------------------------------------- current
def current_a(s_kva, phases, u):
    """Line current in amperes.

    phases = 1: u is the phase-neutral voltage (230 V)  ->  I = S / U
    phases = 3: u is the line voltage (400 V)           ->  I = S / (sqrt(3) * U)
    """
    return s_kva * 1000 / (u if phases == 1 else sqrt(3) * u)
