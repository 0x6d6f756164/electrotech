"""Turn any supported file into plain rows: {sheet name: [row, row, ...]} (a row = a tuple of cell values, None for an empty cell).

    .xlsx .xlsm    Excel                      (openpyxl)
    .ods           LibreOffice / OpenDocument (read here with the standard library only: an .ods file is a zip holding content.xml)
    .xls           old Excel                  (needs the optional library xlrd)
    .csv .tsv .txt delimited text             (separator found automatically: ; , tab |  ; UTF-8 or Windows-1252 accents)

For a text file the only sheet is called "Circuits". Lines that start with # before the header give the source
parameters (they become a "Source" sheet), for example:   # Tension simple (V);230
Everything after this step (finding the columns, parsing the values) is the same for every format: see app/importer.py.
"""
import csv
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

DELIMITERS = [";", "\t", ",", "|"]                      # the first one wins when two are equally frequent
ODS = {"office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0", "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
       "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0"}
MAX_EMPTY_RUN = 64                                      # ODS files repeat empty cells/rows up to a million times: never expand that


def tag(prefix, name):
    return "{%s}%s" % (ODS[prefix], name)


def trim(rows):
    """Remove the empty cells at the end of each row and the empty rows at the end of the sheet."""
    rows = [tuple(row) for row in rows]
    rows = [row[:max([i + 1 for i, v in enumerate(row) if v not in (None, "")] or [0])] for row in rows]
    while rows and not rows[-1]:
        rows.pop()
    return rows


# ---------------------------------------------------------------- Excel
def read_xlsx(path):
    from openpyxl import load_workbook                  # imported here so JSON / CSV use does not need openpyxl
    try:
        wb = load_workbook(path, data_only=True, read_only=True)
        sheets = {ws.title: trim(ws.iter_rows(values_only=True)) for ws in wb.worksheets}
        wb.close()
    except Exception as e:                              # not a zip, corrupted, wrong format...
        raise ValueError(f"Fichier Excel illisible : {e}") from None
    return sheets


def read_xls(path):
    try:
        import xlrd
    except ImportError:
        raise ValueError("Lecture des anciens fichiers .xls : installez la bibliothèque xlrd (pip install xlrd) "
                         "ou enregistrez le fichier au format .xlsx depuis Excel") from None
    try:
        book = xlrd.open_workbook(str(path))
        return {sheet.name: trim([[None if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK) else cell.value for cell in sheet.row(r)]
                                  for r in range(sheet.nrows)]) for sheet in book.sheets()}
    except Exception as e:
        raise ValueError(f"Fichier .xls illisible : {e}") from None


# ---------------------------------------------------------------- OpenDocument (.ods)
def ods_cell_value(cell):
    kind = cell.get(tag("office", "value-type"))
    if kind in ("float", "percentage", "currency"):
        return float(cell.get(tag("office", "value")))
    if kind == "boolean":
        return cell.get(tag("office", "boolean-value")) == "true"
    if kind in ("date", "time"):
        return cell.get(tag("office", f"{kind}-value"))
    if kind == "string":
        paragraphs = ["".join(p.itertext()) for p in cell.findall(tag("text", "p"))]
        return "\n".join(paragraphs) if paragraphs else cell.get(tag("office", "string-value"))
    return None


def read_ods(path):
    try:
        with zipfile.ZipFile(path) as z:
            root = ET.fromstring(z.read("content.xml"))
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as e:
        raise ValueError(f"Fichier .ods illisible : {e}") from None
    sheets = {}
    for table in root.iter(tag("table", "table")):
        rows = []
        for row in table.iter(tag("table", "table-row")):
            cells = []
            for cell in row:
                if cell.tag not in (tag("table", "table-cell"), tag("table", "covered-table-cell")):
                    continue
                value, repeat = ods_cell_value(cell), int(cell.get(tag("table", "number-columns-repeated"), 1))
                cells += [value] * (min(repeat, MAX_EMPTY_RUN) if value is None else repeat)
            repeat = int(row.get(tag("table", "number-rows-repeated"), 1))
            empty = all(v is None for v in cells)
            rows += [cells] * (1 if empty else min(repeat, 1000))
        sheets[table.get(tag("table", "name"))] = trim(rows)
    return sheets


# ---------------------------------------------------------------- delimited text
def decode(raw):
    for encoding in ("utf-8-sig", "cp1252"):            # Excel in French saves CSV as Windows-1252 ("ANSI")
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            pass
    return raw.decode("latin-1")


def read_delimited(path):
    lines = decode(Path(path).read_bytes()).splitlines()
    comments, data = [], []
    for line in lines:
        if not line.strip():
            continue
        if line.lstrip().startswith("#") and not data:  # parameter lines before the header
            comments.append(line.lstrip().lstrip("#").strip())
        else:
            data.append(line)
    if not data:
        raise ValueError("Le fichier est vide (aucune ligne de données)")
    delimiter = max(DELIMITERS, key=lambda d: data[0].count(d))
    if data[0].count(delimiter) == 0:
        raise ValueError("Séparateur de colonnes introuvable : utilisez ; , tabulation ou |")
    rows = [tuple(cell.strip() or None for cell in row) for row in csv.reader(data, delimiter=delimiter)]
    sheets = {"Circuits": trim(rows)}
    source = [tuple(part.strip() for part in c.split(delimiter, 1)) for c in comments if delimiter in c]
    if source:
        sheets["Source"] = source
    return sheets


READERS = {".xlsx": read_xlsx, ".xlsm": read_xlsx, ".xls": read_xls, ".ods": read_ods,
           ".csv": read_delimited, ".tsv": read_delimited, ".txt": read_delimited}
EXTENSIONS = sorted(READERS)


def read_sheets(path):
    extension = Path(path).suffix.lower()
    if extension not in READERS:
        raise ValueError(f"Format « {extension or 'sans extension'} » non pris en charge. Formats lus : .json, " + ", ".join(EXTENSIONS))
    if not Path(path).is_file():
        raise FileNotFoundError(f"Fichier introuvable : {path}")
    return READERS[extension](path)
