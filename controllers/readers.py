"""Convertit tout fichier pris en charge en lignes brutes : {nom_feuille: [ligne, ligne, ...]} (une ligne = un tuple de valeurs, None si vide).

    .xlsx .xlsm    Excel                      (openpyxl)
    .ods           LibreOffice / OpenDocument (lu avec la bibliothèque standard : un fichier .ods est une archive contenant content.xml)
    .xls           ancien Excel               (nécessite la bibliothèque optionnelle xlrd)
    .csv .tsv .txt texte délimité             (séparateur détecté automatiquement : ; , tabulation | ; encodage UTF-8 ou Windows-1252)

Pour un fichier texte, l'unique feuille s'appelle « Circuits ». Les lignes commençant par # avant l'en-tête
indiquent les paramètres de la source (elles forment une feuille « Source »), par exemple : # Tension simple (V);230.
"""
import csv
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

# Séparateurs testés par ordre de priorité en cas d'égalité de fréquence.
DELIMITERS = [";", "\t", ",", "|"]
ODS = {"office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0", "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
       "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0"}
# Plafond appliqué aux cellules vides répétées dans les fichiers ODS pour éviter d'allouer des millions de cases inutiles.
MAX_EMPTY_RUN = 64


def tag(prefix, name):
    # Construit le nom complet d'une balise XML avec son espace de noms OpenDocument.
    return "{%s}%s" % (ODS[prefix], name)


def trim(rows):
    """Supprime les cellules vides en fin de chaque ligne ainsi que les lignes vides en bas de feuille."""
    rows = [tuple(row) for row in rows]
    rows = [row[:max([i + 1 for i, v in enumerate(row) if v not in (None, "")] or [0])] for row in rows]
    while rows and not rows[-1]:
        rows.pop()
    return rows


# ---------------------------------------------------------------- Excel
def read_xlsx(path):
    # Importe openpyxl uniquement à la demande pour ne pas l'exiger lors de l'usage de JSON ou CSV.
    from openpyxl import load_workbook
    try:
        wb = load_workbook(path, data_only=True, read_only=True)
        sheets = {ws.title: trim(ws.iter_rows(values_only=True)) for ws in wb.worksheets}
        wb.close()
    except Exception as e:
        raise ValueError(f"Fichier Excel illisible : {e}") from None
    return sheets


def read_xls(path):
    # Charge un classeur Excel ancien format (.xls) via xlrd si la bibliothèque est installée.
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
    # Extrait la valeur typée d'une cellule XML OpenDocument (nombre, booléen, date ou texte).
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
    # Ouvre l'archive .ods, analyse content.xml et reconstitue chaque feuille ligne par ligne.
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
                # Déplie les cellules répétées tout en plafonnant les séries de cellules vides.
                value, repeat = ods_cell_value(cell), int(cell.get(tag("table", "number-columns-repeated"), 1))
                cells += [value] * (min(repeat, MAX_EMPTY_RUN) if value is None else repeat)
            repeat = int(row.get(tag("table", "number-rows-repeated"), 1))
            empty = all(v is None for v in cells)
            rows += [cells] * (1 if empty else min(repeat, 1000))
        sheets[table.get(tag("table", "name"))] = trim(rows)
    return sheets


# ---------------------------------------------------------------- texte délimité
def decode(raw):
    # Décode les octets du fichier texte en essayant UTF-8 puis Windows-1252 (encodage CSV par défaut d'Excel en français).
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            pass
    return raw.decode("latin-1")


def read_delimited(path):
    # Sépare les commentaires initiaux '#' (paramètres de source) des lignes du tableau des circuits.
    lines = decode(Path(path).read_bytes()).splitlines()
    comments, data = [], []
    for line in lines:
        if not line.strip():
            continue
        if line.lstrip().startswith("#") and not data:
            comments.append(line.lstrip().lstrip("#").strip())
        else:
            data.append(line)
    if not data:
        raise ValueError("Le fichier est vide (aucune ligne de données)")

    # Détecte le séparateur le plus fréquent sur la ligne d'en-tête puis découpe les cellules.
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
    # Vérifie l'extension et l'existence du fichier avant de déléguer la lecture au lecteur adapté.
    extension = Path(path).suffix.lower()
    if extension not in READERS:
        raise ValueError(f"Format « {extension or 'sans extension'} » non pris en charge. Formats lus : .json, " + ", ".join(EXTENSIONS))
    if not Path(path).is_file():
        raise FileNotFoundError(f"Fichier introuvable : {path}")
    return READERS[extension](path)