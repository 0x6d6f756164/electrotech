"""Enregistre une installation au format CSV
"""
import csv
import re

from controllers.fields import FIELDS
from controllers.importer import SOURCE_LABELS


def write_csv(path, source, circuits, delimiter=";"):
    # Formate les décimaux avec une virgule lorsque le séparateur n'est pas la virgule, afin de faciliter l'ouverture dans Excel en français.
    def number(text):
        return text.replace(".", ",") if delimiter != "," and re.fullmatch(r"-?\d+\.\d+", text) else text

    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        # Écrit les paramètres de la source en commentaires d'en-tête.
        for label, value in zip(SOURCE_LABELS, (source.phases, source.v_phase, source.freq_hz)):
            f.write(f"# {label}{delimiter}{number(f'{value:g}')}\n")
        writer = csv.writer(f, delimiter=delimiter)
        # Écrit l'en-tête des colonnes puis une ligne par circuit.
        writer.writerow([field.header for field in FIELDS])
        for c in circuits:
            writer.writerow([number(field.get(c)) for field in FIELDS])