"""Modèle Qt du tableau des circuits"""
from PyQt6.QtCore import QAbstractTableModel, QModelIndex, Qt, pyqtSignal

from controllers.fields import FIELDS


class CircuitTableModel(QAbstractTableModel):
    edited = pyqtSignal()                   # Émis lorsqu'une cellule a été modifiée avec succès
    invalid_input = pyqtSignal(str)         # Émis avec un message explicatif lorsque la saisie est refusée

    def __init__(self, circuits):
        super().__init__()
        self.circuits = circuits            # Référence directe vers la liste project.circuits

    # --- méthodes d'interface standard de QAbstractTableModel
    def rowCount(self, parent=QModelIndex()):
        # Retourne le nombre de circuits correspondant au nombre de lignes du tableau.
        return len(self.circuits)

    def columnCount(self, parent=QModelIndex()):
        # Retourne le nombre de colonnes défini par la liste des champs.
        return len(FIELDS)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        # Fournit à Qt la valeur d'affichage ou d'édition de la cellule demandée.
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            return FIELDS[index.column()].get(self.circuits[index.row()])
        return None

    # --- en-têtes
    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        # Retourne le titre des colonnes et délègue la numérotation des lignes au modèle de base.
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return FIELDS[section].header
        return super().headerData(section, orientation, role)

    # --- édition
    def flags(self, index):
        # Autorise la sélection, l'activation et l'édition directe de chaque cellule.
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEditable

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        # Valide et applique la saisie sur l'attribut du circuit ; conserve la valeur précédente en cas d'erreur.
        if role != Qt.ItemDataRole.EditRole:
            return False
        field = FIELDS[index.column()]
        try:
            field.set(self.circuits[index.row()], str(value))
        except ValueError as e:
            self.invalid_input.emit(f"Ligne {index.row() + 1}, {field.header} : {e}")
            return False
        self.dataChanged.emit(index, index)
        self.edited.emit()
        return True

    def refresh(self):
        """Notifie la vue d'un changement structurel de la liste (chargement, ajout ou suppression de ligne)."""
        self.beginResetModel()
        self.endResetModel()