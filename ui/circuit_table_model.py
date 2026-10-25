"""Qt model for the circuit table. It does not COPY the data: it reads and writes the Circuit objects
of the Project directly, so the table can never disagree with the project.

All the column logic is in app/fields.py; this class is only the adapter Qt asks questions to.
"""
from PyQt6.QtCore import QAbstractTableModel, QModelIndex, Qt, pyqtSignal

from app.fields import FIELDS


class CircuitTableModel(QAbstractTableModel):
    edited = pyqtSignal()                   # a cell was successfully changed
    invalid_input = pyqtSignal(str)         # the typed text was refused (message to show)

    def __init__(self, circuits):
        super().__init__()
        self.circuits = circuits            # the SAME list as project.circuits

    # --- the 3 questions every table view asks
    def rowCount(self, parent=QModelIndex()):
        return len(self.circuits)

    def columnCount(self, parent=QModelIndex()):
        return len(FIELDS)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            return FIELDS[index.column()].get(self.circuits[index.row()])
        return None

    # --- column titles
    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return FIELDS[section].header
        return super().headerData(section, orientation, role)       # row numbers 1, 2, 3...

    # --- editing
    def flags(self, index):
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEditable

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if role != Qt.ItemDataRole.EditRole:
            return False
        field = FIELDS[index.column()]
        try:
            field.set(self.circuits[index.row()], str(value))
        except ValueError as e:
            self.invalid_input.emit(f"Ligne {index.row() + 1}, {field.header} : {e}")
            return False                                              # the cell keeps its old value
        self.dataChanged.emit(index, index)
        self.edited.emit()
        return True

    def refresh(self):
        """The list changed (file loaded, row added/removed): tell the view to redraw everything."""
        self.beginResetModel()
        self.endResetModel()
