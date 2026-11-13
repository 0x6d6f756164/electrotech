"""The View. It is "passive": it shows things and forwards clicks to the controller, nothing else.
No decision and no electrical formula lives here.
The layout comes from main_window.ui (Qt Designer); loadUi() turns every widget name of the .ui into self.<name>.
"""
from pathlib import Path

from PyQt6 import uic
from PyQt6.QtCore import QEvent, QObject, QSettings, Qt, QTimer
from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import (QApplication, QDialog, QFileDialog, QLayout, QMainWindow, QMessageBox, QTableWidgetItem,
                             QTextBrowser, QVBoxLayout)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

from app import tables
from app.help_text import TOOLTIPS, comparison_hint, help_html
from app.scenarios import SCENARIOS
from engine.billing import SEASONS
from engine.cables import INSULATIONS, METHODS
from engine.installation import PRESETS_DIR, Conditions, Source
from ui.add_load_dialog import AddLoadDialog
from ui.charts import CHART_NAMES, COMPARISON_CHART_NAMES, draw_chart, draw_comparison_chart
from ui.layout import spread
from ui.circuit_table_model import CircuitTableModel
from ui import theme
from ui.plots import PhasorPlot
from ui.zoom import ZoomPan

UI_FILE = Path(__file__).with_name("main_window.ui")


def fit_columns(table):
    """Columns sized to their content, then the spare width shared evenly between them (see ui/layout.py)."""
    header = table.horizontalHeader()
    if header.count() == 0:
        return
    table.resizeColumnsToContents()
    widths = [header.sectionSize(i) for i in range(header.count())]
    for i, width in enumerate(spread(widths, table.viewport().width())):
        header.resizeSection(i, width)


class FitOnResize(QObject):
    """Event filter: redo the column layout whenever the table's visible area changes size (window resized, scroll bar appears...)."""

    def __init__(self, table):
        super().__init__(table)
        self.table = table
        table.viewport().installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Resize:
            QTimer.singleShot(0, lambda: fit_columns(self.table))             # after Qt has finished its own layout
        return False


class HelpDialog(QDialog):
    """The user guide in its own window. It is not modal: it stays open next to the application while you work."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Guide d'utilisation")
        self.resize(860, 680)
        self.browser = QTextBrowser(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.addWidget(self.browser)
        self.refresh()

    def refresh(self):
        """(Re)write the guide in the colors of the current theme."""
        self.browser.setHtml(help_html(theme.palette()))

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        uic.loadUi(str(UI_FILE), self)
        
        self.help_dialog = None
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
        self.comparison_figure = Figure(figsize=(6, 5))                       # the "Comparaison" tab: table on the left, chart on the right
        self.comparison_canvas = FigureCanvasQTAgg(self.comparison_figure)
        self.comparisonChartHostLayout.addWidget(self.comparison_canvas)
        self.zoom_comparison = ZoomPan(self.comparison_canvas)
        self.comparisonChartCombo.addItems(COMPARISON_CHART_NAMES)
        self.comparisonChartCombo.currentIndexChanged.connect(self.redraw_comparison_chart)
        self.comparisonBodyLayout.setStretch(0, 3)
        self.comparisonBodyLayout.setStretch(1, 2)
        self.scenarioCombo.addItems([label for label, _ in SCENARIOS.values()])
        self.last_comparison = None
        self.zoom_charts = ZoomPan(self.chart_canvas)
        self.resetChartButton.clicked.connect(self.zoom_charts.reset_view)
        self.chartCombo.addItems(CHART_NAMES)
        self.chartCombo.currentIndexChanged.connect(self.redraw_chart)
        self.last_project = None

        self.seasonCombo.addItems([f"Mois d'{season}" for season in SEASONS])        # "Mois d'hiver", "Mois d'été"
        self.seasonCombo.currentIndexChanged.connect(self.show_billing)

        self.methodCombo.addItems(METHODS)                    # installation conditions of the whole installation
        self.insulationCombo.addItems(INSULATIONS)
        self.setup_look()

    # ---- look and feel (colors and stylesheet come from ui/theme.py)
    def setup_look(self):
        for layout in self.findChildren(QLayout):
            layout.setSpacing(8)
        self.mainLayout.setContentsMargins(14, 12, 14, 8)
        for name in ("installationLayout", "cablesLayout", "powerLayout", "currentsLayout", "billingLayout", "comparisonLayout", "chartsLayout"):
            getattr(self, name).setContentsMargins(12, 12, 12, 12)
        self.headerLayout.setStretch(0, 1)                                      # the title takes the free space, the theme switch stays small
        for table in (self.circuitsTable, self.cablesTable, self.totalsTable, self.currentsTable, self.billingTable, self.comparisonTable):
            table.setAlternatingRowColors(True)
            table.horizontalHeader().setStretchLastSection(False)
            FitOnResize(table)
        self.themeCombo.addItems([name.capitalize() for name in theme.THEME_NAMES])
        saved = str(QSettings("EMI-GI", "dimensionnement").value("theme", "clair"))
        saved = saved if saved in theme.THEME_NAMES else "clair"
        self.themeCombo.setCurrentIndex(theme.THEME_NAMES.index(saved))
        self.themeCombo.currentIndexChanged.connect(self.on_theme_chosen)
        for name, text in TOOLTIPS.items():                                     # hover help on every control (app/help_text.py)
            getattr(self, name).setToolTip(text)
        self.comparisonIntroLabel.setText(comparison_hint(None, None))
        
        self.helpButton.clicked.connect(lambda _=False: self.show_help())
        self.apply_theme(saved)
        
    def show_help(self):
        if self.help_dialog is None:
            self.help_dialog = HelpDialog(self)
        self.help_dialog.refresh()
        self.help_dialog.show()
        self.help_dialog.raise_()                    # bring it to the front if it was already open
        self.help_dialog.activateWindow()

    def on_theme_chosen(self, index):
        name = theme.THEME_NAMES[index]
        QSettings("EMI-GI", "dimensionnement").setValue("theme", name)         # remembered for the next start
        self.apply_theme(name)

    @staticmethod
    def qt_palette():
        """The theme's colors as a QPalette: anything the stylesheet does not cover then uses them instead of the system colors."""
        p, palette = theme.palette(), QPalette()
        for role, key in theme.QT_PALETTE_ROLES.items():
            palette.setColor(getattr(QPalette.ColorRole, role), QColor(p[key]))
        for role, key in theme.QT_DISABLED_ROLES.items():
            palette.setColor(QPalette.ColorGroup.Disabled, getattr(QPalette.ColorRole, role), QColor(p[key]))
        return palette

    def apply_theme(self, name):
        theme.set_theme(name)
        app = QApplication.instance()
        scheme = getattr(Qt, "ColorScheme", None)                                # Qt 6.8+: tell Qt which scheme we draw, whatever Windows uses
        if scheme is not None and hasattr(app.styleHints(), "setColorScheme"):
            app.styleHints().setColorScheme(scheme.Dark if name == "sombre" else scheme.Light)
        app.setPalette(self.qt_palette())
        app.setStyleSheet(theme.qss())
        if self.help_dialog is not None:             # an open guide changes color with the theme
            self.help_dialog.refresh()                 # the guide is colored for the theme
        for figure, canvas in ((self.figure, self.canvas), (self.chart_figure, self.chart_canvas), (self.comparison_figure, self.comparison_canvas)):
            figure.set_facecolor(theme.palette()["surface"])
            canvas.draw_idle()
        project = self.last_project
        if project is not None and project.result is not None:                  # redraw what already shows results, in the new colors
            self.show_cables(project.result)
            self.show_currents(project)
            self.redraw_chart()
        if self.last_comparison is not None:
            self.show_comparison(*self.last_comparison)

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
        for which in ("A", "B"):                                                       # the two sides of the comparison
            getattr(self, f"useCurrent{which}Button").clicked.connect(lambda _=False, w=which: controller.comparison_use_current(w))
            getattr(self, f"loadFile{which}Button").clicked.connect(lambda _=False, w=which: controller.comparison_load_file(w))
            getattr(self, f"surface{which}Spin").valueChanged.connect(lambda value, w=which: controller.set_surface(w, value))
        self.applyScenarioButton.clicked.connect(lambda _=False: controller.apply_scenario(list(SCENARIOS)[self.scenarioCombo.currentIndex()]))

    # ================================================================== methods the controller calls
    # ---- the input table
    def set_circuits(self, circuits):
        self.model = CircuitTableModel(circuits)
        self.model.edited.connect(self.controller.inputs_changed)
        self.model.invalid_input.connect(self.show_status)
        self.circuitsTable.setModel(self.model)

    def refresh_circuits(self):
        self.model.refresh()
        fit_columns(self.circuitsTable)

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
        return QFileDialog.getOpenFileName(self, "Ouvrir une installation", str(PRESETS_DIR),
                                           "Toutes les installations (*.json *.xlsx *.xlsm *.xls *.ods *.csv *.tsv *.txt);;"
                                           "JSON (*.json);;Excel (*.xlsx *.xlsm *.xls);;LibreOffice (*.ods);;Texte / CSV (*.csv *.tsv *.txt)")[0]

    def ask_save_path(self):
        path, chosen = QFileDialog.getSaveFileName(self, "Enregistrer l'installation", str(PRESETS_DIR), "JSON (*.json);;Tableau CSV (*.csv)")
        if path and not Path(path).suffix:                                    # no extension typed: use the one of the chosen filter
            path += ".csv" if "csv" in chosen else ".json"
        return path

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
    def show_results(self, project, switch_tab=True):
        self.last_project = project
        self.redraw_chart()
        self.show_cables(project.result)
        self.show_power(project)
        self.show_currents(project)
        self.show_billing()
        if switch_tab:
            self.tabs.setCurrentWidget(self.tabCables)

    # ---- comparison tab
    @staticmethod
    def describe_slot(slot):
        if slot is None:
            return "Aucune installation choisie"
        total = slot.project.result.totals["ALL"]
        return f"{slot.name}\n{len(slot.project.circuits)} circuits · {total.s_kva:.0f} kVA · cos φ {total.cos_phi:.2f}"

    def show_comparison(self, slot_a, slot_b, comparison):
        self.last_comparison = (slot_a, slot_b, comparison)
        self.comparisonIntroLabel.setText(comparison_hint(slot_a, slot_b))       # tells the user the next step
        for slot, label, spin in ((slot_a, self.slotALabel, self.surfaceASpin), (slot_b, self.slotBLabel, self.surfaceBSpin)):
            label.setText(self.describe_slot(slot))
            spin.blockSignals(True)                                                       # setting the value here must not call the controller again
            spin.setValue(slot.surface_m2 or 0 if slot else 0)
            spin.blockSignals(False)
        if comparison is None:
            self.fill(self.comparisonTable, tables.COMPARISON_HEADERS, [])
            self.comparison_figure.clear()
            self.comparison_figure.set_facecolor(theme.palette()["surface"])
            self.comparison_canvas.draw_idle()
            return
        headers, rows, verdicts = tables.comparison_table(comparison)
        self.fill(self.comparisonTable, headers, rows)
        colors = {"better": theme.palette()["capacitor"], "worse": theme.palette()["danger"]}        # green = B is better than A, red = worse
        for r, verdict in enumerate(verdicts):
            if verdict in colors:
                for col in (3, 4):
                    self.comparisonTable.item(r, col).setForeground(QColor(colors[verdict]))
        self.redraw_comparison_chart()

    def redraw_comparison_chart(self):
        if self.last_comparison is not None and self.last_comparison[2] is not None:
            draw_comparison_chart(self.comparison_figure, self.comparisonChartCombo.currentText(), self.last_comparison[2])
            self.comparison_canvas.draw_idle()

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
                    item.setBackground(QColor(theme.palette()["danger_bg"]))
                    item.setForeground(QColor(theme.palette()["text"]))
                table.setItem(r, col, item)
        fit_columns(table)
        table.verticalHeader().setVisible(False)                                # row numbers add nothing to the result tables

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
