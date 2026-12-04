"""Facture d'électricité moyenne tension : énergie par tranche horaire + prime fixe + énergie réactive + pertes du transformateur abonné.

Principe de calcul :
1. Chaque circuit possède un PROFIL journalier (heures de fonctionnement dans la journée), un nombre d'heures d'utilisation
   par mois et un FACTEUR DE CHARGE (part de la puissance nominale réellement appelée). Cela permet de calculer les puissances
   actives et réactives moyennes de l'installation pour chacune des 24 heures d'une journée.
2. Chaque heure appartient à une tranche tarifaire (pointe / pleines / creuses) selon la saison.
3. Pertes du transformateur à chaque heure : P0 + Pcc * (S / Sn)^2 (les pertes à vide sont comptées 24 h/24,
   les pertes en charge augmentent avec le carré de S). Mesurées côté MT, elles sont facturées comme de l'énergie consommée.
4. Énergie réactive : seuls les kvarh inductifs dépassant le seuil autorisé par le cos φ sont facturés.
5. Une batterie de condensateurs (qc_kvar) réduit Q à chaque heure ; la facture est calculée avec et sans batterie.
Hypothèse simplificatrice : un mois compte 30,4 jours moyens et la charge de chaque circuit est répartie uniformément
sur ses jours de fonctionnement (moyennes mensuelles, sans capter les pointes brèves). Les paramètres tarifaires et du
transformateur proviennent de data/tariff.json et data/transformer.json
"""
import json
from dataclasses import dataclass
from math import acos, ceil, sqrt, tan
from pathlib import Path
from typing import Optional

# Localise le dossier data et définit la durée moyenne d'un mois ainsi que les deux saisons tarifaires.
DATA = Path(__file__).resolve().parent.parent / "data"
DAYS_PER_MONTH = 365 / 12
SEASONS = ("hiver", "été")
MONTHS_PER_SEASON = 6

# Définit les heures actives (0 à 23) associées à chaque profil horaire.
PROFILES = {
    "24h": tuple(range(24)),
    "jour": tuple(range(8, 18)),
    "commerce": tuple(range(10, 22)),
    "soir": tuple(range(18, 23)),
    "nuit": (23, 0, 1, 2, 3, 4, 5, 6),
}
PROFILE_NAMES = list(PROFILES)
STANDARD_TRANSFORMERS_KVA = (100, 160, 250, 400, 630, 1000, 1250, 1600, 2000, 2500)


# ---------------------------------------------------------------- tarification et transformateur
@dataclass(frozen=True)
class TariffRow:
    slot: str            # Nom de la tranche horaire ("pointe", "pleines", "creuses")
    season: str          # Saison concernée ("hiver", "été" ou "toutes")
    start: int           # Heure de début de la tranche (0-23)
    end: int             # Heure de fin exclue (inférieure à start si la tranche traverse minuit)
    price: float         # Prix du kWh hors taxes (DH/kWh)

    def hours(self):
        # Retourne la liste des heures couvertes par la tranche, y compris lorsqu'elle passe par minuit.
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
    subscribed_kw: Optional[float]          # Puissance souscrite en kW (None = estimée à partir de la charge de l'installation)
    reactive_cos_threshold: float
    reactive_price_dh_per_kvarh: float
    rows: tuple
    reactive_penalty_pct_per_001: float = 0.0     # Majoration (% de la facture) par tranche de 0,01 sous le seuil de cos φ (0 = désactivée)

    @property
    def slots(self):
        # Retourne les noms des tranches tarifaires dans leur ordre d'apparition sans doublon.
        return tuple(dict.fromkeys(r.slot for r in self.rows))

    def hourly(self, season):
        """Associe chaque heure de la journée (0 à 23) à un couple (tranche, prix) pour la saison choisie."""
        table = [None] * 24
        for row in self.rows:
            if row.season in (season, "toutes"):
                for h in row.hours():
                    # Signale un chevauchement si deux règles tarifaires couvrent la même heure.
                    if table[h] is not None:
                        raise ValueError(f"Tarif ({season}) : l'heure {h} h est couverte deux fois")
                    table[h] = (row.slot, row.price)
        # Vérifie que toutes les heures de la journée sont bien renseignées.
        missing = [h for h, entry in enumerate(table) if entry is None]
        if missing:
            raise ValueError(f"Tarif ({season}) : heures non couvertes : {missing}")
        return table


@dataclass(frozen=True)
class Transformer:
    s_kva: Optional[float] = None       # Puissance nominale du transformateur en kVA (None = estimée)
    p0_w: Optional[float] = None        # Pertes à vide (W)
    pcc_w: Optional[float] = None       # Pertes en charge à puissance nominale (W)
    provisional: bool = True


def load_tariff(path=DATA / "tariff.json"):
    # Charge la grille tarifaire depuis le fichier JSON et vérifie si les valeurs sont provisoires.
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return Tariff(name=raw["name"], provisional=raw.get("_STATUS", "").startswith("PLACEHOLDER"), vat_pct=raw["vat_pct"],
                  fixed_premium_dh_per_kw_month=raw["fixed_premium_dh_per_kw_month"], fixed_fee_dh_month=raw["fixed_fee_dh_month"],
                  subscribed_kw=raw["subscribed_kw"], reactive_cos_threshold=raw["reactive"]["cos_phi_threshold"],
                  reactive_price_dh_per_kvarh=raw["reactive"].get("price_dh_per_kvarh") or 0.0,
                  reactive_penalty_pct_per_001=raw["reactive"].get("penalty_pct_per_0_01") or 0.0,
                  rows=tuple(TariffRow(r["slot"], r["season"], r["start"], r["end"], r["price"]) for r in raw["slots"]))


def load_transformer(path=DATA / "transformer.json"):
    # Charge les caractéristiques du transformateur depuis le fichier JSON.
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return Transformer(raw["s_nominal_kva"], raw["p0_w"], raw["pcc_w"], raw.get("_STATUS", "").startswith("PLACEHOLDER"))


# ---------------------------------------------------------------- profil journalier de l'installation
def hourly_load(circuits):
    """Calcule la puissance active (kW) et réactive (kvar) moyenne de l'installation heure par heure -> (p[24], q[24])."""
    p, q = [0.0] * 24, [0.0] * 24
    for c in circuits:
        hours = PROFILES[c.profile]
        if c.hours_per_month <= 0:
            continue
        # Déduit le nombre de jours de fonctionnement mensuels et vérifie qu'il ne dépasse pas la durée d'un mois.
        days_running = c.hours_per_month / len(hours)
        if days_running > DAYS_PER_MONTH:
            raise ValueError(f"{c.name} : {c.hours_per_month:g} h/mois est impossible avec le profil « {c.profile} » "
                             f"(maximum {len(hours) * DAYS_PER_MONTH:.0f} h)")
        # Répartit la puissance moyenne pondérée par le facteur de charge et la part de jours actifs sur les heures du profil.
        duty = days_running / DAYS_PER_MONTH
        for h in hours:
            p[h] += c.power.p_kw * c.load_factor * duty
            q[h] += c.power.q_kvar * c.load_factor * duty
    return p, q


def resolve_transformer(transformer, load):
    """Retourne (Sn kVA, P0 W, Pcc W) en estimant les paramètres manquants à partir de la pointe de charge."""
    p, q = load
    peak = max(sqrt(a * a + b * b) for a, b in zip(p, q))
    sn = transformer.s_kva or next((s for s in STANDARD_TRANSFORMERS_KVA if s >= peak), STANDARD_TRANSFORMERS_KVA[-1])
    return sn, transformer.p0_w if transformer.p0_w is not None else 2.5 * sn, transformer.pcc_w if transformer.pcc_w is not None else 12.0 * sn


# ---------------------------------------------------------------- calcul de la facture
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
        # Calcule le coût hors taxes de l'énergie active consommée par les charges sur toutes les tranches.
        return sum(self.dh_load.values())

    @property
    def losses_ht(self):
        # Calcule le coût hors taxes des pertes du transformateur sur toutes les tranches.
        return sum(self.dh_loss.values())


def bill(load, tariff, transformer, season, qc_kvar=0.0):
    """Calcule la facture d'un mois type pour la saison donnée, avec une batterie de condensateurs de qc_kvar (0 = aucune)."""
    p, q = load
    hourly = tariff.hourly(season)
    sn, p0, pcc = resolve_transformer(transformer, load)
    zero = lambda: dict.fromkeys(tariff.slots, 0.0)
    kwh_load, kwh_loss, dh_load, dh_loss = zero(), zero(), zero(), zero()
    inductive = 0.0

    # Cumule heure par heure l'énergie active des charges, les pertes du transformateur et l'énergie réactive inductive.
    for h in range(24):
        slot, price = hourly[h]
        # Soustrait la puissance réactive fournie par la batterie (une valeur négative correspond à un régime capacitif).
        q_net = q[h] - qc_kvar
        loss_kw = (p0 + pcc * (sqrt(p[h] ** 2 + q_net ** 2) / sn) ** 2) / 1000
        kwh_load[slot] += p[h] * DAYS_PER_MONTH
        kwh_loss[slot] += loss_kw * DAYS_PER_MONTH
        dh_load[slot] += p[h] * DAYS_PER_MONTH * price
        dh_loss[slot] += loss_kw * DAYS_PER_MONTH * price
        # N'additionne que la composante inductive afin qu'un excès capacitif ne compense pas les heures inductives.
        inductive += max(0.0, q_net) * DAYS_PER_MONTH

    # Calcule l'excédent réactif facturable au-delà du seuil autorisé par le cos φ de référence.
    energy = sum(kwh_load.values())
    excess = max(0.0, inductive - tan(acos(tariff.reactive_cos_threshold)) * energy)
    reactive_dh = excess * tariff.reactive_price_dh_per_kvarh

    # Détermine la puissance souscrite, la prime fixe et le facteur de puissance moyen mensuel.
    subscribed = tariff.subscribed_kw if tariff.subscribed_kw is not None else ceil(max(p) / 10) * 10
    fixed = tariff.fixed_premium_dh_per_kw_month * subscribed + tariff.fixed_fee_dh_month
    cos_phi = energy / sqrt(energy ** 2 + inductive ** 2) if energy > 0 else 1.0

    # Assemble le montant hors taxes et applique la pénalité de cos φ si la règle est active et le seuil dépassé.
    ht = sum(dh_load.values()) + sum(dh_loss.values()) + reactive_dh + fixed
    if tariff.reactive_penalty_pct_per_001 and cos_phi < tariff.reactive_cos_threshold:
        steps = (tariff.reactive_cos_threshold - cos_phi) / 0.01
        penalty = ht * tariff.reactive_penalty_pct_per_001 * steps / 100
        reactive_dh += penalty
        ht += penalty

    # Ajoute la TVA pour obtenir le total mensuel TTC.
    vat = ht * tariff.vat_pct / 100
    return Bill(season, kwh_load, kwh_loss, dh_load, dh_loss, inductive, excess, reactive_dh, subscribed, fixed, ht, vat, ht + vat, cos_phi)


@dataclass
class BillingResult:
    before: dict                # Factures mensuelles par saison sans batterie de condensateurs ({saison: Bill})
    after: dict                 # Factures mensuelles par saison avec batterie de condensateurs ({saison: Bill})
    qc_kvar: float
    transformer: tuple          # Caractéristiques effectives du transformateur (Sn kVA, P0 W, Pcc W)
    provisional: bool

    def annual_ttc(self, which):
        # Calcule le montant TTC annuel ("before" ou "after") en multipliant chaque saison par son nombre de mois.
        return MONTHS_PER_SEASON * sum(b.total_ttc for b in getattr(self, which).values())

    @property
    def saving_year_ttc(self):
        # Retourne l'économie annuelle TTC apportée par la batterie de condensateurs.
        return self.annual_ttc("before") - self.annual_ttc("after")


def compute_billing(circuits, qc_kvar=0.0, tariff=None, transformer=None):
    """Calcule la facturation complète avant et après compensation pour toutes les saisons."""
    tariff = tariff or load_tariff()
    transformer = transformer or load_transformer()
    load = hourly_load(circuits)
    return BillingResult(before={s: bill(load, tariff, transformer, s) for s in SEASONS},
                         after={s: bill(load, tariff, transformer, s, qc_kvar) for s in SEASONS},
                         qc_kvar=qc_kvar, transformer=resolve_transformer(transformer, load),
                         provisional=tariff.provisional or transformer.provisional)