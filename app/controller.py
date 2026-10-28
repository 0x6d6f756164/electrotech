"""The controller: reacts to what the user does, changes the Project, tells the View what to show.

It never imports Qt. The View is any object that has the methods used below (see tests/test_controller.py,
where a fake view stands in for the real window).
"""
from pathlib import Path

from app.balance_summary import summary
from app.load_types import LOAD_TYPES, make_circuit
from engine.balancing import apply_balance, balance_phases
from engine.installation import PRESETS_DIR
from report.excel import export_excel
from report.pdf import export_pdf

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
        self.view.show_settings(self.project.source, self.project.target_cos, self.project.step_kvar, self.project.defaults)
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

    def export_results(self):
        """Save the current results as a PDF report or an Excel workbook (the file extension chooses)."""
        if self.project.result is None:
            self.view.show_status("Calculez d'abord (bouton Calculer), puis exportez les résultats.")
            return
        path = self.view.ask_export_path()
        if not path:
            return
        suffix = Path(path).suffix.lower()
        if suffix not in (".pdf", ".xlsx"):
            self.view.show_error("Format non reconnu : choisissez un fichier .pdf ou .xlsx")
            return
        try:
            (export_pdf if suffix == ".pdf" else export_excel)(self.project, path)
        except OSError as e:
            self.view.show_error(f"Impossible d'écrire {path}\n{e}")
            return
        self.view.show_status(f"Résultats exportés dans {Path(path).name}")

    # ---- editing
    def add_circuit(self):
        self.project.add_circuit()
        self.view.refresh_circuits()

    def add_load(self):
        """Open the 'add a load' dialog. The dialog calls make_load when the user clicks OK and shows its error if any."""
        self.sync_settings()                                    # motors/sockets depend on the source voltage typed in the form
        circuit = self.view.ask_new_load(LOAD_TYPES, self.make_load)
        if circuit is None:                                     # cancelled
            return
        self.project.add_circuit(circuit)
        self.view.refresh_circuits()
        self.view.show_status(f"Charge ajoutée : {circuit.name} ({circuit.power.s_kva:.2f} kVA)")

    def balance_phases(self):
        """Propose a better split of the single-phase circuits over L1/L2/L3, apply it if the user agrees, then recalculate."""
        self.sync_settings()
        if self.project.source.phases != 3 or not self.project.circuits:
            self.view.show_status("Équilibrage des phases : il faut une source triphasée et au moins un circuit.")
            return
        proposal = balance_phases(self.project.circuits, self.project.source)
        if not proposal.moves:
            self.view.show_status(summary(proposal))
            return
        if not self.view.ask_confirmation("Équilibrer les phases", summary(proposal)):
            return
        apply_balance(self.project.circuits, proposal)
        self.project.invalidate()
        self.view.refresh_circuits()
        self.calculate()                                         # show the new diagram right away

    def make_load(self, type_key, values):
        return make_circuit(type_key, values, self.project.source)

    def remove_circuit(self, row):
        if 0 <= row < len(self.project.circuits):
            self.project.remove_circuit(row)
            self.view.refresh_circuits()

    def inputs_changed(self):
        """Called when a cell is edited: the displayed results no longer match the inputs."""
        self.project.invalidate()
        self.view.show_status("Données modifiées : relancez le calcul.")

    # ---- calculation
    def sync_settings(self):
        """Copy what is typed in the source form (type, voltage, frequency, target cos phi, bank step,
        ambient temperature, default installation method and insulation) into the project."""
        p = self.project
        p.source, p.target_cos, p.step_kvar, p.defaults = self.view.read_settings()

    def calculate(self):
        self.sync_settings()
        try:
            result = self.project.calculate()
        except ValueError as e:
            self.view.show_error(str(e))
            return
        self.view.show_results(self.project)
        failures = sum(1 for row in result.rows if row.sizing is None or not row.sizing.ok)
        message = "Calcul terminé" + (f" : {failures} circuit(s) non conforme(s)" if failures else "")
        if result.billing_error:
            message += f"  |  Facture indisponible : {result.billing_error}"
        if any(row.sizing and row.sizing.provisional for row in result.rows):
            message += "  |  ATTENTION : tables de câbles PROVISOIRES (data/cables.json)"
        self.view.show_status(message)
