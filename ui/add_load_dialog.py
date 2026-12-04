from pathlib import Path

from PyQt6 import uic
from PyQt6.QtWidgets import QDialog, QLabel, QLineEdit

from models.billing import PROFILE_NAMES

UI_FILE = Path(__file__).with_name("add_load_dialog.ui")


class AddLoadDialog(QDialog):
    def __init__(self, parent, load_types, build):
        super().__init__(parent)
        uic.loadUi(str(UI_FILE), self)
        self.load_types, self.build = load_types, build
        self.circuit = None                    # Circuit créé lorsque l'utilisateur valide avec des paramètres valides
        self.param_edits = {}                  # Champs de saisie {clé_paramètre: QLineEdit}, reconstruits à chaque changement de type

        self.paramsLayout.setContentsMargins(0, 0, 0, 0)
        for t in load_types:
            self.typeCombo.addItem(t.label)
        self.profileCombo.addItems(PROFILE_NAMES)
        self.typeCombo.currentIndexChanged.connect(self.show_type)
        self.buttonBox.accepted.connect(self.try_accept)
        self.buttonBox.rejected.connect(self.reject)
        self.show_type()

    def current_type(self):
        # Retourne la définition du type de charge actuellement sélectionné dans la liste déroulante.
        return self.load_types[self.typeCombo.currentIndex()]

    def show_type(self):
        """Adapte les champs de plaque signalétique et les valeurs par défaut selon le type de charge choisi."""
        # Supprime les lignes de paramètres précédentes avant de reconstruire le formulaire.
        while self.paramsLayout.count():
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
        # Applique la limite de chute de tension propre au type (3 % pour l'éclairage, 5 % sinon) et gère le choix de phase.
        self.maxDropEdit.setText(f"{t.default_drop:g}")
        self.phaseCombo.setEnabled(t.fixed_phases != 3)
        self.errorLabel.clear()

    def values(self):
        """Rassemble les valeurs saisies sous forme de texte pour validation et conversion dans `app/load_types.py`."""
        v = {key: edit.text() for key, edit in self.param_edits.items()}
        v.update(name=self.nameEdit.text(), board=self.boardEdit.text(), count=self.countEdit.text(),
                 length=self.lengthEdit.text(), material=self.materialCombo.currentText(),
                 phase=self.phaseCombo.currentText(), max_drop=self.maxDropEdit.text(), hours=self.hoursEdit.text(),
                 profile=self.profileCombo.currentText(), load_factor=self.loadFactorEdit.text())
        return v

    def try_accept(self):
        # Construit le circuit et affiche le message d'erreur sans fermer la boîte de dialogue en cas de saisie invalide.
        try:
            self.circuit = self.build(self.current_type().key, self.values())
        except ValueError as e:
            self.errorLabel.setText(str(e))
            return
        self.accept()