"""MV electricity bill: energy by time slot + fixed premium + reactive energy + the customer transformer's losses.

How it works (explained for the report):
  1. Every circuit has a daily PROFILE (the hours of the day it runs), a number of running hours per month and a LOAD FACTOR
     (share of the rated power really drawn). From these, the average active/reactive power of the whole installation
     is computed for each of the 24 hours of a day.
  2. Each hour belongs to a tariff time slot (pointe / pleines / creuses), which depends on the season.
  3. Transformer losses, every hour:  P0 + Pcc * (S / Sn)^2   (no-load losses are paid 24 h a day, load losses grow with S squared).
     They are measured on the MV side, so they are billed like consumed energy.
  4. Reactive energy: only the inductive kvarh above what the threshold cos phi allows is charged.
  5. A capacitor bank (qc_kvar) lowers Q every hour; the same bill is computed with and without it.
Simplification: a month is 30.4 average days and each circuit's load is spread evenly over the days it runs
(monthly averages, so short peaks are not seen). The tariff and transformer numbers are PLACEHOLDERS until the team's data replaces them.
"""
import json
from dataclasses import dataclass, field
from math import acos, ceil, sqrt, tan
from pathlib import Path
from typing import Optional

DATA = Path(__file__).resolve().parent.parent / "data"
DAYS_PER_MONTH = 365 / 12
SEASONS = ("hiver", "été")                 # winter = October to March, summer = April to September (6 months each)
MONTHS_PER_SEASON = 6

PROFILES = {                               # hours of the day (0-23) during which a circuit runs
    "24h": tuple(range(24)),
    "jour": tuple(range(8, 18)),           # 08:00 - 18:00
    "commerce": tuple(range(10, 22)),      # 10:00 - 22:00 (shops)
    "soir": tuple(range(18, 23)),          # 18:00 - 23:00
    "nuit": (23, 0, 1, 2, 3, 4, 5, 6),     # 23:00 - 07:00
}
PROFILE_NAMES = list(PROFILES)
STANDARD_TRANSFORMERS_KVA = (100, 160, 250, 400, 630, 1000, 1250, 1600, 2000, 2500)


# ---------------------------------------------------------------- tariff and transformer
@dataclass(frozen=True)
class TariffRow:
    slot: str            # "pointe", "pleines", "creuses"
    season: str          # "hiver", "été" or "toutes"
    start: int           # first hour of the slot (0-23)
    end: int             # hour at which it stops (excluded); smaller than start = it wraps over midnight
    price: float         # DH per kWh, before VAT

    def hours(self):
        if self.start == self.end:
            raise ValueError(f"Tranche « {self.slot} » : début et fin identiques")
        return list(range(self.start, self.end)) if self.start < self.end else list(range(self.start, 24)) + list(range(0, self.end))


@dataclass(frozen=True)
class Tariff:
    name: str
    provisional: bool
    vat_pct: float
    fixed_premium_dh_per_kw_month: float
    fixed_fee_dh_month: float
    subscribed_kw: Optional[float]          # None = estimated from the installation's load
    reactive_cos_threshold: float
    reactive_price_dh_per_kvarh: float
    rows: tuple

    @property
    def slots(self):
        return tuple(dict.fromkeys(r.slot for r in self.rows))

    def hourly(self, season):
        """For each of the 24 hours: (slot name, price). Every hour must be covered exactly once."""
        table = [None] * 24
        for row in self.rows:
            if row.season in (season, "toutes"):
                for h in row.hours():
                    if table[h] is not None:
                        raise ValueError(f"Tarif ({season}) : l'heure {h} h est couverte deux fois")
                    table[h] = (row.slot, row.price)
        missing = [h for h, entry in enumerate(table) if entry is None]
        if missing:
            raise ValueError(f"Tarif ({season}) : heures non couvertes : {missing}")
        return table


@dataclass(frozen=True)
class Transformer:
    s_kva: Optional[float] = None       # None = estimated
    p0_w: Optional[float] = None        # no-load losses
    pcc_w: Optional[float] = None       # load losses at the rated power
    provisional: bool = True


def load_tariff(path=DATA / "tariff.json"):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return Tariff(name=raw["name"], provisional=raw.get("_STATUS", "").startswith("PLACEHOLDER"), vat_pct=raw["vat_pct"],
                  fixed_premium_dh_per_kw_month=raw["fixed_premium_dh_per_kw_month"], fixed_fee_dh_month=raw["fixed_fee_dh_month"],
                  subscribed_kw=raw["subscribed_kw"], reactive_cos_threshold=raw["reactive"]["cos_phi_threshold"],
                  reactive_price_dh_per_kvarh=raw["reactive"]["price_dh_per_kvarh"],
                  rows=tuple(TariffRow(r["slot"], r["season"], r["start"], r["end"], r["price"]) for r in raw["slots"]))


def load_transformer(path=DATA / "transformer.json"):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return Transformer(raw["s_nominal_kva"], raw["p0_w"], raw["pcc_w"], raw.get("_STATUS", "").startswith("PLACEHOLDER"))


# ---------------------------------------------------------------- the installation's day
def hourly_load(circuits):
    """Average active (kW) and reactive (kvar) power of the installation for each hour of the day -> (p[24], q[24])."""
    p, q = [0.0] * 24, [0.0] * 24
    for c in circuits:
        hours = PROFILES[c.profile]
        if c.hours_per_month <= 0:
            continue
        days_running = c.hours_per_month / len(hours)
        if days_running > DAYS_PER_MONTH:
            raise ValueError(f"{c.name} : {c.hours_per_month:g} h/mois est impossible avec le profil « {c.profile} » "
                             f"(maximum {len(hours) * DAYS_PER_MONTH:.0f} h)")
        duty = days_running / DAYS_PER_MONTH            # share of the days of a month on which the circuit runs
        for h in hours:
            p[h] += c.power.p_kw * c.load_factor * duty
            q[h] += c.power.q_kvar * c.load_factor * duty
    return p, q


def resolve_transformer(transformer, load):
    """(Sn kVA, P0 W, Pcc W) with the missing values estimated."""
    p, q = load
    peak = max(sqrt(a * a + b * b) for a, b in zip(p, q))
    sn = transformer.s_kva or next((s for s in STANDARD_TRANSFORMERS_KVA if s >= peak), STANDARD_TRANSFORMERS_KVA[-1])
    return sn, transformer.p0_w if transformer.p0_w is not None else 2.5 * sn, transformer.pcc_w if transformer.pcc_w is not None else 12.0 * sn


# ---------------------------------------------------------------- the bill
@dataclass
class Bill:
    season: str
    kwh_load: dict
    kwh_loss: dict
    dh_load: dict
    dh_loss: dict
    inductive_kvarh: float
    excess_kvarh: float
    reactive_dh: float
    subscribed_kw: float
    fixed_dh: float
    total_ht: float
    vat: float
    total_ttc: float
    cos_phi: float

    @property
    def energy_ht(self):
        return sum(self.dh_load.values())

    @property
    def losses_ht(self):
        return sum(self.dh_loss.values())


def bill(load, tariff, transformer, season, qc_kvar=0.0):
    """One month of the given season, with a capacitor bank of qc_kvar (0 = none)."""
    p, q = load
    hourly = tariff.hourly(season)
    sn, p0, pcc = resolve_transformer(transformer, load)
    zero = lambda: dict.fromkeys(tariff.slots, 0.0)
    kwh_load, kwh_loss, dh_load, dh_loss = zero(), zero(), zero(), zero()
    inductive = 0.0
    for h in range(24):
        slot, price = hourly[h]
        q_net = q[h] - qc_kvar                                   # a bank that is too big gives a NEGATIVE value (leading)
        loss_kw = (p0 + pcc * (sqrt(p[h] ** 2 + q_net ** 2) / sn) ** 2) / 1000
        kwh_load[slot] += p[h] * DAYS_PER_MONTH
        kwh_loss[slot] += loss_kw * DAYS_PER_MONTH
        dh_load[slot] += p[h] * DAYS_PER_MONTH * price
        dh_loss[slot] += loss_kw * DAYS_PER_MONTH * price
        inductive += max(0.0, q_net) * DAYS_PER_MONTH           # leading reactive energy is not netted against inductive
    energy = sum(kwh_load.values())
    excess = max(0.0, inductive - tan(acos(tariff.reactive_cos_threshold)) * energy)
    reactive_dh = excess * tariff.reactive_price_dh_per_kvarh
    subscribed = tariff.subscribed_kw if tariff.subscribed_kw is not None else ceil(max(p) / 10) * 10
    fixed = tariff.fixed_premium_dh_per_kw_month * subscribed + tariff.fixed_fee_dh_month
    ht = sum(dh_load.values()) + sum(dh_loss.values()) + reactive_dh + fixed
    vat = ht * tariff.vat_pct / 100
    cos_phi = energy / sqrt(energy ** 2 + inductive ** 2) if energy > 0 else 1.0
    return Bill(season, kwh_load, kwh_loss, dh_load, dh_loss, inductive, excess, reactive_dh, subscribed, fixed, ht, vat, ht + vat, cos_phi)


@dataclass
class BillingResult:
    before: dict                # {season: Bill} without the capacitor bank
    after: dict                 # {season: Bill} with it
    qc_kvar: float
    transformer: tuple          # (Sn kVA, P0 W, Pcc W) really used
    provisional: bool

    def annual_ttc(self, which):
        return MONTHS_PER_SEASON * sum(b.total_ttc for b in getattr(self, which).values())

    @property
    def saving_year_ttc(self):
        return self.annual_ttc("before") - self.annual_ttc("after")


def compute_billing(circuits, qc_kvar=0.0, tariff=None, transformer=None):
    tariff = tariff or load_tariff()
    transformer = transformer or load_transformer()
    load = hourly_load(circuits)
    return BillingResult(before={s: bill(load, tariff, transformer, s) for s in SEASONS},
                         after={s: bill(load, tariff, transformer, s, qc_kvar) for s in SEASONS},
                         qc_kvar=qc_kvar, transformer=resolve_transformer(transformer, load),
                         provisional=tariff.provisional or transformer.provisional)
