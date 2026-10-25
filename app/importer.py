"""Read an installation from the Excel template filled in by the data team (data/templates/installation_template.xlsx).

Sheet "Source"   : two columns, parameter | value
Sheet "Circuits" : one header row + one row per circuit. Columns are found BY NAME (order does not matter),
                   with the same headers as the table in the application (see app/fields.py).
Every cell is parsed by the same code as the GUI table, so Excel and the screen accept exactly the same values.
"""
from app.fields import FIELDS
from engine.installation import Circuit, Source
from engine.loads import power_from_s

SOURCE_SHEET, CIRCUITS_SHEET = "Source", "Circuits"
SOURCE_LABELS = ("Type de source (1 = mono, 3 = tri)", "Tension simple (V)", "Fréquence (Hz)")   # also used by tools/make_template.py
REQUIRED = ["Circuit", "Phases", "S (kVA)", "cos φ"]


def cell_text(value):
    """Excel gives numbers as float/int, empty cells as None. The field parsers want text."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))                  # 3.0 -> "3"
    return str(value).strip()


def key(text):
    return cell_text(text).lower()


def read_source(sheet):
    values = {key(row[0]): cell_text(row[1]) if len(row) > 1 else "" for row in sheet.iter_rows(values_only=True) if row and row[0]}
    try:
        phases, v_phase, freq = (float(values[key(label)].replace(",", ".")) for label in SOURCE_LABELS)
        phases = int(phases)
    except KeyError as e:
        raise ValueError(f"Feuille « {SOURCE_SHEET} » : paramètre manquant {e}") from None
    except ValueError:
        raise ValueError(f"Feuille « {SOURCE_SHEET} » : valeur non numérique") from None
    return Source(phases=phases, v_phase=v_phase, freq_hz=freq)


def read_circuits(sheet):
    rows = sheet.iter_rows(values_only=True)
    header = [key(h) for h in next(rows, [])]
    by_header = {f.header.lower(): f for f in FIELDS}
    columns = {i: by_header[h] for i, h in enumerate(header) if h in by_header}
    missing = [name for name in REQUIRED if name.lower() not in header]
    if missing:
        raise ValueError(f"Feuille « {CIRCUITS_SHEET} » : colonne(s) manquante(s) : {', '.join(missing)}")

    circuits = []
    for line, row in enumerate(rows, start=2):
        if all(v is None or cell_text(v) == "" for v in row):
            continue                                     # blank line
        if key(row[0]).startswith("exemple"):
            continue                                     # the example row of the template
        c = Circuit("?", "Principal", 1, power_from_s(1.0, 0.9))
        for i, field in columns.items():
            text = cell_text(row[i]) if i < len(row) else ""
            if text == "":
                if field.header in REQUIRED:
                    raise ValueError(f"Feuille « {CIRCUITS_SHEET} », ligne {line} : « {field.header} » est vide")
                continue                                 # optional cell left empty: keep the default
            try:
                field.set(c, text)
            except ValueError as e:
                raise ValueError(f"Feuille « {CIRCUITS_SHEET} », ligne {line}, « {field.header} » : {e}") from None
        circuits.append(c)
    if not circuits:
        raise ValueError(f"Feuille « {CIRCUITS_SHEET} » : aucun circuit trouvé")
    return circuits


def import_xlsx(path):
    """-> (Source, list of Circuit, meta dict). Raises ValueError with a readable message on any problem."""
    from openpyxl import load_workbook                  # imported here so JSON-only use does not need openpyxl
    try:
        wb = load_workbook(path, data_only=True, read_only=True)
    except Exception as e:                              # not a zip, corrupted, wrong format...
        raise ValueError(f"Fichier Excel illisible : {e}") from None
    for name in (SOURCE_SHEET, CIRCUITS_SHEET):
        if name not in wb.sheetnames:
            raise ValueError(f"Feuille « {name} » introuvable (feuilles présentes : {', '.join(wb.sheetnames)})")
    source = read_source(wb[SOURCE_SHEET])
    circuits = read_circuits(wb[CIRCUITS_SHEET])
    return source, circuits, {"name": f"Import Excel : {path}"}
