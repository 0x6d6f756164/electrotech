"""The View. It is "passive": it shows things and forwards clicks to the controller, nothing else.
No decision and no electrical formula lives here.
The layout comes from main_window.ui (Qt Designer); loadUi() turns every widget name of the .ui into self.<name>.
"""
from cmath import phase
from math import degrees
from pathlib import Path

from PyQt6 import uic
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QFileDialog, QMainWindow, QMessageBox, QTableWidgetItem
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

from engine.billing import SEASONS
from engine.cables import INSULATIONS, METHODS
from engine.installation import PRESETS_DIR, Conditions, Source
from ui.add_load_dialog import AddLoadDialog
from ui.charts import CHART_NAMES, draw_chart
from ui.circuit_table_model import CircuitTableModel
from ui.plots import PhasorPlot

UI_FILE = Path(__file__).with_name("main_window.ui")
DECIDED_BY = {"current capacity": "courant admissible", "voltage drop": "chute de tension"}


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

        # the "Graphiques" tab: a combo box picks which chart is drawn in the host widget
        self.chart_figure = Figure(figsize=(10, 6))
        self.chart_canvas = FigureCanvasQTAgg(self.chart_figure)
        self.chartsHostLayout.addWidget(self.chart_canvas)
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

    # ---- results
    def show_results(self, project):
        self.last_project = project
        self.redraw_chart()
        self.show_cables(project.result)
        self.show_power(project)
        self.show_currents(project)
        self.show_billing()
        self.tabs.setCurrentWidget(self.tabCables)

    def show_billing(self):
        project = self.last_project
        if project is None or project.result is None:
            return
        result = project.result
        if result.billing is None:
            self.fill(self.billingTable, ["Poste"], [])
            self.billingLabel.setText(f"Facture indisponible : {result.billing_error}")
            return
        b = result.billing
        season = SEASONS[self.seasonCombo.currentIndex()]
        before, after = b.before[season], b.after[season]
        dh = lambda x: f"{x:,.0f}".replace(",", " ")
        rows = [[f"Prime fixe (puissance souscrite {before.subscribed_kw:g} kW)", "", dh(before.fixed_dh), "", dh(after.fixed_dh)]]
        for slot in before.kwh_load:
            rows.append([f"Énergie des charges, {slot}", f"{dh(before.kwh_load[slot])} kWh", dh(before.dh_load[slot]),
                         f"{dh(after.kwh_load[slot])} kWh", dh(after.dh_load[slot])])
        rows.append(["Pertes du transformateur (toutes tranches)", f"{dh(sum(before.kwh_loss.values()))} kWh", dh(before.losses_ht),
                     f"{dh(sum(after.kwh_loss.values()))} kWh", dh(after.losses_ht)])
        rows.append(["Énergie réactive facturée", f"{dh(before.excess_kvarh)} kvarh", dh(before.reactive_dh),
                     f"{dh(after.excess_kvarh)} kvarh", dh(after.reactive_dh)])
        rows.append(["TOTAL HT", "", dh(before.total_ht), "", dh(after.total_ht)])
        rows.append([f"TVA", "", dh(before.vat), "", dh(after.vat)])
        rows.append(["TOTAL TTC", "", dh(before.total_ttc), "", dh(after.total_ttc)])
        self.fill(self.billingTable, ["Poste (DH)", "Avant : quantité", "Avant : montant", "Après : quantité", "Après : montant"], rows)
        sn, p0, pcc = b.transformer
        text = (f"Facture annuelle estimée : {dh(b.annual_ttc('before'))} DH TTC avant compensation, {dh(b.annual_ttc('after'))} DH après "
                f"(économie : {dh(b.saving_year_ttc)} DH par an avec une batterie de {b.qc_kvar:.0f} kvar). "
                f"cos φ facturé : {before.cos_phi:.3f} → {after.cos_phi:.3f}. "
                f"Transformateur utilisé : {sn:g} kVA, pertes à vide {p0:.0f} W, en charge {pcc:.0f} W.")
        if sum(before.kwh_load.values()) == 0:
            text += " Aucune énergie : renseignez « Heures/mois » dans le tableau des circuits."
        if b.provisional:
            text += "  ATTENTION : tarif et transformateur PROVISOIRES (data/tariff.json, data/transformer.json)."
        self.billingLabel.setText(text)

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
        rows, red = [], []
        for r, row in enumerate(result.rows):
            c, s = row.circuit, row.sizing
            installed = "" if c.installed_section_mm2 is None else f"{c.installed_section_mm2:g}"
            if s is None:
                rows.append([c.name, f"{c.power.s_kva:.1f}", f"{row.ib:.1f}", "", "", installed, "", "", row.error, "", "", "", ""])
                red.append(r)
                continue
            rows.append([c.name, f"{c.power.s_kva:.1f}", f"{s.ib:.1f}", s.breaker_a, f"{s.section_mm2:g}", installed,
                         f"{s.drop_pct:.2f}", f"{c.max_drop_pct:g}",
                         "OK" if s.ok else "Chute de tension trop élevée", DECIDED_BY[s.limited_by],
                         f"{s.iz_a:.0f}", f"{s.k_temperature:.2f}", f"{s.k_grouping:.2f}", "provisoires" if s.provisional else "vérifiées"])
            if not s.ok:
                red.append(r)
        self.fill(self.cablesTable, ["Circuit", "S (kVA)", "Ib (A)", "Calibre (A)", "Section (mm²)", "Installée (mm²)",
                                     "Chute (%)", "Limite (%)", "Conformité", "Section imposée par",
                                     "Iz corrigé (A)", "k température", "k groupement", "Tables"], rows, red)

    def show_power(self, project):
        comp, a = project.result.compensation, project.result.compensation.after
        rows = [[board, f"{p.p_kw:.1f}", f"{p.q_kvar:.1f}", f"{p.s_kva:.1f}", f"{p.cos_phi:.3f}"]
                for board, p in project.result.totals.items()]
        rows.append(["TOTAL après compensation", f"{a.p_kw:.1f}", f"{a.q_kvar:.1f}", f"{a.s_kva:.1f}", f"{a.cos_phi:.3f}"])
        self.fill(self.totalsTable, ["Tableau", "P (kW)", "Q (kvar)", "S (kVA)", "cos φ"], rows)

        if project.source.phases == 3:
            caps = f"{comp.c_delta_uf:.0f} µF par condensateur en triangle ({comp.c_star_uf:.0f} µF en étoile)"
        else:
            caps = f"{comp.c_star_uf:.0f} µF (un seul condensateur)"
        self.compensationLabel.setText(
            f"Pour atteindre cos φ = {project.target_cos:.2f} : Qc nécessaire = {comp.qc_needed_kvar:.1f} kvar, "
            f"batterie installée = {comp.qc_installed_kvar:.0f} kvar, soit {caps}. cos φ obtenu = {a.cos_phi:.3f}.")

    def show_currents(self, project):
        before, after = project.result.currents_before, project.result.currents_after
        rows = [[name, f"{abs(before[name]):.1f}", f"{degrees(phase(before[name])):.1f}",
                 f"{abs(after[name]):.1f}", f"{degrees(phase(after[name])):.1f}"] for name in ("L1", "L2", "L3", "N")]
        self.fill(self.currentsTable, ["Conducteur", "|I| avant (A)", "Angle avant (°)", "|I| après (A)", "Angle après (°)"], rows)
        self.phasor_plot.draw(*project.arrows)
        self.canvas.draw_idle()
