"""The controller: reacts to what the user does, changes the Project, tells the View what to show.

It never imports Qt. The View is any object that has the methods used below (see tests/test_controller.py,
where a fake view stands in for the real window).
"""
from copy import deepcopy
from pathlib import Path

from app.balance_summary import summary
from app.comparison import ComparisonState, Slot
from app.load_types import LOAD_TYPES, make_circuit
from app.project import Project
from app.scenarios import SCENARIOS
from engine.balancing import apply_balance, balance_phases
from engine.installation import PRESETS_DIR
from report.excel import export_excel
from report.pdf import export_pdf

DEFAULT_FILE = PRESETS_DIR / "data_center.json"


class Controller:
    def __init__(self, project, view):
        self.project = project
        self.view = view
        self.comparison = ComparisonState()                     # the two installations (A and B) of the "Comparaison" tab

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
        except (OSError, ValueError) as e:
            self.view.show_error(f"Impossible d'écrire {path}\n{e}")
            return
        self.view.show_status(f"Installation enregistrée dans {Path(path).name}")

    def export_results(self):
        """Save the current results as a PDF report or an Excel workbook (the file extension chooses)."""
        if not self.ensure_calculated():
            return
        path = self.view.ask_export_path()
        if not path:
            return
        suffix = Path(path).suffix.lower()
        if suffix not in (".pdf", ".xlsx"):
            self.view.show_error("Format non reconnu : choisissez un fichier .pdf ou .xlsx")
            return
        try:
            (export_pdf if suffix == ".pdf" else export_excel)(self.project, path, self.comparison.comparison())
        except OSError as e:
            self.view.show_error(f"Impossible d'écrire {path}\n{e}")
            return
        self.view.show_status(f"Résultats exportés dans {Path(path).name}")

    # ---- comparison of two installations (A = reference, B = compared)
    def previous_surface(self, which):
        slot = getattr(self.comparison, which.lower())
        return slot.surface_m2 if slot else None

    def refresh_comparison(self):
        self.view.show_comparison(self.comparison.a, self.comparison.b, self.comparison.comparison())

    def comparison_use_current(self, which):
        """Take a snapshot of the installation as it is now (calculated first if needed) as side A or B."""
        if not self.ensure_calculated():
            return
        p = self.project
        self.comparison.set(which, Slot(deepcopy(p), p.meta.get("name", "Installation actuelle"), self.previous_surface(which)))
        self.refresh_comparison()

    def comparison_load_file(self, which):
        """Open any installation file as side A or B and calculate it with the current settings."""
        path = self.view.ask_open_path()
        if not path:
            return
        self.sync_settings()
        p = self.project
        other = Project(source=deepcopy(p.source), target_cos=p.target_cos, step_kvar=p.step_kvar, defaults=p.defaults)
        try:
            other.load(path)                                    # a file with its own source or conditions replaces ours
            other.calculate()
        except (OSError, KeyError, ValueError) as e:
            self.view.show_error(f"Impossible de comparer avec {path}\n{e}")
            return
        self.comparison.set(which, Slot(other, other.meta.get("name", Path(path).name), self.previous_surface(which)))
        self.refresh_comparison()

    def apply_scenario(self, key):
        """B = a variant of A (balanced phases, aluminium cables...): "what changes if...?"."""
        a = self.comparison.a
        if a is None:
            self.view.show_status("Choisissez d'abord l'installation de référence (A), puis un scénario pour B.")
            return
        label, change = SCENARIOS[key]
        variant = deepcopy(a.project)
        change(variant)
        try:
            variant.calculate()
        except ValueError as e:
            self.view.show_error(str(e))
            return
        self.comparison.set("B", Slot(variant, f"{a.name} — {label}", a.surface_m2))
        self.refresh_comparison()

    def set_surface(self, which, square_metres):
        slot = getattr(self.comparison, which.lower())
        if slot is not None:
            slot.surface_m2 = square_metres if square_metres > 0 else None          # 0 = unknown
            self.refresh_comparison()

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
    def ensure_calculated(self):
        """Make sure the results match the current inputs: calculate now if they are missing or out of date.
        Used by the actions that need results (comparison, export), so the user never has to know the order of the steps."""
        if self.project.result is not None:
            return True
        self.sync_settings()
        try:
            self.project.calculate()
        except ValueError as e:
            self.view.show_error(str(e))
            return False
        self.view.show_results(self.project, switch_tab=False)           # refresh the other tabs, but stay where the user is
        return True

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
