"""Modèle de l'installation : une source et une liste de circuits, enregistrés dans/chargés depuis un fichier JSON."""
import json
from dataclasses import dataclass
from math import sqrt
from typing import Optional

from models.loads import Power, current_a, power_from_s


@dataclass
class Source:
    phases: int = 3             # 3 = triphasé (L1, L2, L3, N), 1 = monophasé (L1, N)
    v_phase: float = 230.0      # Tension simple (entre phase et neutre), en volts
    freq_hz: float = 50.0

    @property
    def v_line(self):
        """Retourne la tension composée (entre phases) = sqrt(3) * tension simple (~400 V), pertinente en triphasé."""
        return self.v_phase * sqrt(3)


@dataclass(frozen=True)
class Conditions:
    """Conditions de pose influençant l'intensité admissible d'un câble selon la NF C 15-100."""
    method: str = "C"           # Repère du mode de pose (B, C, E, F...)
    insulation: str = "PVC"     # Isolant PVC ou PR (polyéthylène réticulé)
    ambient_c: float = 30.0     # Température ambiante autour du câble (°C)
    grouped: int = 1            # Nombre de circuits partageant le même parcours ou conduit


@dataclass
class Circuit:
    name: str
    board: str
    phases: int                 # Nombre de phases du circuit (1 ou 3)
    power: Power                # Puissance totale du circuit (tous récepteurs confondus)
    phase: str = "L1"           # Phase d'affectation d'un circuit monophasé (sans effet si phases == 3)
    length_m: float = 20.0
    material: str = "cu"
    max_drop_pct: float = 5.0   # Limite de chute de tension (3 % éclairage, 5 % autres usages)
    hours_per_month: float = 0.0                     # Durée mensuelle de fonctionnement utilisée pour la facturation
    installed_section_mm2: Optional[float] = None    # Section déjà posée sur site (pour comparaison)
    installed_breaker_a: Optional[int] = None
    note: str = ""                                   # Remarque libre, par exemple le couplage moteur (« Couplage triangle »)
    method: Optional[str] = None                     # Mode de pose propre au circuit (None = valeur par défaut de l'installation)
    insulation: Optional[str] = None                 # Isolant propre au circuit (None = valeur par défaut)
    grouped: int = 1                                 # Nombre de circuits groupés réduisant l'intensité admissible
    profile: str = "24h"                             # Profil horaire journalier (voir PROFILES dans engine/billing.py)
    load_factor: float = 1.0                         # Part de la puissance nominale appelée en service (facturation uniquement)
    ambient_c: Optional[float] = None                # Température ambiante propre au circuit (None = valeur par défaut)
    min_section_mm2: float = 1.5                     # Section minimale autorisée (1,5 mm² éclairage, 2,5 mm² force selon NF C 15-100)
    upstream_drop_pct: float = 0.0                   # Chute de tension déjà consommée entre la source et le tableau du circuit (%)

    def current_a(self, source):
        # Calcule le courant d'emploi à partir de la tension simple en monophasé ou composée en triphasé.
        u = source.v_phase if self.phases == 1 else source.v_line
        return current_a(self.power.s_kva, self.phases, u)


def conditions_of(c, defaults):
    """Retourne les conditions effectives du circuit `c` en complétant les paramètres absents par les valeurs par défaut."""
    return Conditions(method=c.method or defaults.method, insulation=c.insulation or defaults.insulation,
                      ambient_c=defaults.ambient_c if c.ambient_c is None else c.ambient_c, grouped=c.grouped)


def validate(source, circuits):
    """Vérifie la cohérence physique de la source et des circuits, et lève ValueError en cas d'incompatibilité."""
    if source.phases not in (1, 3):
        raise ValueError("La source doit être monophasée (1) ou triphasée (3)")
    if source.phases == 1:
        bad = [c.name for c in circuits if c.phases == 3]
        if bad:
            raise ValueError("Une source monophasée ne peut pas alimenter des circuits triphasés : " + ", ".join(bad))


def load_installation(path):
    """Charge un fichier JSON d'installation et retourne (Source, liste de Circuit, dictionnaire brut)."""
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    source = Source(**raw["source"])
    # Instancie chaque circuit en appliquant les valeurs par défaut lorsque les champs optionnels sont absents.
    circuits = [
        Circuit(name=c["name"], board=c["board"], phases=c["phases"],
                power=power_from_s(c["s_kva"], c["cos_phi"]),
                phase=c.get("phase", "L1"), length_m=c["length_m"], material=c["material"],
                max_drop_pct=c["max_drop_pct"], hours_per_month=c.get("hours_per_month", 0.0),
                installed_section_mm2=c.get("installed_section_mm2"),
                installed_breaker_a=c.get("installed_breaker_a"), note=c.get("note", ""),
                method=c.get("method"), insulation=c.get("insulation"), grouped=c.get("grouped", 1),
                profile=c.get("profile", "24h"), load_factor=c.get("load_factor", 1.0),
                ambient_c=c.get("ambient_c"), min_section_mm2=c.get("min_section_mm2", 1.5), upstream_drop_pct=c.get("upstream_drop_pct", 0.0))
        for c in raw["circuits"]
    ]
    return source, circuits, raw


def circuit_to_dict(c):
    """Sérialise un Circuit dans le format dictionnaire attendu pour l'export JSON."""
    d = {"name": c.name, "board": c.board, "phases": c.phases,
         "s_kva": round(c.power.s_kva, 6), "cos_phi": round(c.power.cos_phi, 6),
         "length_m": c.length_m, "material": c.material, "max_drop_pct": c.max_drop_pct,
         "hours_per_month": c.hours_per_month}
    # N'écrit que les champs optionnels pertinents ou différents de leur valeur par défaut.
    if c.phases == 1:
        d["phase"] = c.phase
    if c.installed_section_mm2 is not None:
        d["installed_section_mm2"] = c.installed_section_mm2
    if c.installed_breaker_a is not None:
        d["installed_breaker_a"] = c.installed_breaker_a
    if c.note:
        d["note"] = c.note
    if c.method:
        d["method"] = c.method
    if c.insulation:
        d["insulation"] = c.insulation
    if c.grouped != 1:
        d["grouped"] = c.grouped
    if c.profile != "24h":
        d["profile"] = c.profile
    if c.load_factor != 1.0:
        d["load_factor"] = c.load_factor
    if c.ambient_c is not None:
        d["ambient_c"] = c.ambient_c
    if c.min_section_mm2 != 1.5:
        d["min_section_mm2"] = c.min_section_mm2
    if c.upstream_drop_pct:
        d["upstream_drop_pct"] = c.upstream_drop_pct
    return d


def save_installation(path, source, circuits, meta=None):
    """Enregistre une installation complète dans un fichier JSON en conservant les métadonnées (`meta`)."""
    raw = dict(meta or {})
    raw["source"] = {"phases": source.phases, "v_phase": source.v_phase, "freq_hz": source.freq_hz}
    raw["circuits"] = [circuit_to_dict(c) for c in circuits]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(raw, f, indent=1, ensure_ascii=False)