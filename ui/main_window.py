from pathlib import Path

from PyQt6 import uic
from PyQt6.QtCore import QEvent, QObject, QSettings, Qt, QTimer
from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import (QApplication, QDialog, QFileDialog, QLayout, QMainWindow, QMessageBox, QTableWidgetItem,
                             QTextBrowser, QVBoxLayout)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

from controllers import tables
from controllers.help_text import TOOLTIPS, comparison_hint, help_html
from controllers.scenarios import SCENARIOS
from models.billing import SEASONS
from models.cables import INSULATIONS, METHODS
from models.installation import Conditions, Source
from ui.add_load_dialog import AddLoadDialog
from ui.charts import CHART_NAMES, COMPARISON_CHART_NAMES, draw_chart, draw_comparison_chart
from ui.layout import spread
from ui.circuit_table_model import CircuitTableModel
from ui import theme
from ui.plots import PhasorPlot
from ui.zoom import ZoomPan

UI_FILE = Path(__file__).with_name("main_window.ui")


def fit_columns(table):
    """Dimensionne chaque colonne selon son contenu, puis répartit l'espace libre équitablement (voir ui/layout.py)."""
    header = table.horizontalHeader()
    if header.count() == 0:
        return
    table.resizeColumnsToContents()
    widths = [header.sectionSize(i) for i in range(header.count())]
    for i, width in enumerate(spread(widths, table.viewport().width())):
        header.resizeSection(i, width)


START_DIR = str(Path.home())          # Dossier initial par défaut pour les boîtes de dialogue de fichiers


class FitOnResize(QObject):
    """Filtre d'événements : recalcule la largeur des colonnes lorsque la zone visible du tableau change de taille."""

    def __init__(self, table):
        super().__init__(table)
        self.table = table
        table.viewport().installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Resize:
            # Diffère l'ajustement au tour d'événement suivant afin que Qt achève d'abord sa propre mise en page.
            QTimer.singleShot(0, lambda: fit_columns(self.table))
        return False


class HelpDialog(QDialog):
    """Guide d'utilisation affiché dans sa propre fenêtre non modale, utilisable en parallèle de l'application."""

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
        """Met à jour ou régénère le contenu HTML du guide selon les couleurs du thème actif."""
        self.browser.setHtml(help_html(theme.palette()))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        uic.loadUi(str(UI_FILE), self)

        self.help_dialog = None
        # Intègre le diagramme vectoriel des courants dans le conteneur prévu du fichier .ui.
        self.figure = Figure(figsize=(10, 5))
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.currentsHostLayout.addWidget(self.canvas)
        self.phasor_plot = PhasorPlot(self.figure)
        self.canvas.mpl_connect("motion_notify_event", self.on_mouse_move)
        self.canvas.mpl_connect("figure_leave_event", self.on_mouse_leave)
<<<<<<< HEAD
        self.zoom_phasors = ZoomPan(self.canvas)                                  # wheel = zoom, drag = move, double-click = reset
=======
        self.zoom_phasors = ZoomPan(self.canvas)
>>>>>>> temp-final
        self.resetPhasorsButton.clicked.connect(self.zoom_phasors.reset_view)

        # Initialise la zone de tracé de l'onglet « Graphiques » pilotée par la liste déroulante.
        self.chart_figure = Figure(figsize=(10, 6))
        self.chart_canvas = FigureCanvasQTAgg(self.chart_figure)
        self.chartsHostLayout.addWidget(self.chart_canvas)
<<<<<<< HEAD
=======

        # Initialise l'onglet « Comparaison » (tableau à gauche, graphique à droite) et les scénarios.
        self.comparison_figure = Figure(figsize=(6, 5))
        self.comparison_canvas = FigureCanvasQTAgg(self.comparison_figure)
        self.comparisonChartHostLayout.addWidget(self.comparison_canvas)
        self.zoom_comparison = ZoomPan(self.comparison_canvas)
        self.comparisonChartCombo.addItems(COMPARISON_CHART_NAMES)
        self.comparisonChartCombo.currentIndexChanged.connect(self.redraw_comparison_chart)
        self.comparisonBodyLayout.setStretch(0, 3)
        self.comparisonBodyLayout.setStretch(1, 2)
        self.scenarioCombo.addItems([s.label.format(v="…") for s in SCENARIOS.values()])
        self.last_comparison = None
>>>>>>> temp-final
        self.zoom_charts = ZoomPan(self.chart_canvas)
        self.resetChartButton.clicked.connect(self.zoom_charts.reset_view)
        self.chartCombo.addItems(CHART_NAMES)
        self.chartCombo.currentIndexChanged.connect(self.redraw_chart)
        self.last_project = None

        self.seasonCombo.addItems([f"Mois d'{season}" for season in SEASONS])
        self.seasonCombo.currentIndexChanged.connect(self.show_billing)

        # Remplit les listes des modes de pose et isolants disponibles pour l'installation.
        self.methodCombo.addItems(METHODS)
        self.insulationCombo.addItems(INSULATIONS)
        self.setup_look()

    # ---- apparence et thème (couleurs et feuille de style fournis par ui/theme.py)
    def setup_look(self):
        # Harmonise l'espacement et les marges des différents onglets et conteneurs.
        for layout in self.findChildren(QLayout):
            layout.setSpacing(8)
        self.mainLayout.setContentsMargins(14, 12, 14, 8)
        for name in ("installationLayout", "cablesLayout", "powerLayout", "currentsLayout", "billingLayout", "comparisonLayout", "chartsLayout"):
            getattr(self, name).setContentsMargins(12, 12, 12, 12)
        self.headerLayout.setStretch(0, 1)

        # Configure l'alternance des couleurs de lignes et l'adaptation automatique des colonnes sur tous les tableaux.
        for table in (self.circuitsTable, self.cablesTable, self.totalsTable, self.currentsTable, self.billingTable, self.comparisonTable):
            table.setAlternatingRowColors(True)
            table.horizontalHeader().setStretchLastSection(False)
            FitOnResize(table)

        # Restaure le thème enregistré dans les préférences de l'application (clair par défaut).
        self.themeCombo.addItems([name.capitalize() for name in theme.THEME_NAMES])
        saved = str(QSettings("EMI-GI", "dimensionnement").value("theme", "clair"))
        saved = saved if saved in theme.THEME_NAMES else "clair"
        self.themeCombo.setCurrentIndex(theme.THEME_NAMES.index(saved))
        self.themeCombo.currentIndexChanged.connect(self.on_theme_chosen)

        # Applique les info-bulles contextuelles définies dans app/help_text.py.
        for name, text in TOOLTIPS.items():
            getattr(self, name).setToolTip(text)
        self.comparisonIntroLabel.setText(comparison_hint(None, None))

        self.helpButton.clicked.connect(lambda _=False: self.show_help())
        self.apply_theme(saved)

    def show_help(self):
        # Ouvre ou ramène au premier plan la fenêtre d'aide tout en actualisant son thème.
        if self.help_dialog is None:
            self.help_dialog = HelpDialog(self)
        self.help_dialog.refresh()
        self.help_dialog.show()
        self.help_dialog.raise_()
        self.help_dialog.activateWindow()

    def on_theme_chosen(self, index):
        # Mémorise le thème sélectionné pour les prochaines ouvertures et l'applique immédiatement.
        name = theme.THEME_NAMES[index]
        QSettings("EMI-GI", "dimensionnement").setValue("theme", name)
        self.apply_theme(name)

    @staticmethod
    def qt_palette():
        """Construit une QPalette à partir du thème actif pour compléter la feuille de style sur les éléments natifs."""
        p, palette = theme.palette(), QPalette()
        for role, key in theme.QT_PALETTE_ROLES.items():
            palette.setColor(getattr(QPalette.ColorRole, role), QColor(p[key]))
        for role, key in theme.QT_DISABLED_ROLES.items():
            palette.setColor(QPalette.ColorGroup.Disabled, getattr(QPalette.ColorRole, role), QColor(p[key]))
        return palette

    def apply_theme(self, name):
        # Applique la palette, la feuille de style et le schéma de couleurs Qt, puis redessine les vues déjà affichées.
        theme.set_theme(name)
        app = QApplication.instance()
        scheme = getattr(Qt, "ColorScheme", None)
        if scheme is not None and hasattr(app.styleHints(), "setColorScheme"):
            app.styleHints().setColorScheme(scheme.Dark if name == "sombre" else scheme.Light)
        app.setPalette(self.qt_palette())
        app.setStyleSheet(theme.qss())
        if self.help_dialog is not None:
            self.help_dialog.refresh()
        for figure, canvas in ((self.figure, self.canvas), (self.chart_figure, self.chart_canvas), (self.comparison_figure, self.comparison_canvas)):
            figure.set_facecolor(theme.palette()["surface"])
            canvas.draw_idle()
        project = self.last_project
        if project is not None and project.result is not None:
            self.show_cables(project.result)
            self.show_currents(project)
            self.redraw_chart()
        if self.last_comparison is not None:
            self.show_comparison(*self.last_comparison)

    def set_controller(self, controller):
        """Relie les signaux d'interface aux méthodes du contrôleur."""
        self.controller = controller
        self.openButton.clicked.connect(controller.open_file)
        self.saveButton.clicked.connect(controller.save_file)
        self.addLoadButton.clicked.connect(controller.add_load)
        self.addRowButton.clicked.connect(controller.add_circuit)
        self.balanceButton.clicked.connect(controller.balance_phases)
        self.removeRowButton.clicked.connect(lambda: controller.remove_circuit(self.circuitsTable.currentIndex().row()))
        self.calculateButton.clicked.connect(controller.calculate)
        self.exportButton.clicked.connect(controller.export_results)

        # Connecte les actions propres aux deux installations A et B de l'onglet Comparaison.
        for which in ("A", "B"):
            getattr(self, f"useCurrent{which}Button").clicked.connect(lambda _=False, w=which: controller.comparison_use_current(w))
            getattr(self, f"loadFile{which}Button").clicked.connect(lambda _=False, w=which: controller.comparison_load_file(w))
            getattr(self, f"surface{which}Spin").valueChanged.connect(lambda value, w=which: controller.set_surface(w, value))

        self.scenarioCombo.currentIndexChanged.connect(self.update_scenario_value_box)
        self.update_scenario_value_box()
        self.applyScenarioButton.clicked.connect(self.apply_selected_scenario)

    def selected_scenario_key(self):
        # Retourne l'identifiant du scénario actuellement sélectionné.
        return list(SCENARIOS)[self.scenarioCombo.currentIndex()]

    def update_scenario_value_box(self):
        """Affiche et configure le champ numérique uniquement si le scénario choisi accepte un paramètre réglable."""
        param = SCENARIOS[self.selected_scenario_key()].param
        self.scenarioValueSpin.setVisible(param is not None)
        if param is None:
            return
        spin = self.scenarioValueSpin
        spin.setDecimals(param.decimals)
        spin.setRange(param.minimum, param.maximum)
        spin.setSingleStep(10 ** -param.decimals if param.decimals else 1)
        spin.setPrefix(param.prefix)
        spin.setSuffix(param.suffix)
        spin.setValue(param.default)
        spin.setToolTip(param.label)

    def apply_selected_scenario(self):
        # Transmet au contrôleur le scénario sélectionné ainsi que sa valeur paramétrée éventuelle.
        key = self.selected_scenario_key()
        value = self.scenarioValueSpin.value() if SCENARIOS[key].param else None
        self.controller.apply_scenario(key, value)

    # ================================================================== méthodes appelées par le contrôleur
    # ---- tableau d'entrée des circuits
    def set_circuits(self, circuits):
        # Associe le modèle de données au tableau des circuits et raccorde ses signaux d'édition.
        self.model = CircuitTableModel(circuits)
        self.model.edited.connect(self.controller.inputs_changed)
        self.model.invalid_input.connect(self.show_status)
        self.circuitsTable.setModel(self.model)

    def refresh_circuits(self):
        # Rafraîchit l'affichage de la liste des circuits et réajuste les colonnes.
        self.model.refresh()
        fit_columns(self.circuitsTable)

    # ---- paramètres de la source et conditions générales
    def show_settings(self, source, target_cos, step_kvar, defaults):
        # Affiche dans le formulaire les paramètres de la source, de compensation et de pose.
        self.sourceTypeCombo.setCurrentIndex(0 if source.phases == 3 else 1)
        self.vPhaseSpin.setValue(source.v_phase)
        self.freqSpin.setValue(source.freq_hz)
        self.targetCosSpin.setValue(target_cos)
        self.stepSpin.setValue(step_kvar)
        self.ambientSpin.setValue(defaults.ambient_c)
        self.methodCombo.setCurrentText(defaults.method)
        self.insulationCombo.setCurrentText(defaults.insulation)

    def read_settings(self):
        # Lit et assemble les objets Source et Conditions ainsi que les paramètres de compensation saisis.
        source = Source(phases=3 if self.sourceTypeCombo.currentIndex() == 0 else 1,
                        v_phase=self.vPhaseSpin.value(), freq_hz=self.freqSpin.value())
        defaults = Conditions(method=self.methodCombo.currentText(), insulation=self.insulationCombo.currentText(),
                              ambient_c=self.ambientSpin.value())
        return source, self.targetCosSpin.value(), self.stepSpin.value(), defaults

    # ---- boîtes de dialogue et messages
    def ask_open_path(self):
        # Demande le chemin d'un fichier d'installation (JSON, tableur ou fichier texte délimité).
        return QFileDialog.getOpenFileName(self, "Ouvrir une installation", START_DIR,
                                           "Toutes les installations (*.json *.xlsx *.xlsm *.xls *.ods *.csv *.tsv *.txt);;"
                                           "JSON (*.json);;Excel (*.xlsx *.xlsm *.xls);;LibreOffice (*.ods);;Texte / CSV (*.csv *.tsv *.txt)")[0]

    def ask_save_path(self):
        # Demande le chemin d'enregistrement de l'installation et ajoute l'extension adaptée si omise.
        path, chosen = QFileDialog.getSaveFileName(self, "Enregistrer l'installation", START_DIR, "JSON (*.json);;Tableau CSV (*.csv)")
        if path and not Path(path).suffix:
            path += ".csv" if "csv" in chosen else ".json"
        return path

    def ask_export_path(self):
        # Demande le chemin d'export du rapport (PDF ou Excel) et complète l'extension si nécessaire.
        path, chosen = QFileDialog.getSaveFileName(self, "Exporter les résultats", "resultats", "Rapport PDF (*.pdf);;Classeur Excel (*.xlsx)")
        if path and not Path(path).suffix:
            path += ".xlsx" if "xlsx" in chosen else ".pdf"
        return path

    def ask_new_load(self, load_types, build):
        """Ouvre la boîte de dialogue d'ajout de charge et retourne le Circuit créé, ou None en cas d'annulation."""
        dialog = AddLoadDialog(self, load_types, build)
        return dialog.circuit if dialog.exec() else None

    def ask_confirmation(self, title, text):
        # Affiche une boîte de confirmation Oui/Non et retourne True si l'utilisateur accepte.
        buttons = QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        return QMessageBox.question(self, title, text, buttons) == QMessageBox.StandardButton.Yes

    def show_error(self, message):
        # Affiche un message d'erreur dans une boîte d'alerte.
        QMessageBox.warning(self, "Erreur", message)

    def show_status(self, message):
        # Affiche un message ponctuel dans la barre d'état.
        self.statusbar.showMessage(message)

    # ---- survol interactif du diagramme des courants
    def on_mouse_move(self, event):
        # Redessine le canevas uniquement si l'info-bulle du diagramme de phaseurs a changé.
        if self.phasor_plot.on_move(event):
            self.canvas.draw_idle()

    def on_mouse_leave(self, event):
        # Masque l'info-bulle lorsque le curseur quitte la figure.
        if self.phasor_plot.on_leave(event):
            self.canvas.draw_idle()

    # ---- affichage des résultats (valeurs issues de app/tables.py, identiques aux exports Excel et PDF)
    def show_results(self, project, switch_tab=True):
        # Met à jour l'ensemble des vues de résultats et bascule éventuellement vers l'onglet Câbles.
        self.last_project = project
        self.redraw_chart()
        self.show_cables(project.result)
        self.show_power(project)
        self.show_currents(project)
        self.show_billing()
        if switch_tab:
            self.tabs.setCurrentWidget(self.tabCables)

    # ---- onglet comparaison
    @staticmethod
    def describe_slot(slot):
        # Résume l'installation associée à un emplacement A ou B de comparaison.
        if slot is None:
            return "Aucune installation choisie"
        total = slot.project.result.totals["ALL"]
        return f"{slot.name}\n{len(slot.project.circuits)} circuits · {total.s_kva:.0f} kVA · cos φ {total.cos_phi:.2f}"

    def show_comparison(self, slot_a, slot_b, comparison):
        # Met à jour les résumés des installations A et B, le tableau comparatif, la coloration des écarts et le graphique.
        self.last_comparison = (slot_a, slot_b, comparison)
        self.comparisonIntroLabel.setText(comparison_hint(slot_a, slot_b))
        for slot, label, spin in ((slot_a, self.slotALabel, self.surfaceASpin), (slot_b, self.slotBLabel, self.surfaceBSpin)):
            label.setText(self.describe_slot(slot))
            # Bloque temporairement les signaux afin que l'affichage de la surface ne déclenche pas une mise à jour en boucle.
            spin.blockSignals(True)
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
        colors = {"better": theme.palette()["capacitor"], "worse": theme.palette()["danger"]}
        for r, verdict in enumerate(verdicts):
            if verdict in colors:
                for col in (3, 4):
                    self.comparisonTable.item(r, col).setForeground(QColor(colors[verdict]))
        self.redraw_comparison_chart()

    def redraw_comparison_chart(self):
        # Redessine le graphique comparatif sélectionné si deux installations sont actives.
        if self.last_comparison is not None and self.last_comparison[2] is not None:
            draw_comparison_chart(self.comparison_figure, self.comparisonChartCombo.currentText(), self.last_comparison[2])
            self.comparison_canvas.draw_idle()

    def redraw_chart(self):
        # Redessine le graphique de résultats sélectionné si une étude a déjà été calculée.
        if self.last_project is not None and self.last_project.result is not None:
            draw_chart(self.chart_figure, self.chartCombo.currentText(), self.last_project)
            self.chart_canvas.draw_idle()

    @staticmethod
    def fill(table, headers, rows, red_rows=()):
        # Remplit un tableau de résultats en lecture seule, surligne les lignes signalées et ajuste les colonnes.
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setRowCount(len(rows))
        for r, values in enumerate(rows):
            for col, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if r in red_rows:
                    item.setBackground(QColor(theme.palette()["danger_bg"]))
                    item.setForeground(QColor(theme.palette()["text"]))
                table.setItem(r, col, item)
        fit_columns(table)
        table.verticalHeader().setVisible(False)

    def show_cables(self, result):
        # Affiche le tableau des câbles, calibres de protection et chutes de tension.
        self.fill(self.cablesTable, *tables.cable_table(result))

    def show_power(self, project):
        # Affiche le bilan des puissances et la synthèse de compensation réactive.
        self.fill(self.totalsTable, *tables.power_table(project.result))
        self.compensationLabel.setText(tables.compensation_text(project))

    def show_currents(self, project):
        # Affiche le tableau des courants par conducteur et met à jour le diagramme vectoriel.
        self.fill(self.currentsTable, *tables.current_table(project.result))
        self.phasor_plot.draw(*project.arrows)
        self.canvas.draw_idle()

    def show_billing(self):
        # Affiche le tableau et le commentaire de facturation MT pour la saison sélectionnée.
        project = self.last_project
        if project is None or project.result is None:
            return
        season = SEASONS[self.seasonCombo.currentIndex()]
        table = tables.billing_table(project.result, season)
        self.fill(self.billingTable, *(table or (["Poste"], [])))
        self.billingLabel.setText(tables.billing_text(project.result, season))