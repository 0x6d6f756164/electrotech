"""Lit une installation (source et circuits) depuis un tableur ou un fichier texte : Excel, LibreOffice, ancien Excel, CSV...

Feuille « Source »   : deux colonnes, paramètre | valeur 
Feuille « Circuits » : une ligne d'en-tête suivie d'une ligne par circuit. Les colonnes sont repérées par leur nom
                       (sans tenir compte de l'ordre, des accents, des majuscules ni des espaces), avec les mêmes
                       intitulés que le tableau de l'application.
Un fichier ne contenant qu'une seule feuille (comme tout fichier CSV) est traité comme la feuille des circuits.
"""
import re
import unicodedata
from pathlib import Path

from controllers.fields import FIELDS
from controllers.readers import read_sheets
from models.installation import Circuit, Source
from models.loads import power_from_s

SOURCE_SHEET, CIRCUITS_SHEET = "Source", "Circuits"
SOURCE_LABELS = ("Type de source (1 = mono, 3 = tri)", "Tension simple (V)", "Fréquence (Hz)")
SOURCE_PREFIXES = ("typedesource", "tensionsimple", "frequence")
REQUIRED = ["Circuit", "Phases", "S (kVA)", "cos φ"]
ALIASES = {"nom": "circuit", "name": "circuit", "board": "tableau", "kva": "skva", "s": "skva", "cos": "cosphi",
           "length": "longueurm", "longueur": "longueurm", "material": "materiau"}


def norm(text):
    """Normalise un libellé en supprimant majuscules, accents, espaces et ponctuation, puis applique les synonymes."""
    text = unicodedata.normalize("NFKD", str(text).lower().replace("φ", "phi"))
    simple = re.sub(r"[^a-z0-9]", "", text)
    return ALIASES.get(simple, simple)


def cell_text(value):
    """Convertit le contenu brut d'une cellule (nombre Excel, texte ou vide) en chaîne propre pour les parseurs."""
    if value is None:
        return ""
    # Supprime le « .0 » ajouté par Excel sur les nombres entiers.
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    text = str(value).strip()
    return re.sub(r"^(-?\d+)[.,]0+$", r"\1", text)


def key(text):
    # Prépare le texte d'une cellule pour une comparaison insensible à la casse.
    return cell_text(text).lower()


def read_source(rows):
    # Extrait le type de source, la tension simple et la fréquence depuis le tableau paramètre/valeur.
    values = {norm(row[0]): cell_text(row[1]) for row in rows if len(row) > 1 and row[0]}
    try:
        phases, v_phase, freq = (float(next(v for k, v in values.items() if k.startswith(prefix)).replace(",", "."))
                                 for prefix in SOURCE_PREFIXES)
        phases = int(phases)
    except StopIteration:
        raise ValueError(f"Feuille « {SOURCE_SHEET} » : paramètre manquant (attendus : {', '.join(SOURCE_LABELS)})") from None
    except ValueError:
        raise ValueError(f"Feuille « {SOURCE_SHEET} » : valeur non numérique") from None
    return Source(phases=phases, v_phase=v_phase, freq_hz=freq)


def read_circuits(rows):
    # Repère les colonnes reconnues dans la ligne d'en-tête et vérifie que les colonnes obligatoires sont présentes.
    rows = iter(rows)
    header = [norm(h) for h in next(rows, [])]
    by_header = {norm(f.header): f for f in FIELDS}
    columns = {i: by_header[h] for i, h in enumerate(header) if h in by_header}
    missing = [name for name in REQUIRED if norm(name) not in header]
    if missing:
        raise ValueError(f"Feuille « {CIRCUITS_SHEET} » : colonne(s) manquante(s) : {', '.join(missing)}")

    circuits = []
    for line, row in enumerate(rows, start=2):
        # Ignore les lignes vides ainsi que la ligne d'exemple fournie dans les modèles.
        if all(v is None or cell_text(v) == "" for v in row):
            continue
        if key(row[0]).startswith("exemple"):
            continue
        # Crée un circuit avec des valeurs par défaut puis remplit chaque colonne renseignée.
        c = Circuit("?", "Principal", 1, power_from_s(1.0, 0.9))
        for i, field in columns.items():
            text = cell_text(row[i]) if i < len(row) else ""
            if text == "":
                if field.header in REQUIRED:
                    raise ValueError(f"Feuille « {CIRCUITS_SHEET} », ligne {line} : « {field.header} » est vide")
                continue
            try:
                field.set(c, text)
            except ValueError as e:
                raise ValueError(f"Feuille « {CIRCUITS_SHEET} », ligne {line}, « {field.header} » : {e}") from None
        circuits.append(c)
    if not circuits:
        raise ValueError(f"Feuille « {CIRCUITS_SHEET} » : aucun circuit trouvé")
    return circuits


def find_sheet(sheets, name):
    # Recherche une feuille par son nom sans tenir compte des accents, espaces ou majuscules.
    return next((rows for sheet_name, rows in sheets.items() if norm(sheet_name) == norm(name)), None)


def import_installation(path):
    """Lit le fichier et retourne (Source ou None, liste de Circuit, métadonnées), ou lève ValueError avec un message clair."""
    sheets = read_sheets(path)
    circuits_rows = find_sheet(sheets, CIRCUITS_SHEET)
    # Utilise directement l'unique feuille disponible si le fichier n'en contient qu'une (cas des CSV).
    if circuits_rows is None and len(sheets) == 1:
        circuits_rows = next(iter(sheets.values()))
    if circuits_rows is None:
        raise ValueError(f"Feuille « {CIRCUITS_SHEET} » introuvable (feuilles présentes : {', '.join(sheets) or 'aucune'})")
    source_rows = find_sheet(sheets, SOURCE_SHEET)
    source = read_source(source_rows) if source_rows else None
    return source, read_circuits(circuits_rows), {"name": f"Import : {Path(path).name}"}