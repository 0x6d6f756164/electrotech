"""Save an installation as a CSV text file (the same columns as the circuits table; the source goes in # lines on top).
The file opens correctly in French Excel (separator ;  decimal comma, UTF-8 with BOM) and can be read back by app/readers.py.
"""
import csv
import re

from app.fields import FIELDS
from app.importer import SOURCE_LABELS


def write_csv(path, source, circuits, delimiter=";"):
    def number(text):                                   # French Excel only understands 8,5 (not 8.5) with a ; separator
        return text.replace(".", ",") if delimiter != "," and re.fullmatch(r"-?\d+\.\d+", text) else text

    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        for label, value in zip(SOURCE_LABELS, (source.phases, source.v_phase, source.freq_hz)):
            f.write(f"# {label}{delimiter}{number(f'{value:g}')}\n")
        writer = csv.writer(f, delimiter=delimiter)
        writer.writerow([field.header for field in FIELDS])
        for c in circuits:
            writer.writerow([number(field.get(c)) for field in FIELDS])
