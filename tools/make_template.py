"""Builds data/templates/donnees_projet_template.xlsx : the ONE workbook the data/analysis team fills in.

    python tools/make_template.py

Only the sheets "Source" and "Circuits" are read by the program today (app/importer.py).
The other sheets define the exact layout of the data we still need; they are read when the matching
feature (billing, sizing tables, tests) is built.
"""
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.fields import FIELDS                      # noqa: E402  (same headers as the application table)
from app.importer import SOURCE_LABELS             # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "data" / "templates" / "donnees_projet_template.xlsx"
HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")       # yellow = to fill in
SECTIONS = [1.5, 2.5, 4, 6, 10, 16, 25, 35, 50, 70, 95, 120, 150, 185, 240]

README = [
    ("Fichier de données du mini-projet : à remplir par l'équipe analyse / données", True),
    ("Cases jaunes = à remplir. Ne changez pas les noms des feuilles ni les titres de colonnes (le programme les lit).", False),
    ("Décimales : virgule ou point acceptés. Cellule inconnue : laissez vide (ne mettez pas 0).", False),
    ("Pour chaque donnée normative ou tarifaire, indiquez la SOURCE (norme + numéro de tableau, ou document + date).", False),
    ("", False),
    ("PRIORITÉS (ce qui bloque quoi)", True),
    ("1. Intensités admissibles + Facteur température + Facteur groupement + Hypothèses : sans eux, les sections de câbles ne sont pas fiables.", False),
    ("2. Tarif MT + Tranches : sans eux, pas de facture.", False),
    ("3. Transformateur : pertes du transformateur client MT dans la facture.", False),
    ("4. Source + Circuits de l'installation étudiée (centre commercial) : alimente la comparaison.", False),
    ("5. Factures réelles : sert à vérifier le calcul de facture.", False),
    ("6. Cas de référence calculés à la main : deviennent les tests automatiques du programme.", False),
    ("", False),
    ("Feuille Circuits : une ligne = un circuit. Si une ligne regroupe plusieurs récepteurs identiques, S = puissance TOTALE du circuit.", False),
    ("La ligne « EXEMPLE » est ignorée par le programme : copiez-la, modifiez-la, ou supprimez-la.", False),
]


def style_header(ws, headers, row=1):
    for col, text in enumerate(headers, start=1):
        c = ws.cell(row=row, column=col, value=text)
        c.font, c.fill = Font(bold=True, color="FFFFFF"), HEADER_FILL
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(col)].width = max(14, min(34, len(str(text)) + 4))
    ws.freeze_panes = ws.cell(row=row + 1, column=1)


def table_sheet(wb, name, headers, rows=(), widths=None):
    ws = wb.create_sheet(name)
    style_header(ws, headers)
    for r, values in enumerate(rows, start=2):
        for col, value in enumerate(values, start=1):
            ws.cell(row=r, column=col, value=value)
    for r in range(2, 2 + max(len(rows), 12)):                       # yellow input zone
        for col in range(1, len(headers) + 1):
            if ws.cell(row=r, column=col).value is None:
                ws.cell(row=r, column=col).fill = INPUT_FILL
    for col, w in (widths or {}).items():
        ws.column_dimensions[get_column_letter(col)].width = w
    return ws


def key_value_sheet(wb, name, items):
    ws = wb.create_sheet(name)
    style_header(ws, ["Paramètre", "Valeur", "Source / remarque"])
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width, ws.column_dimensions["C"].width = 46, 20, 60
    for r, (label, default) in enumerate(items, start=2):
        ws.cell(row=r, column=1, value=label)
        ws.cell(row=r, column=2, value=default).fill = INPUT_FILL
        ws.cell(row=r, column=3).fill = INPUT_FILL
    return ws


def build():
    wb = Workbook()
    ws = wb.active
    ws.title = "Lisez-moi"
    ws.column_dimensions["A"].width = 140
    for r, (text, bold) in enumerate(README, start=1):
        ws.cell(row=r, column=1, value=text).font = Font(bold=bold, size=12 if bold else 11)
        ws.cell(row=r, column=1).alignment = Alignment(wrap_text=True)

    key_value_sheet(wb, "Source", list(zip(SOURCE_LABELS, (3, 230, 50))))

    # ---- circuits: same columns as the table in the application
    headers = [f.header for f in FIELDS]
    example = {"Circuit": "EXEMPLE - PDU 1.1", "Tableau": "UPS1", "Phases": 1, "S (kVA)": 8.5, "cos φ": 0.95, "Phase": "L1",
               "Longueur (m)": 20, "Matériau": "Cu", "Chute max (%)": 5, "Heures/mois": 720, "Profil horaire": "24h", "Facteur de charge": 0.6, "Mode de pose": "C", "Isolant": "PVC",
               "Groupés": 1, "Section installée (mm²)": 10, "Calibre installé (A)": 40}
    ws = table_sheet(wb, "Circuits", headers, [[example.get(h) for h in headers]])
    for col in range(1, len(headers) + 1):
        ws.cell(row=2, column=col).font = Font(italic=True, color="808080")
    for header, options in (("Phases", "1,3"), ("Profil horaire", "24h,jour,commerce,soir,nuit"), ("Phase", "L1,L2,L3"), ("Matériau", "Cu,Al"), ("Mode de pose", "B,C,E,F"), ("Isolant", "PVC,PR")):
        dv = DataValidation(type="list", formula1=f'"{options}"', allow_blank=True)
        ws.add_data_validation(dv)
        letter = get_column_letter(headers.index(header) + 1)
        dv.add(f"{letter}2:{letter}300")
    ws["A1"].comment = None

    key_value_sheet(wb, "Transformateur", [
        ("Puissance nominale (kVA)", None), ("Tension primaire (V)", None), ("Tension secondaire (V)", None),
        ("Pertes à vide P0 (W)", None), ("Pertes en charge Pcc à la puissance nominale (W)", None),
        ("Tension de court-circuit ucc (%)", None), ("Origine des valeurs (plaque, fiche constructeur, catalogue)", None)])

    key_value_sheet(wb, "Tarif MT", [
        ("Nom du tarif (grille ONEE ou autre)", None), ("Date de la grille", None), ("Document / lien source", None),
        ("Puissance souscrite (kW)", None), ("Prime fixe (DH par kW et par mois)", None), ("Redevance fixe (DH par mois)", None),
        ("TVA (%)", None), ("Règle énergie réactive (décrire : seuil, pénalité ou bonification)", None),
        ("Seuil de cos φ de l'énergie réactive", None), ("Prix de l'énergie réactive (DH par kvarh)", None)])

    table_sheet(wb, "Tranches", ["Tranche horaire", "Saison", "Début (hh:mm)", "Fin (hh:mm)", "Prix (DH par kWh)", "Source / remarque"],
                [["Heures creuses"], ["Heures pleines"], ["Heures de pointe"]])

    table_sheet(wb, "Factures", ["Mois", "Heures creuses (kWh)", "Heures pleines (kWh)", "Heures de pointe (kWh)",
                                 "Énergie réactive (kvarh)", "Puissance maximale appelée (kW)", "Montant HT (DH)", "Montant TTC (DH)"])

    combos = [[iso, "", mat, n] for iso in ("PVC", "PR") for mat in ("Cu", "Al") for n in (2, 3)]
    table_sheet(wb, "Intensités admissibles", ["Isolant", "Mode de pose (lettre)", "Matériau", "Conducteurs chargés"] + SECTIONS +
                ["Source (tableau + page de la norme)"], combos)

    table_sheet(wb, "Facteur température", ["Température ambiante (°C)", "PVC", "PR", "Source"], [[t] for t in range(10, 65, 5)])
    table_sheet(wb, "Facteur groupement", ["Nombre de circuits ou de câbles", "Facteur", "Mode de pose concerné", "Source"],
                [[n] for n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 12, 16, 20)])

    key_value_sheet(wb, "Hypothèses", [
        ("Température ambiante retenue (°C)", None), ("Mode de pose retenu (lettre)", None), ("Isolant retenu (PVC ou PR)", None),
        ("Chute de tension maximale éclairage (%)", None), ("Chute de tension maximale autres usages (%)", None),
        ("cos φ cible de l'installation", None), ("cos φ par défaut : lampes LED", None), ("cos φ par défaut : lampes classiques", None),
        ("cos φ par défaut : prises de courant", None), ("Facteur d'utilisation des prises (Ku)", None),
        ("Facteur de simultanéité retenu (Ks)", None), ("Autres hypothèses importantes", None)])

    table_sheet(wb, "Cas de référence câbles", ["Identifiant", "Description", "Phases", "S (kVA)", "cos φ", "Longueur (m)", "Matériau",
                                                "Mode de pose", "Ib (A)", "Calibre (A)", "Section (mm²)", "Chute de tension (%)",
                                                "Méthode et références du calcul à la main",
                                                "Isolant", "Température ambiante (°C)", "Circuits groupés"],
                [[f"CAS-{i}"] for i in range(1, 6)])
    table_sheet(wb, "Cas de référence global", ["Identifiant", "Description", "P totale (kW)", "Q totale (kvar)", "cos φ cible",
                                                "Qc attendu (kvar)", "C attendue (µF)", "Facture attendue (DH)", "Méthode et références"],
                [[f"GLOB-{i}"] for i in range(1, 4)])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT)
    return OUT


if __name__ == "__main__":
    print("written:", build())
