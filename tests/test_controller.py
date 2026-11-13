import os
import tempfile
from app.controller import Controller
from app.project import Project
from engine.installation import Conditions, Source


class FakeView:
    """Stands in for the real window: records what the controller asks it to do. No Qt needed."""
    def __init__(self):
        self.errors, self.status, self.results, self.confirmations = [], [], [], []
        self.settings = (Source(), 0.95, 5.0, Conditions())
        self.open_path = self.save_path = ""
        self.refreshes = 0
        self.shown_settings = None
        self.confirm = True                       # answer of the 'are you sure?' box
        self.new_load = None                      # (type_key, form values) the 'user' enters, or None = cancel

    def set_circuits(self, circuits): self.circuits = circuits
    def refresh_circuits(self): self.refreshes += 1
    def show_settings(self, source, target_cos, step_kvar, defaults): self.shown_settings = (source, target_cos, step_kvar, defaults)
    def read_settings(self): return self.settings
    def show_results(self, project, switch_tab=True): self.results.append(project.result); self.switched = switch_tab
    def show_error(self, message): self.errors.append(message)
    def show_status(self, message): self.status.append(message)
    def ask_open_path(self): return self.open_path
    def ask_save_path(self): return self.save_path
    def ask_confirmation(self, title, text): self.confirmations.append(text); return self.confirm
    def ask_new_load(self, load_types, build): return None if self.new_load is None else build(*self.new_load)


def started():
    view = FakeView()
    controller = Controller(Project(), view)
    controller.start()
    return controller, view


def test_start_loads_the_default_installation_into_the_view():
    controller, view = started()
    assert len(controller.project.circuits) == 28 and view.circuits is controller.project.circuits
    assert view.shown_settings[0].phases == 3 and view.refreshes == 1 and "28 circuits" in view.status[-1]


def test_calculate_reads_the_form_and_shows_results():
    controller, view = started()
    view.settings = (Source(phases=3), 0.98, 10.0, Conditions())               # the user changed the target in the form
    controller.calculate()
    assert controller.project.target_cos == 0.98 and controller.project.step_kvar == 10.0
    assert len(view.results) == 1 and view.results[0].compensation.after.cos_phi >= 0.98
    assert view.status[-1].startswith("Calcul terminé") and not view.errors


def test_invalid_installation_shows_an_error_instead_of_results():
    controller, view = started()
    view.settings = (Source(phases=1), 0.95, 5.0, Conditions())                # single-phase source but three-phase circuits
    controller.calculate()
    assert view.results == []
    assert "single-phase source" in view.errors[-1]


def test_add_and_remove_circuits_refresh_the_table():
    controller, view = started()
    controller.add_circuit()
    assert len(controller.project.circuits) == 29 and view.refreshes == 2
    controller.remove_circuit(28)
    controller.remove_circuit(-1)                                # nothing selected: ignored
    assert len(controller.project.circuits) == 28 and view.refreshes == 3


def test_editing_a_cell_invalidates_the_results():
    controller, view = started()
    controller.calculate()
    controller.inputs_changed()
    assert controller.project.result is None and "relancez" in view.status[-1]


def test_open_cancelled_does_nothing_and_bad_file_keeps_the_project():
    controller, view = started()
    controller.open_file()                                       # dialog cancelled: path ""
    assert not view.errors
    view.open_path = os.path.join(os.path.dirname(__file__), "does_not_exist.json")
    controller.open_file()
    assert len(view.errors) == 1 and len(controller.project.circuits) == 28


def test_save_writes_a_file_that_can_be_reopened():
    controller, view = started()
    with tempfile.TemporaryDirectory() as d:
        view.save_path = os.path.join(d, "out.json")
        controller.save_file()
        assert os.path.exists(view.save_path) and not view.errors
        view.open_path = view.save_path
        controller.open_file()
    assert len(controller.project.circuits) == 28


def test_provisional_tables_are_flagged_in_the_status_bar():
    controller, view = started()
    controller.calculate()
    assert "PROVISOIRES" in view.status[-1]


def test_add_load_appends_the_built_circuit_and_cancel_does_nothing():
    from app.load_types import LOAD_TYPES
    controller, view = started()
    before = len(controller.project.circuits)
    view.new_load = None                                         # user cancels the dialog
    controller.add_load()
    assert len(controller.project.circuits) == before
    t = LOAD_TYPES[0]
    form = dict(name="Pompe", board="Atelier", count="1", length="30", material="Cu", phase="L1", max_drop="5", hours="100",
                **{p.key: p.default for p in t.params})
    view.new_load = (t.key, form)                                # user fills the dialog and clicks OK
    controller.add_load()
    assert len(controller.project.circuits) == before + 1 and controller.project.circuits[-1].name == "Pompe"
    assert view.refreshes >= 2 and "Pompe" in view.status[-1] and controller.project.result is None


def test_balancing_asks_first_and_changes_nothing_when_refused():
    controller, view = started()
    phases_before = [c.phase for c in controller.project.circuits]
    view.confirm = False
    controller.balance_phases()
    assert len(view.confirmations) == 1 and "circuit(s) monophasé(s)" in view.confirmations[0]
    assert [c.phase for c in controller.project.circuits] == phases_before and view.results == []


def test_balancing_applies_then_recalculates_with_a_lower_neutral():
    controller, view = started()
    controller.calculate()
    before = abs(view.results[-1].currents_before["N"])
    controller.balance_phases()
    assert len(view.results) == 2                                   # the diagram was refreshed
    assert abs(view.results[-1].currents_before["N"]) < 0.3 * before


def test_balancing_a_single_phase_source_just_explains():
    controller, view = started()
    view.settings = (Source(phases=1), 0.95, 5.0, Conditions())
    controller.balance_phases()
    assert view.confirmations == [] and "triphasée" in view.status[-1]


def test_the_form_conditions_reach_the_calculation_and_a_hot_installation_needs_bigger_cables():
    controller, view = started()
    controller.calculate()
    cool = [r.sizing.section_mm2 for r in view.results[-1].rows]
    view.settings = (Source(), 0.95, 5.0, Conditions(ambient_c=50.0))
    controller.calculate()
    hot = [r.sizing.section_mm2 for r in view.results[-1].rows]
    assert controller.project.defaults.ambient_c == 50.0
    assert all(h >= c for h, c in zip(hot, cool)) and hot != cool


def test_a_billing_problem_is_reported_in_the_status_bar_without_blocking_the_results():
    controller, view = started()
    controller.project.circuits[0].hours_per_month = 5000                  # impossible for any profile
    controller.calculate()
    assert len(view.results) == 1 and view.results[0].billing is None and "Facture indisponible" in view.status[-1]
