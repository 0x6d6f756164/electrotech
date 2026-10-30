"""The View. It is "passive": it shows things and forwards clicks to the controller, nothing else.
No decision and no electrical formula lives here.
The layout comes from main_window.ui (Qt Designer); loadUi() turns every widget name of the .ui into self.<name>.
"""
from pathlib import Path

from PyQt6 import uic
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QFileDialog, QMainWindow, QMessageBox, QTableWidgetItem
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

from app import tables
from engine.billing import SEASONS
from engine.cables import INSULATIONS, METHODS
from engine.installation import PRESETS_DIR, Conditions, Source
from ui.add_load_dialog import AddLoadDialog
from ui.charts import CHART_NAMES, draw_chart
from ui.circuit_table_model import CircuitTableModel
from ui.plots import PhasorPlot
from ui.zoom import ZoomPan

UI_FILE = Path(__file__).with_name("main_window.ui")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        uic.loadUi(str(UI_FILE), self)

        # the phasor figure lives inside the empty "currentsHost" widget of the .ui
        self.figure = Figure(figsize=(10, 5))
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.currentsHostLayout.addWidget(self.canvas)
        self.phasor_plot = PhasorPlot(self.figure)
        self.canvas.mpl_connect("motion_notify_event", self.on_mouse_move)       # hover tooltips on the diagram
        self.canvas.mpl_connect("figure_leave_event", self.on_mouse_leave)
        self.zoom_phasors = ZoomPan(self.canvas)                                  # wheel = zoom, drag = move, double-click = reset
        self.resetPhasorsButton.clicked.connect(self.zoom_phasors.reset_view)

        # the "Graphiques" tab: a combo box picks which chart is drawn in the host widget
        self.chart_figure = Figure(figsize=(10, 6))
        self.chart_canvas = FigureCanvasQTAgg(self.chart_figure)
        self.chartsHostLayout.addWidget(self.chart_canvas)
        self.zoom_charts = ZoomPan(self.chart_canvas)
        self.resetChartButton.clicked.connect(self.zoom_charts.reset_view)
        self.chartCombo.addItems(CHART_NAMES)
        self.chartCombo.currentIndexChanged.connect(self.redraw_chart)
        self.last_project = None

        self.seasonCombo.addItems([f"Mois d'{season}" for season in SEASONS])        # "Mois d'hiver", "Mois d'été"
        self.seasonCombo.currentIndexChanged.connect(self.show_billing)

        self.methodCombo.addItems(METHODS)                    # installation conditions of the whole installation
        self.insulationCombo.addItems(INSULATIONS)

    def set_controller(self, controller):
        """Connect signals (button clicks) to the controller's methods."""
        self.controller = controller
        self.openButton.clicked.connect(controller.open_file)
        self.saveButton.clicked.connect(controller.save_file)
        self.addLoadButton.clicked.connect(controller.add_load)
        self.addRowButton.clicked.connect(controller.add_circuit)
        self.balanceButton.clicked.connect(controller.balance_phases)
        self.removeRowButton.clicked.connect(lambda: controller.remove_circuit(self.circuitsTable.currentIndex().row()))
        self.calculateButton.clicked.connect(controller.calculate)
        self.exportButton.clicked.connect(controller.export_results)

    # ================================================================== methods the controller calls
    # ---- the input table
    def set_circuits(self, circuits):
        self.model = CircuitTableModel(circuits)
        self.model.edited.connect(self.controller.inputs_changed)
        self.model.invalid_input.connect(self.show_status)
        self.circuitsTable.setModel(self.model)

    def refresh_circuits(self):
        self.model.refresh()
        self.circuitsTable.resizeColumnsToContents()

    # ---- the source form
    def show_settings(self, source, target_cos, step_kvar, defaults):
        self.sourceTypeCombo.setCurrentIndex(0 if source.phases == 3 else 1)
        self.vPhaseSpin.setValue(source.v_phase)
        self.freqSpin.setValue(source.freq_hz)
        self.targetCosSpin.setValue(target_cos)
        self.stepSpin.setValue(step_kvar)
        self.ambientSpin.setValue(defaults.ambient_c)
        self.methodCombo.setCurrentText(defaults.method)
        self.insulationCombo.setCurrentText(defaults.insulation)

    def read_settings(self):
        source = Source(phases=3 if self.sourceTypeCombo.currentIndex() == 0 else 1,
                        v_phase=self.vPhaseSpin.value(), freq_hz=self.freqSpin.value())
        defaults = Conditions(method=self.methodCombo.currentText(), insulation=self.insulationCombo.currentText(),
                              ambient_c=self.ambientSpin.value())
        return source, self.targetCosSpin.value(), self.stepSpin.value(), defaults

    # ---- dialogs and messages
    def ask_open_path(self):
        return QFileDialog.getOpenFileName(self, "Ouvrir une installation", str(PRESETS_DIR), "Installations (*.json *.xlsx)")[0]

    def ask_save_path(self):
        return QFileDialog.getSaveFileName(self, "Enregistrer l'installation", str(PRESETS_DIR), "JSON (*.json)")[0]

    def ask_export_path(self):
        path, chosen = QFileDialog.getSaveFileName(self, "Exporter les résultats", "resultats", "Rapport PDF (*.pdf);;Classeur Excel (*.xlsx)")
        if path and not Path(path).suffix:                                    # no extension typed: use the one of the chosen filter
            path += ".xlsx" if "xlsx" in chosen else ".pdf"
        return path

    def ask_new_load(self, load_types, build):
        """Show the dialog; returns the Circuit it built, or None if the user cancelled."""
        dialog = AddLoadDialog(self, load_types, build)
        return dialog.circuit if dialog.exec() else None

    def ask_confirmation(self, title, text):
        buttons = QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        return QMessageBox.question(self, title, text, buttons) == QMessageBox.StandardButton.Yes

    def show_error(self, message):
        QMessageBox.warning(self, "Erreur", message)

    def show_status(self, message):
        self.statusbar.showMessage(message)

    # ---- hover on the current diagram
    def on_mouse_move(self, event):
        if self.phasor_plot.on_move(event):
            self.canvas.draw_idle()

    def on_mouse_leave(self, event):
        if self.phasor_plot.on_leave(event):
            self.canvas.draw_idle()

    # ---- results (the numbers come from app/tables.py: the same ones as in the Excel export and the PDF report)
    def show_results(self, project):
        self.last_project = project
        self.redraw_chart()
        self.show_cables(project.result)
        self.show_power(project)
        self.show_currents(project)
        self.show_billing()
        self.tabs.setCurrentWidget(self.tabCables)

    def redraw_chart(self):
        if self.last_project is not None and self.last_project.result is not None:
            draw_chart(self.chart_figure, self.chartCombo.currentText(), self.last_project)
            self.chart_canvas.draw_idle()

    @staticmethod
    def fill(table, headers, rows, red_rows=()):
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setRowCount(len(rows))
        for r, values in enumerate(rows):
            for col, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)       # results are read-only
                if r in red_rows:
                    item.setBackground(QColor("#f8d7da"))
                table.setItem(r, col, item)
        table.resizeColumnsToContents()

    def show_cables(self, result):
        self.fill(self.cablesTable, *tables.cable_table(result))

    def show_power(self, project):
        self.fill(self.totalsTable, *tables.power_table(project.result))
        self.compensationLabel.setText(tables.compensation_text(project))

    def show_currents(self, project):
        self.fill(self.currentsTable, *tables.current_table(project.result))
        self.phasor_plot.draw(*project.arrows)
        self.canvas.draw_idle()

    def show_billing(self):
        project = self.last_project
        if project is None or project.result is None:
            return
        season = SEASONS[self.seasonCombo.currentIndex()]
        table = tables.billing_table(project.result, season)
        self.fill(self.billingTable, *(table or (["Poste"], [])))
        self.billingLabel.setText(tables.billing_text(project.result, season))
