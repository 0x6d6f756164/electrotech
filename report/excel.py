"""Export Excel des résultats"""
import re
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from controllers import tables
from controllers.fields import FIELDS
from models.billing import SEASONS
from ui import theme

# Prépare les couleurs d'en-tête et de mise en évidence des lignes non conformes à partir du thème clair.
HEADER_FILL = PatternFill("solid", fgColor=theme.palette("clair")["header_bg"].lstrip("#"))
RED_FILL = PatternFill("solid", fgColor=theme.palette("clair")["danger_bg"].lstrip("#"))
NUMBER = re.compile(r"^-?\d+(\.\d+)?$")


def as_cell(value):
    """Convertit les chaînes numériques brutes (ex. « 36.96 ») en nombres afin qu'Excel puisse les exploiter."""
    if isinstance(value, str) and NUMBER.match(value):
        return float(value) if "." in value else int(value)
    return value


def write_table(ws, headers, rows, red_rows=(), first_row=1, widths=True):
    # Écrit la ligne d'en-tête stylisée puis remplit chaque ligne de données.
    for col, h in enumerate(headers, start=1):
        c = ws.cell(row=first_row, column=col, value=h)
        c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), HEADER_FILL, Alignment(wrap_text=True, vertical="center")
    for r, row in enumerate(rows):
        for col, value in enumerate(row, start=1):
            c = ws.cell(row=first_row + 1 + r, column=col, value=as_cell(value))
            # Colore les lignes signalées pour mettre en évidence les écarts ou non-conformités.
            if r in red_rows:
                c.fill = RED_FILL
    # Ajuste automatiquement la largeur des colonnes dans des bornes lisibles.
    if widths:
        for col in range(1, len(headers) + 1):
            longest = max([len(str(headers[col - 1]))] + [len(str(row[col - 1])) for row in rows])
            ws.column_dimensions[get_column_letter(col)].width = min(48, max(11, longest + 2))
    return first_row + len(rows) + 1


def export_excel(project, path, comparison=None):
    """Génère le classeur Excel complet de l'étude à l'emplacement `path`, avec la comparaison si fournie."""
    result = project.result
    wb = Workbook()

    # Remplit la feuille de synthèse avec l'en-tête du rapport et les indicateurs clés.
    ws = wb.active
    ws.title = "Résumé"
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 38, 120
    ws["A1"], ws["B1"] = "Rapport de dimensionnement électrique", f"Généré le {datetime.now():%d/%m/%Y %H:%M}"
    ws["A1"].font = Font(bold=True, size=14)
    for r, (label, value) in enumerate(tables.summary_lines(project), start=3):
        ws.cell(row=r, column=1, value=label).font = Font(bold=True, color="B00020" if label == "ATTENTION" else "000000")
        ws.cell(row=r, column=2, value=value).alignment = Alignment(wrap_text=True, vertical="top")

    # Recopie les données d'entrée des circuits afin que le classeur reste autonome.
    ws = wb.create_sheet("Circuits")
    write_table(ws, [f.header for f in FIELDS], [[f.get(c) for f in FIELDS] for c in project.circuits])

    # Ajoute les feuilles correspondant aux résultats de dimensionnement, de bilan de puissance et de courants.
    ws = wb.create_sheet("Câbles")
    write_table(ws, *tables.cable_table(result))

    ws = wb.create_sheet("Puissances")
    end = write_table(ws, *tables.power_table(result))
    ws.cell(row=end + 2, column=1, value=tables.compensation_text(project)).alignment = Alignment(wrap_text=True)

    ws = wb.create_sheet("Courants")
    write_table(ws, *tables.current_table(result))

    # Ajoute la feuille de facturation moyenne tension par saison lorsque la facturation est disponible.
    ws = wb.create_sheet("Facture MT")
    row = 1
    if result.billing is None:
        ws.cell(row=1, column=1, value=tables.billing_text(result))
    else:
        for season in SEASONS:
            ws.cell(row=row, column=1, value=f"Mois d'{season}").font = Font(bold=True, size=12)
            row = write_table(ws, *tables.billing_table(result, season), first_row=row + 1) + 2
        ws.cell(row=row, column=1, value=tables.billing_text(result)).alignment = Alignment(wrap_text=True)
        ws.column_dimensions["A"].width = 52

    # Ajoute une feuille dédiée lorsque deux installations sont comparées.
    if comparison is not None:
        ws = wb.create_sheet("Comparaison")
        ws["A1"], ws["B1"] = "A", comparison.a.name
        ws["A2"], ws["B2"] = "B", comparison.b.name
        headers, rows, verdicts = tables.comparison_table(comparison)
        write_table(ws, headers, rows, red_rows=[i for i, v in enumerate(verdicts) if v == "worse"], first_row=4)

    wb.save(path)