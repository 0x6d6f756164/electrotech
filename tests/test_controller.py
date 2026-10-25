import os
import tempfile
from app.controller import Controller
from app.project import Project
from engine.installation import Source


class FakeView:
    """Stands in for the real window: records what the controller asks it to do. No Qt needed."""
    def __init__(self):
        self.errors, self.status, self.results = [], [], []
        self.settings = (Source(), 0.95, 5.0)
        self.open_path = self.save_path = ""
        self.refreshes = 0
        self.shown_settings = None

    def set_circuits(self, circuits): self.circuits = circuits
    def refresh_circuits(self): self.refreshes += 1
    def show_settings(self, source, target_cos, step_kvar): self.shown_settings = (source, target_cos, step_kvar)
    def read_settings(self): return self.settings
    def show_results(self, project): self.results.append(project.result)
    def show_error(self, message): self.errors.append(message)
    def show_status(self, message): self.status.append(message)
    def ask_open_path(self): return self.open_path
    def ask_save_path(self): return self.save_path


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
    view.settings = (Source(phases=3), 0.98, 10.0)               # the user changed the target in the form
    controller.calculate()
    assert controller.project.target_cos == 0.98 and controller.project.step_kvar == 10.0
    assert len(view.results) == 1 and view.results[0].compensation.after.cos_phi >= 0.98
    assert view.status[-1].startswith("Calcul terminé") and not view.errors


def test_invalid_installation_shows_an_error_instead_of_results():
    controller, view = started()
    view.settings = (Source(phases=1), 0.95, 5.0)                # single-phase source but three-phase circuits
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
