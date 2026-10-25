"""The controller: reacts to what the user does, changes the Project, tells the View what to show.

It never imports Qt. The View is any object that has the methods used below (see tests/test_controller.py,
where a fake view stands in for the real window).
"""
from pathlib import Path

from engine.installation import PRESETS_DIR

DEFAULT_FILE = PRESETS_DIR / "data_center.json"


class Controller:
    def __init__(self, project, view):
        self.project = project
        self.view = view

    def start(self):
        self.view.set_circuits(self.project.circuits)
        self.load(DEFAULT_FILE)                                  # open on the prototype data, not an empty screen

    # ---- files
    def open_file(self):
        path = self.view.ask_open_path()
        if path:
            self.load(path)

    def load(self, path):
        try:
            self.project.load(path)
        except (OSError, KeyError, ValueError) as e:            # missing file, missing JSON key, bad JSON/values
            self.view.show_error(f"Impossible de lire {path}\n{e}")
            return
        self.view.show_settings(self.project.source, self.project.target_cos, self.project.step_kvar)
        self.view.refresh_circuits()
        self.view.show_status(f"{len(self.project.circuits)} circuits chargés depuis {Path(path).name}")

    def save_file(self):
        path = self.view.ask_save_path()
        if not path:
            return
        self.sync_settings()
        try:
            self.project.save(path)
        except OSError as e:
            self.view.show_error(f"Impossible d'écrire {path}\n{e}")
            return
        self.view.show_status(f"Installation enregistrée dans {Path(path).name}")

    # ---- editing
    def add_circuit(self):
        self.project.add_circuit()
        self.view.refresh_circuits()

    def remove_circuit(self, row):
        if 0 <= row < len(self.project.circuits):
            self.project.remove_circuit(row)
            self.view.refresh_circuits()

    def inputs_changed(self):
        """Called when a cell is edited: the displayed results no longer match the inputs."""
        self.project.result = None
        self.view.show_status("Données modifiées : relancez le calcul.")

    # ---- calculation
    def sync_settings(self):
        """Copy what is typed in the source form (type, voltage, frequency, target cos phi, bank step) into the project."""
        self.project.source, self.project.target_cos, self.project.step_kvar = self.view.read_settings()

    def calculate(self):
        self.sync_settings()
        try:
            result = self.project.calculate()
        except ValueError as e:
            self.view.show_error(str(e))
            return
        self.view.show_results(self.project)
        failures = sum(1 for row in result.rows if row.sizing is None or not row.sizing.ok)
        self.view.show_status("Calcul terminé" + (f" : {failures} circuit(s) non conforme(s)" if failures else ""))
