"""The "add a load" dialog (passive view). The form for the nameplate values is built from app/load_types.py,
and the click on OK calls the `build` function given by the controller: if it raises, the message is shown
in the dialog and the dialog stays open.
"""
from pathlib import Path

from PyQt6 import uic
from PyQt6.QtWidgets import QDialog, QLabel, QLineEdit

from engine.billing import PROFILE_NAMES

UI_FILE = Path(__file__).with_name("add_load_dialog.ui")


class AddLoadDialog(QDialog):
    def __init__(self, parent, load_types, build):
        super().__init__(parent)
        uic.loadUi(str(UI_FILE), self)
        self.load_types, self.build = load_types, build
        self.circuit = None                    # the result, set when the user clicks OK with valid values
        self.param_edits = {}                  # {parameter key: QLineEdit}, rebuilt each time the type changes

        self.paramsLayout.setContentsMargins(0, 0, 0, 0)
        for t in load_types:
            self.typeCombo.addItem(t.label)
        self.profileCombo.addItems(PROFILE_NAMES)
        self.typeCombo.currentIndexChanged.connect(self.show_type)
        self.buttonBox.accepted.connect(self.try_accept)
        self.buttonBox.rejected.connect(self.reject)
        self.show_type()

    def current_type(self):
        return self.load_types[self.typeCombo.currentIndex()]

    def show_type(self):
        """The user picked another load type: rebuild the nameplate form and the type-dependent defaults."""
        while self.paramsLayout.count():                           # remove the previous rows
            widget = self.paramsLayout.takeAt(0).widget()
            if widget:
                widget.deleteLater()
        self.param_edits = {}
        t = self.current_type()
        for row, p in enumerate(t.params):
            edit = QLineEdit(p.default)
            self.paramsLayout.addWidget(QLabel(p.label), row, 0)
            self.paramsLayout.addWidget(edit, row, 1)
            self.param_edits[p.key] = edit
        self.maxDropEdit.setText(f"{t.default_drop:g}")           # 3 % for lighting, 5 % otherwise
        self.phaseCombo.setEnabled(t.fixed_phases != 3)            # a three-phase load has no single phase to choose
        self.hintLabel.setText(t.hint)
        self.errorLabel.clear()

    def values(self):
        """Everything typed in the dialog, as text (the parsing and checking is done by app/load_types.py)."""
        v = {key: edit.text() for key, edit in self.param_edits.items()}
        v.update(name=self.nameEdit.text(), board=self.boardEdit.text(), count=self.countEdit.text(),
                 length=self.lengthEdit.text(), material=self.materialCombo.currentText(),
                 phase=self.phaseCombo.currentText(), max_drop=self.maxDropEdit.text(), hours=self.hoursEdit.text(),
                 profile=self.profileCombo.currentText(), load_factor=self.loadFactorEdit.text())
        return v

    def try_accept(self):
        try:
            self.circuit = self.build(self.current_type().key, self.values())
        except ValueError as e:
            self.errorLabel.setText(str(e))
            return                                                 # stay open so the user can correct
        self.accept()
