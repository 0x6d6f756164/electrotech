"""Check the team's data workbook and load it into the program.

    python tools/intake.py check  donnees_projet.xlsx     # report only: what is filled, what is wrong, program vs hand calculations
    python tools/intake.py apply  donnees_projet.xlsx     # same check, then write data/*.json (old files are backed up first)

Sheets read: Intensités admissibles, Facteur température, Facteur groupement, Hypothèses, Tarif MT, Tranches, Transformateur,
Cas de référence câbles, Cas de référence global. ("Source" and "Circuits" are opened directly by the application.)
A sheet that is still empty is simply reported as "not delivered": nothing is overwritten for it.
"""
import json
import shutil
import sys
from datetime import datetime, time
from math import acos, sqrt, tan
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.assumptions import ASSUMPTIONS                                    # noqa: E402
from engine import cables                                                  # noqa: E402
from engine.billing import SEASONS, Tariff, TariffRow                      # noqa: E402
from engine.compensation import compensate                                 # noqa: E402
from engine.installation import Circuit, Conditions, Source                # noqa: E402
from engine.loads import Power, power_from_s                               # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "data"
SECTIONS = cables.SECTIONS


# ---------------------------------------------------------------- cell parsing
def text(v):
    return "" if v is None else str(v).strip()


def number(v):
    """None for an empty cell, a float otherwise (accepts '14 %', '0,95'). Raises ValueError for text."""
    if v is None or text(v) == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(text(v).replace(",", ".").replace("%", "").replace(" ", ""))
    except ValueError:
        raise ValueError(f"« {text(v)} » n'est pas un nombre") from None


def hour(v):
    """22, '22:00', '22h', time(22, 0) or an Excel time fraction -> 22. Minutes other than 00 are refused (hourly model)."""
    if v is None or text(v) == "":
        return None
    if isinstance(v, time):
        h, m = v.hour, v.minute
    elif isinstance(v, (int, float)):
        h, m = (round(v * 24), 0) if 0 < v < 1 else (int(v), 0)
    else:
        parts = text(v).lower().replace("h", ":").split(":")
        try:
            h, m = int(parts[0]), int(parts[1]) if len(parts) > 1 and parts[1] else 0
        except ValueError:
            raise ValueError(f"« {text(v)} » n'est pas une heure (hh:mm)") from None
    if m != 0:
        raise ValueError(f"« {text(v)} » : le modèle travaille à l'heure près (minutes = 00)")
    if not 0 <= h <= 24:
        raise ValueError(f"« {text(v)} » : heure hors de 0-24")
    return h % 24 if h == 24 else h


def season(v):
    s = text(v).lower().replace("é", "e")
    if s in ("hiver", "ete", "toutes", "toute", "toute l'annee", "annee"):
        return {"hiver": "hiver", "ete": "été"}.get(s, "toutes")
    raise ValueError(f"saison « {text(v)} » inconnue (hiver, été ou toutes)")


class Intake:
    """Reads the workbook once; `errors` stop the import, `warnings` do not."""

    def __init__(self, path):
        from openpyxl import load_workbook
        self.path = Path(path)
        self.errors, self.warnings, self.delivered, self.missing = [], [], [], []
        self.data = {}
        try:
            self.wb = load_workbook(self.path, data_only=True)
        except Exception as e:
            self.errors.append(f"Fichier Excel illisible : {e}")
            return
        for name, reader in (("Intensités admissibles", self.read_iz), ("Facteur température", self.read_temperature),
                             ("Facteur groupement", self.read_grouping), ("Hypothèses", self.read_assumptions),
                             ("Tarif MT", self.read_tariff), ("Transformateur", self.read_transformer),
                             ("Cas de référence câbles", self.read_cable_cases), ("Cas de référence global", self.read_global_cases)):
            if name not in self.wb.sheetnames:
                self.errors.append(f"Feuille « {name} » introuvable : le fichier n'est pas basé sur le modèle")
                continue
            try:
                reader(self.wb[name])
            except ValueError as e:
                self.errors.append(f"[{name}] {e}")
        # the tariff needs its two sheets together
        if "Tranches" in self.wb.sheetnames:
            self.finish_tariff()

    # ---- helpers
    def rows(self, sheet, first=2):
        return [(i, row) for i, row in enumerate(sheet.iter_rows(min_row=first, values_only=True), start=first) if any(text(c) for c in row)]

    def key_values(self, sheet):
        return {text(r[0]).lower(): (r[1], text(r[2]) if len(r) > 2 else "") for r in sheet.iter_rows(min_row=2, values_only=True) if text(r[0])}

    @staticmethod
    def find(kv, prefix):
        return next((v for k, v in kv.items() if k.startswith(prefix.lower())), (None, ""))

    def row_error(self, sheet, line, message):
        self.errors.append(f"[{sheet}] ligne {line} : {message}")

    # ---- cable capacity
    def read_iz(self, sheet):
        header = [number(c) if isinstance(c, (int, float)) else None for c in next(sheet.iter_rows(min_row=1, max_row=1, values_only=True))[4:4 + len(SECTIONS)]]
        if header != SECTIONS:
            raise ValueError(f"les colonnes de sections doivent être {SECTIONS} (trouvé : {header})")
        out = []
        for line, row in self.rows(sheet):
            values = [row[4 + i] for i in range(len(SECTIONS))]
            if not text(row[1]) and all(text(v) == "" for v in values):
                continue                                              # an untouched pre-filled row
            try:
                insulation, method, material, loaded = text(row[0]).upper(), text(row[1]).upper(), text(row[2]).capitalize(), number(row[3])
                if insulation not in ("PVC", "PR"):
                    raise ValueError(f"isolant « {text(row[0])} » : PVC ou PR")
                if material not in ("Cu", "Al"):
                    raise ValueError(f"matériau « {text(row[2])} » : Cu ou Al")
                if loaded not in (2, 3):
                    raise ValueError("conducteurs chargés : 2 ou 3")
                if not method:
                    raise ValueError("mode de pose (lettre) manquant")
                nums = [number(v) for v in values]
                if any(n is None for n in nums):
                    raise ValueError("toutes les sections doivent avoir une valeur (case vide trouvée)")
                if any(not 1 <= n <= 3000 for n in nums):
                    raise ValueError("valeur d'intensité hors de 1-3000 A")
                if any(b < a for a, b in zip(nums, nums[1:])):
                    self.warnings.append(f"[Intensités admissibles] ligne {line} : l'intensité devrait croître avec la section")
                if not text(row[4 + len(SECTIONS)]):
                    self.warnings.append(f"[Intensités admissibles] ligne {line} : source (tableau de la norme) non renseignée")
                out.append({"insulation": insulation, "method": method, "material": material.lower(), "loaded_conductors": int(loaded), "values": nums})
            except ValueError as e:
                self.row_error("Intensités admissibles", line, str(e))
        keys = [(r["insulation"], r["method"], r["material"], r["loaded_conductors"]) for r in out]
        for k in {k for k in keys if keys.count(k) > 1}:
            self.errors.append(f"[Intensités admissibles] combinaison en double : {k}")
        self.mark("Intensités admissibles", out, f"{len(out)} tableau(x)")
        if out:
            self.data["iz_tables"] = out

    def read_temperature(self, sheet):
        out = {"PVC": {}, "PR": {}}
        for line, row in self.rows(sheet):
            try:
                t = number(row[0])
                for col, ins in ((1, "PVC"), (2, "PR")):
                    k = number(row[col])
                    if k is not None:
                        if not 0.3 <= k <= 1.5:
                            raise ValueError(f"facteur {k:g} hors de 0,3-1,5")
                        out[ins][f"{t:g}"] = k
            except (ValueError, TypeError) as e:
                self.row_error("Facteur température", line, str(e))
        for ins, table in out.items():
            ks = [table[k] for k in sorted(table, key=float)]
            if table and any(b > a for a, b in zip(ks, ks[1:])):
                self.warnings.append(f"[Facteur température] {ins} : le facteur devrait décroître quand la température monte")
            if table and "30" in table and abs(table["30"] - 1) > 1e-9:
                self.warnings.append(f"[Facteur température] {ins} : le facteur à 30 °C vaut {table['30']:g} (1 attendu)")
        out = {ins: t for ins, t in out.items() if t}
        self.mark("Facteur température", out, "isolant(s) : " + ", ".join(out))
        if out:
            self.data["k_temperature"] = out

    def read_grouping(self, sheet):
        out = {}
        for line, row in self.rows(sheet):
            try:
                n, k = number(row[0]), number(row[1])
                if k is None:
                    continue
                if n is None or n < 1 or n != int(n):
                    raise ValueError("nombre de circuits : entier ≥ 1")
                if not 0.1 <= k <= 1.0:
                    raise ValueError(f"facteur {k:g} hors de 0,1-1")
                out.setdefault(text(row[2]).upper() or "default", {})[str(int(n))] = k
            except ValueError as e:
                self.row_error("Facteur groupement", line, str(e))
        for method, table in out.items():
            ks = [table[n] for n in sorted(table, key=int)]
            if any(b > a for a, b in zip(ks, ks[1:])):
                self.warnings.append(f"[Facteur groupement] {method} : le facteur devrait décroître avec le nombre de circuits")
            if "1" in table and table["1"] != 1.0:
                self.warnings.append(f"[Facteur groupement] {method} : le facteur pour 1 circuit vaut {table['1']:g} (1 attendu)")
        self.mark("Facteur groupement", out, "mode(s) de pose : " + ", ".join(out))
        if out:
            self.data["k_grouping"] = out

    # ---- hypotheses
    def read_assumptions(self, sheet):
        kv, out = self.key_values(sheet), {}
        spec = (("température ambiante", "ambient_c", number, (-20, 70)), ("mode de pose", "method", lambda v: text(v).upper() or None, None),
                ("isolant", "insulation", lambda v: text(v).upper() or None, None),
                ("chute de tension maximale éclairage", "drop_lighting_pct", number, (0.5, 15)),
                ("chute de tension maximale autres", "drop_other_pct", number, (0.5, 15)),
                ("cos φ cible", "target_cos", number, (0.5, 1.0)), ("cos φ par défaut : lampes led", "cos_led", number, (0.3, 1.0)),
                ("cos φ par défaut : lampes classiques", "cos_lamp", number, (0.3, 1.0)), ("cos φ par défaut : prises", "cos_socket", number, (0.3, 1.0)),
                ("facteur d'utilisation des prises", "ku_socket", number, (0.01, 1.0)), ("facteur de simultanéité", "ks", number, (0.01, 1.0)))
        for prefix, key, parse, bounds in spec:
            try:
                value = parse(self.find(kv, prefix)[0])
            except ValueError as e:
                self.errors.append(f"[Hypothèses] « {prefix} » : {e}")
                continue
            if value is None:
                continue
            if bounds and not bounds[0] <= value <= bounds[1]:
                self.errors.append(f"[Hypothèses] « {prefix} » : {value:g} hors de {bounds[0]:g}-{bounds[1]:g}")
                continue
            out[key] = value
        if out.get("insulation") not in (None, "PVC", "PR"):
            self.errors.append("[Hypothèses] isolant retenu : PVC ou PR")
        self.mark("Hypothèses", out, f"{len(out)} valeur(s)")
        if out:
            self.data["assumptions"] = out

    # ---- tariff and transformer
    def read_tariff(self, sheet):
        kv, t = self.key_values(sheet), {}
        for prefix, key in (("nom du tarif", "name"), ("date de la grille", "date"), ("document", "source"),
                            ("règle énergie réactive", "reactive_rule")):
            t[key] = text(self.find(kv, prefix)[0])
        for prefix, key in (("puissance souscrite", "subscribed_kw"), ("prime fixe", "fixed_premium_dh_per_kw_month"), ("redevance fixe", "fixed_fee_dh_month"),
                            ("tva", "vat_pct"), ("seuil de cos", "cos_threshold"), ("prix de l'énergie réactive", "reactive_price")):
            try:
                t[key] = number(self.find(kv, prefix)[0])
            except ValueError as e:
                self.errors.append(f"[Tarif MT] « {prefix} » : {e}")
        if all(v in (None, "") for v in t.values()):
            self.mark("Tarif MT", [], "")
            return
        self.mark("Tarif MT", [t], "paramètres du tarif")
        for key, label in (("fixed_premium_dh_per_kw_month", "prime fixe"), ("vat_pct", "TVA"), ("cos_threshold", "seuil de cos φ"), ("reactive_price", "prix de l'énergie réactive")):
            if t.get(key) is None:
                self.errors.append(f"[Tarif MT] « {label} » manquant")
        if t.get("cos_threshold") is not None and not 0.5 <= t["cos_threshold"] <= 1:
            self.errors.append("[Tarif MT] seuil de cos φ hors de 0,5-1")
        if not t.get("source"):
            self.warnings.append("[Tarif MT] document / lien source non renseigné")
        self.data["tariff"] = t

    def finish_tariff(self):
        sheet = self.wb["Tranches"]
        rows = []
        for line, row in self.rows(sheet):
            if not text(row[0]) or all(text(c) == "" for c in row[1:5]):
                continue
            try:
                start, end, price = hour(row[2]), hour(row[3]), number(row[4])
                if start is None or end is None or price is None:
                    raise ValueError("saison, début, fin et prix sont obligatoires")
                if price <= 0:
                    raise ValueError("le prix doit être positif")
                rows.append({"slot": text(row[0]).lower(), "season": season(row[1]), "start": start, "end": end, "price": price})
            except ValueError as e:
                self.row_error("Tranches", line, str(e))
        self.mark("Tranches", rows, f"{len(rows)} tranche(s)")
        tariff = self.data.get("tariff")
        if rows and tariff is None:
            self.errors.append("[Tranches] remplie mais la feuille « Tarif MT » est vide")
        elif tariff is not None and not rows:
            self.errors.append("[Tarif MT] rempli mais la feuille « Tranches » est vide")
        elif rows:
            try:                                                                  # every hour of both seasons covered exactly once?
                probe = Tariff("x", False, 0, 0, 0, None, 0.8, 0, tuple(TariffRow(r["slot"], r["season"], r["start"], r["end"], r["price"]) for r in rows))
                for s in SEASONS:
                    probe.hourly(s)
            except ValueError as e:
                self.errors.append(f"[Tranches] {e}")
            tariff["slots"] = rows

    def read_transformer(self, sheet):
        kv, t = self.key_values(sheet), {}
        for prefix, key, label in (("puissance nominale", "s_nominal_kva", "puissance nominale"), ("tension primaire", "u1_v", "tension primaire"),
                                   ("tension secondaire", "u2_v", "tension secondaire"), ("pertes à vide", "p0_w", "pertes à vide"),
                                   ("pertes en charge", "pcc_w", "pertes en charge"), ("tension de court-circuit", "ucc_pct", "ucc")):
            try:
                v = number(self.find(kv, prefix)[0])
            except ValueError as e:
                self.errors.append(f"[Transformateur] « {label} » : {e}")
                continue
            if v is not None:
                if v <= 0:
                    self.errors.append(f"[Transformateur] « {label} » doit être positif")
                t[key] = v
        t["origin"] = text(self.find(kv, "origine")[0])
        if t.get("s_nominal_kva") and t.get("pcc_w") and t["pcc_w"] > 0.05 * t["s_nominal_kva"] * 1000:
            self.warnings.append("[Transformateur] pertes en charge > 5 % de Sn : vérifier l'unité (W, pas kW)")
        if t.get("s_nominal_kva") and t.get("p0_w") and t["p0_w"] > 0.02 * t["s_nominal_kva"] * 1000:
            self.warnings.append("[Transformateur] pertes à vide > 2 % de Sn : vérifier l'unité (W, pas kW)")
        has = {k for k in t if k != "origin"}
        self.mark("Transformateur", has, f"{len(has)} valeur(s)")
        if has:
            self.data["transformer"] = t

    # ---- hand-calculated reference cases
    def read_cable_cases(self, sheet):
        header = [text(c).lower() for c in next(sheet.iter_rows(min_row=1, max_row=1, values_only=True))]
        col = lambda *names: next((i for i, h in enumerate(header) if any(h.startswith(n) for n in names)), None)
        c = {k: col(*n) for k, n in dict(id=("identifiant",), desc=("description",), phases=("phases",), s=("s (kva)",), cos=("cos",), length=("longueur",),
                                         material=("matériau",), pose=("mode de pose",), ib=("ib",), breaker=("calibre",), section=("section",),
                                         drop=("chute",), insulation=("isolant",), temp=("température",), grouped=("circuits groupés", "groupés")).items()}
        out = []
        for line, row in self.rows(sheet):
            get = lambda k: row[c[k]] if c[k] is not None and c[k] < len(row) else None
            if number(get("s")) is None:
                continue                                                             # inputs not given: untouched case
            try:
                out.append({"id": text(get("id")) or f"ligne {line}", "phases": int(number(get("phases"))), "s_kva": number(get("s")), "cos_phi": number(get("cos")),
                            "length_m": number(get("length")), "material": text(get("material")).lower() or "cu", "method": text(get("pose")).upper() or None,
                            "insulation": text(get("insulation")).upper() or None, "ambient_c": number(get("temp")), "grouped": int(number(get("grouped")) or 1),
                            "expected": {k: number(get(k)) for k in ("ib", "breaker", "section", "drop")}})
            except (ValueError, TypeError) as e:
                self.row_error("Cas de référence câbles", line, f"entrées incomplètes ou invalides ({e})")
        self.mark("Cas de référence câbles", out, f"{len(out)} cas")
        if out:
            self.data["cable_cases"] = out

    def read_global_cases(self, sheet):
        out = []
        for line, row in self.rows(sheet):
            try:
                p, q, target = number(row[2]), number(row[3]), number(row[4])
                if p is None or q is None or target is None:
                    continue
                out.append({"id": text(row[0]) or f"ligne {line}", "p_kw": p, "q_kvar": q, "target_cos": target,
                            "expected_qc": number(row[5]), "expected_c_uf": number(row[6]), "expected_bill": number(row[7])})
            except (ValueError, IndexError) as e:
                self.row_error("Cas de référence global", line, str(e))
        self.mark("Cas de référence global", out, f"{len(out)} cas")
        if out:
            self.data["global_cases"] = out

    def mark(self, sheet, content, detail):
        (self.delivered if content else self.missing).append(f"{sheet} ({detail})" if content else sheet)

    # ---------------------------------------------------------------- comparison program vs hand calculations
    def compare_cases(self):
        lines = []
        for case in self.data.get("cable_cases", []):
            conditions = Conditions(case["method"] or ASSUMPTIONS["method"], case["insulation"] or ASSUMPTIONS["insulation"],
                                    case["ambient_c"] if case["ambient_c"] is not None else ASSUMPTIONS["ambient_c"], case["grouped"])
            source = Source(phases=3 if case["phases"] == 3 else 1)
            circuit = Circuit("cas", "B", case["phases"], power_from_s(case["s_kva"], case["cos_phi"]), length_m=case["length_m"] or 20.0, material=case["material"])
            try:
                ib = circuit.current_a(source)
                r = cables.size_circuit(ib, circuit.length_m, case["phases"], case["material"], case["cos_phi"], conditions=conditions, max_drop_pct=ASSUMPTIONS["drop_other_pct"])
            except ValueError as e:
                lines.append(f"{case['id']} : le programme ne peut pas calculer ce cas ({e})")
                continue
            mine = {"ib": ib, "breaker": r.breaker_a, "section": r.section_mm2, "drop": r.drop_pct}
            tol = {"ib": lambda a, b: abs(a - b) <= 0.01 * abs(b), "breaker": lambda a, b: a == b, "section": lambda a, b: a == b, "drop": lambda a, b: abs(a - b) <= 0.05}
            parts, bad = [], 0
            for k, label in (("ib", "Ib"), ("breaker", "calibre"), ("section", "section"), ("drop", "chute")):
                want = case["expected"][k]
                if want is None:
                    continue
                ok = tol[k](mine[k], want)
                bad += not ok
                parts.append(f"{label} {mine[k]:.2f} vs {want:g} {'OK' if ok else 'ÉCART'}")
            lines.append(f"{case['id']} : " + " | ".join(parts) + (f"   [{bad} écart(s)]" if bad else "   [conforme]") + ("   (tables provisoires)" if r.provisional else ""))
        source = Source()
        for case in self.data.get("global_cases", []):
            power = Power(case["p_kw"], case["q_kvar"], sqrt(case["p_kw"] ** 2 + case["q_kvar"] ** 2))
            comp = compensate(power, case["target_cos"], source, step_kvar=None)
            parts = []
            if case["expected_qc"] is not None:
                parts.append(f"Qc {comp.qc_needed_kvar:.2f} vs {case['expected_qc']:g} " + ("OK" if abs(comp.qc_needed_kvar - case["expected_qc"]) <= 0.01 * case["expected_qc"] else "ÉCART"))
            if case["expected_c_uf"] is not None:
                for label, value in (("triangle", comp.c_delta_uf), ("étoile", comp.c_star_uf)):
                    if abs(value - case["expected_c_uf"]) <= 0.02 * case["expected_c_uf"]:
                        parts.append(f"C {value:.1f} µF = valeur attendue en {label}")
                        break
                else:
                    parts.append(f"C : attendu {case['expected_c_uf']:g} µF, programme {comp.c_delta_uf:.1f} (triangle) / {comp.c_star_uf:.1f} (étoile) ÉCART")
            if case["expected_bill"] is not None:
                parts.append("facture attendue notée : non vérifiable automatiquement (dépend des profils horaires)")
            lines.append(f"{case['id']} : " + (" | ".join(parts) or "rien à comparer"))
        return lines

    # ---------------------------------------------------------------- report
    def report(self):
        out = [f"Fichier : {self.path.name}", ""]
        out += ["Livré :"] + [f"  + {d}" for d in self.delivered] if self.delivered else ["Livré : rien pour l'instant"]
        out += ["", "Pas encore rempli : " + (", ".join(self.missing) if self.missing else "rien")]
        if self.errors:
            out += ["", f"ERREURS ({len(self.errors)}) : à corriger avant l'import"] + [f"  ! {e}" for e in self.errors]
        if self.warnings:
            out += ["", f"Avertissements ({len(self.warnings)}) :"] + [f"  ? {w}" for w in self.warnings]
        cases = self.compare_cases() if not self.errors else []
        if cases:
            out += ["", "Programme contre calculs à la main :"] + [f"  {c}" for c in cases]
        out += ["", "Résultat : " + ("PRÊT À IMPORTER" if not self.errors and self.delivered else "rien à importer" if not self.errors else "import impossible tant que des erreurs subsistent")]
        return "\n".join(out)

    # ---------------------------------------------------------------- write data/*.json
    def apply(self, data_dir=DATA):
        """Write the delivered data. Refuses if there are errors. Old files are copied to data/backup_<date>/ first."""
        if self.errors:
            raise ValueError("Import refusé : corrigez d'abord les erreurs")
        data_dir = Path(data_dir)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        source = f"VERIFIED - imported from {self.path.name} on {stamp[:8]}"
        written, backup = [], data_dir / f"backup_{stamp}"

        def save(name, content):
            target = data_dir / name
            if target.exists():
                backup.mkdir(exist_ok=True)
                shutil.copy2(target, backup / name)
            target.write_text(json.dumps(content, indent=1, ensure_ascii=False), encoding="utf-8")
            written.append(name)

        def current(name):
            p = data_dir / name
            return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

        if {"iz_tables", "k_temperature", "k_grouping"} & set(self.data):
            c = current("cables.json")
            if "iz_tables" in self.data:
                c["iz_tables"] = self.data["iz_tables"]
                c["methods"] = sorted({r["method"] for r in self.data["iz_tables"]})
            if "k_temperature" in self.data:
                c["k_temperature"] = {**c.get("k_temperature", {}), **self.data["k_temperature"]}
            if "k_grouping" in self.data:
                c["k_grouping"] = self.data["k_grouping"] if "default" in self.data["k_grouping"] else {**self.data["k_grouping"], "default": c["k_grouping"]["default"]}
            if "k_temperature" in self.data and "k_grouping" in self.data:
                c["_STATUS"] = source + " (capacity tables, temperature and grouping factors)"
            save("cables.json", c)
        if "tariff" in self.data and "slots" in self.data["tariff"]:
            t = self.data["tariff"]
            save("tariff.json", {"_STATUS": source, "name": t["name"] or "Tarif MT", "date": t["date"], "source": t["source"], "vat_pct": t["vat_pct"],
                                 "fixed_premium_dh_per_kw_month": t["fixed_premium_dh_per_kw_month"], "fixed_fee_dh_month": t.get("fixed_fee_dh_month") or 0.0,
                                 "subscribed_kw": t.get("subscribed_kw"),
                                 "reactive": {"cos_phi_threshold": t["cos_threshold"], "price_dh_per_kvarh": t["reactive_price"], "rule_text": t["reactive_rule"]},
                                 "slots": t["slots"]})
        if "transformer" in self.data:
            t = self.data["transformer"]
            complete = all(k in t for k in ("s_nominal_kva", "p0_w", "pcc_w"))
            save("transformer.json", {"_STATUS": source if complete else "PLACEHOLDER - partial data from " + self.path.name,
                                      "s_nominal_kva": t.get("s_nominal_kva"), "p0_w": t.get("p0_w"), "pcc_w": t.get("pcc_w"),
                                      "u1_v": t.get("u1_v"), "u2_v": t.get("u2_v"), "ucc_pct": t.get("ucc_pct"), "origin": t["origin"]})
        if "assumptions" in self.data:
            a = {**{k: v for k, v in current("assumptions.json").items()}, **self.data["assumptions"]}
            a["_STATUS"] = source
            save("assumptions.json", a)
        if "cable_cases" in self.data or "global_cases" in self.data:
            save("reference_cases.json", {"cable_cases": self.data.get("cable_cases", []), "global_cases": self.data.get("global_cases", [])})
        return written


def main(argv):
    if len(argv) != 3 or argv[1] not in ("check", "apply"):
        print(__doc__)
        return 2
    intake = Intake(argv[2])
    print(intake.report())
    if argv[1] == "apply":
        if intake.errors:
            return 1
        written = intake.apply()
        print("\nÉcrit dans data/ :", ", ".join(written) if written else "rien (aucune feuille livrée)")
    return 1 if intake.errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
