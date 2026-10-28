"""Excel export of the results: one sheet per tab of the window, same numbers (they come from app/tables.py)."""
import re
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app import tables
from app.fields import FIELDS
from engine.billing import SEASONS

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
RED_FILL = PatternFill("solid", fgColor="F8D7DA")
NUMBER = re.compile(r"^-?\d+(\.\d+)?$")


def as_cell(value):
    """The tables hold formatted text ("36.96"): turn plain numbers back into numbers so Excel can compute with them."""
    if isinstance(value, str) and NUMBER.match(value):
        return float(value) if "." in value else int(value)
    return value


def write_table(ws, headers, rows, red_rows=(), first_row=1, widths=True):
    for col, h in enumerate(headers, start=1):
        c = ws.cell(row=first_row, column=col, value=h)
        c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), HEADER_FILL, Alignment(wrap_text=True, vertical="center")
    for r, row in enumerate(rows):
        for col, value in enumerate(row, start=1):
            c = ws.cell(row=first_row + 1 + r, column=col, value=as_cell(value))
            if r in red_rows:
                c.fill = RED_FILL
    if widths:
        for col in range(1, len(headers) + 1):
            longest = max([len(str(headers[col - 1]))] + [len(str(row[col - 1])) for row in rows])
            ws.column_dimensions[get_column_letter(col)].width = min(48, max(11, longest + 2))
    return first_row + len(rows) + 1


def export_excel(project, path):
    result = project.result
    wb = Workbook()

    ws = wb.active
    ws.title = "Résumé"
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 38, 120
    ws["A1"], ws["B1"] = "Rapport de dimensionnement électrique", f"Généré le {datetime.now():%d/%m/%Y %H:%M}"
    ws["A1"].font = Font(bold=True, size=14)
    for r, (label, value) in enumerate(tables.summary_lines(project), start=3):
        ws.cell(row=r, column=1, value=label).font = Font(bold=True, color="B00020" if label == "ATTENTION" else "000000")
        ws.cell(row=r, column=2, value=value).alignment = Alignment(wrap_text=True, vertical="top")

    ws = wb.create_sheet("Circuits")                                    # the inputs, so the file is self-contained
    write_table(ws, [f.header for f in FIELDS], [[f.get(c) for f in FIELDS] for c in project.circuits])

    ws = wb.create_sheet("Câbles")
    write_table(ws, *tables.cable_table(result))

    ws = wb.create_sheet("Puissances")
    end = write_table(ws, *tables.power_table(result))
    ws.cell(row=end + 2, column=1, value=tables.compensation_text(project)).alignment = Alignment(wrap_text=True)

    ws = wb.create_sheet("Courants")
    write_table(ws, *tables.current_table(result))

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
    wb.save(path)
