"""Charges : convertit les données de plaque signalétique en puissances électriques (P, Q, S) et en courant.
"""
from dataclasses import dataclass
from math import acos, sqrt, tan


# ---------------------------------------------------------------- plaque signalétique -> (P_kW, cos_phi)
# Une fonction dédiée par type de charge afin de traiter chaque cas selon ses caractéristiques propres.

def motor(p_mech_kw, eta, cos_phi):
    """Calcule la puissance active absorbée à partir de la puissance mécanique utile sur l'arbre et du rendement (P = P_méca / η)."""
    return p_mech_kw / eta, cos_phi


def lamp(p_w, cos_phi=1.0):
    """Convertit la puissance d'un luminaire en kilowatts et conserve son facteur de puissance (1 en résistif, plus faible sur driver LED)."""
    return p_w / 1000, cos_phi


def socket(p_kw, cos_phi=0.9, ku=1.0):
    """Pondère la puissance assignée d'une prise par le facteur d'utilisation ku (toutes les prises ne fonctionnant pas simultanément)."""
    return p_kw * ku, cos_phi


def misc(p_kw, cos_phi):
    """Retourne directement la puissance active et le facteur de puissance d'une charge générique."""
    return p_kw, cos_phi


# Associe chaque famille de charge à sa fonction de calcul pour éviter les chaînes de conditions dans l'interface.
LOAD_KINDS = {"motor": motor, "lamp": lamp, "socket": socket, "misc": misc}


# ---------------------------------------------------------------- triangle des puissances
@dataclass(frozen=True)
class Power:
    p_kw: float      # Puissance active (kW)
    q_kvar: float    # Puissance réactive (kvar ; positif = inductif)
    s_kva: float     # Puissance apparente (kVA)

    @property
    def cos_phi(self):
        # Retourne le facteur de puissance P / S (ou 1,0 en l'absence de puissance apparente).
        return self.p_kw / self.s_kva if self.s_kva else 1.0

    def __add__(self, other):
        """Additionne deux bilans de puissance : P et Q s'ajoutent algébriquement, S est recalculée quadratiquement."""
        p, q = self.p_kw + other.p_kw, self.q_kvar + other.q_kvar
        return Power(p, q, sqrt(p * p + q * q))

    def __mul__(self, n):
        """Multiplie les puissances par `n` unités identiques."""
        return Power(self.p_kw * n, self.q_kvar * n, self.s_kva * n)


def power_from_p(p_kw, cos_phi):
    """Construit le triangle des puissances (P, Q, S) à partir de la puissance active et du cos φ (Q = P * tan(phi))."""
    if not 0 < cos_phi <= 1:
        raise ValueError(f"cos_phi doit être compris dans ]0, 1], valeur reçue : {cos_phi}")
    return Power(p_kw, p_kw * tan(acos(cos_phi)), p_kw / cos_phi)


def power_from_s(s_kva, cos_phi):
    """Construit le triangle des puissances à partir de la puissance apparente en kVA et du cos φ."""
    return power_from_p(s_kva * cos_phi, cos_phi)


def unit_power(kind, **nameplate):
    """Calcule le triangle de puissance d'une unité pour le type de charge `kind` à partir de sa plaque signalétique."""
    p_kw, cos_phi = LOAD_KINDS[kind](**nameplate)
    return power_from_p(p_kw, cos_phi)


# ---------------------------------------------------------------- courant
def current_a(s_kva, phases, u):
    """Calcule le courant en ligne en ampères (I = S / U en monophasé, I = S / (sqrt(3) * U) en triphasé)."""
    return s_kva * 1000 / (u if phases == 1 else sqrt(3) * u)