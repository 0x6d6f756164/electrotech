"""Le contrôleur : réagit aux actions de l'utilisateur, met à jour le projet et indique à la vue quoi afficher.
"""
from copy import deepcopy
from pathlib import Path

from controllers.balance_summary import summary
from controllers.comparison import ComparisonState, Slot
from controllers.load_types import LOAD_TYPES, make_circuit
from controllers.project import Project
from controllers.scenarios import SCENARIOS
from models.balancing import apply_balance, balance_phases
from report.excel import export_excel
from report.pdf import export_pdf


class Controller:
    def __init__(self, project, view):
        # Associe le projet actif, la vue et l'état de comparaison (installations A et B).
        self.project = project
        self.view = view
        self.comparison = ComparisonState()

    def start(self):
        # Initialise la liste des circuits et affiche les paramètres de départ dans la vue.
        self.view.set_circuits(self.project.circuits)
        self.view.show_settings(self.project.source, self.project.target_cos, self.project.step_kvar, self.project.defaults)

    # ---- fichiers
    def open_file(self):
        # Demande un chemin d'ouverture à la vue et charge le fichier si un chemin est choisi.
        path = self.view.ask_open_path()
        if path:
            self.load(path)

    def load(self, path):
        # Charge le fichier projet et rafraîchit l'affichage, ou signale une erreur de lecture.
        try:
            self.project.load(path)
        except (OSError, KeyError, TypeError, ValueError) as e:
            self.view.show_error(f"Impossible de lire {path}\n{e}")
            return
        self.view.show_settings(self.project.source, self.project.target_cos, self.project.step_kvar, self.project.defaults)
        self.view.refresh_circuits()
        self.view.show_status(f"{len(self.project.circuits)} circuits chargés depuis {Path(path).name}")

    def save_file(self):
        # Synchronise les paramètres saisis puis enregistre l'installation sur le disque.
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
        """Enregistre les résultats courants en rapport PDF ou classeur Excel selon l'extension choisie."""
        # Calcule d'abord les résultats si ce n'est pas déjà fait.
        if not self.ensure_calculated():
            return
        path = self.view.ask_export_path()
        if not path:
            return
        suffix = Path(path).suffix.lower()
        # Vérifie que l'extension correspond à un format d'export pris en charge.
        if suffix not in (".pdf", ".xlsx"):
            self.view.show_error("Format non reconnu : choisissez un fichier .pdf ou .xlsx")
            return
        try:
            # Exporte vers PDF ou Excel en incluant la comparaison active si elle existe.
            (export_pdf if suffix == ".pdf" else export_excel)(self.project, path, self.comparison.comparison())
        except OSError as e:
            self.view.show_error(f"Impossible d'écrire {path}\n{e}")
            return
        self.view.show_status(f"Résultats exportés dans {Path(path).name}")

    # ---- comparaison de deux installations (A = référence, B = comparée)
    def previous_surface(self, which):
        # Conserve la surface déjà saisie pour le côté A ou B lorsqu'on remplace son projet.
        slot = getattr(self.comparison, which.lower())
        return slot.surface_m2 if slot else None

    def refresh_comparison(self):
        # Met à jour l'affichage de la comparaison avec les deux côtés et les écarts calculés.
        self.view.show_comparison(self.comparison.a, self.comparison.b, self.comparison.comparison())

    def comparison_use_current(self, which):
        """Prend une copie figée de l'installation actuelle (calculée au besoin) pour le côté A ou B."""
        if not self.ensure_calculated():
            return
        p = self.project
        # Fige une copie indépendante afin que les modifications ultérieures n'altèrent pas la comparaison.
        self.comparison.set(which, Slot(deepcopy(p), p.meta.get("name", "Installation actuelle"), self.previous_surface(which)))
        self.refresh_comparison()

    def comparison_load_file(self, which):
        """Ouvre un fichier d'installation pour le côté A ou B et le calcule avec les réglages actuels."""
        path = self.view.ask_open_path()
        if not path:
            return
        self.sync_settings()
        p = self.project
        other = Project(source=deepcopy(p.source), target_cos=p.target_cos, step_kvar=p.step_kvar, defaults=p.defaults)
        try:
            # Charge le fichier (qui peut redéfinir sa propre source ou ses conditions) puis lance son calcul.
            other.load(path)
            other.calculate()
        except (OSError, KeyError, ValueError) as e:
            self.view.show_error(f"Impossible de comparer avec {path}\n{e}")
            return
        self.comparison.set(which, Slot(other, other.meta.get("name", Path(path).name), self.previous_surface(which)))
        self.refresh_comparison()

    def apply_scenario(self, key, value=None):
        """Construit B comme variante de A (phases équilibrées, câbles aluminium...) pour tester un scénario."""
        a = self.comparison.a
        if a is None:
            self.view.show_status("Choisissez d'abord l'installation de référence (A), puis un scénario pour B.")
            return
        scenario = SCENARIOS[key]
        if scenario.param and value is None:
            value = scenario.param.default
        # Applique la modification du scénario sur une copie de A puis calcule la variante.
        variant = deepcopy(a.project)
        scenario.change(variant, value)
        try:
            variant.calculate()
        except ValueError as e:
            self.view.show_error(str(e))
            return
        self.comparison.set("B", Slot(variant, f"{a.name} — {scenario.title(value)}", a.surface_m2))
        self.refresh_comparison()

    def set_surface(self, which, square_metres):
        # Enregistre la surface au sol ou l'efface si la valeur est nulle ou négative.
        slot = getattr(self.comparison, which.lower())
        if slot is not None:
            slot.surface_m2 = square_metres if square_metres > 0 else None
            self.refresh_comparison()

    # ---- édition
    def add_circuit(self):
        # Ajoute un circuit vierge au projet et rafraîchit le tableau.
        self.project.add_circuit()
        self.view.refresh_circuits()

    def add_load(self):
        """Ouvre la boîte de dialogue d'ajout de charge, crée le circuit à la validation et affiche une erreur si besoin."""
        # Met à jour la tension source avant d'ouvrir le formulaire, car certains types de charges en dépendent.
        self.sync_settings()
        circuit = self.view.ask_new_load(LOAD_TYPES, self.make_load)
        if circuit is None:
            return
        self.project.add_circuit(circuit)
        self.view.refresh_circuits()
        self.view.show_status(f"Charge ajoutée : {circuit.name} ({circuit.power.s_kva:.2f} kVA)")

    def balance_phases(self):
        """Propose une répartition équilibrée des circuits monophasés sur L1/L2/L3, l'applique si confirmé et recalcule."""
        self.sync_settings()
        # Vérifie que l'installation est triphasée et contient au moins un circuit avant de proposer un équilibrage.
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
        # Relance le calcul pour afficher immédiatement la nouvelle répartition.
        self.calculate()

    def make_load(self, type_key, values):
        # Construit un objet circuit à partir du type de charge choisi et des valeurs saisies.
        return make_circuit(type_key, values, self.project.source)

    def remove_circuit(self, row):
        # Supprime le circuit à l'index demandé s'il est valide et met à jour l'affichage.
        if 0 <= row < len(self.project.circuits):
            self.project.remove_circuit(row)
            self.view.refresh_circuits()

    def inputs_changed(self):
        """Marque les résultats comme périmés lorsqu'une donnée d'entrée est modifiée."""
        self.project.invalidate()
        self.view.show_status("Données modifiées : relancez le calcul.")

    # ---- calcul
    def ensure_calculated(self):
        """Garantit que les résultats correspondent aux entrées actuelles en lançant le calcul si nécessaire."""
        if self.project.result is not None:
            return True
        self.sync_settings()
        try:
            self.project.calculate()
        except ValueError as e:
            self.view.show_error(str(e))
            return False
        # Actualise les autres vues sans changer l'onglet actif de l'utilisateur.
        self.view.show_results(self.project, switch_tab=False)
        return True

    def sync_settings(self):
        """Copie les paramètres saisis dans le formulaire vers l'objet projet."""
        p = self.project
        p.source, p.target_cos, p.step_kvar, p.defaults = self.view.read_settings()

    def calculate(self):
        # Synchronise les paramètres, exécute le calcul complet et publie un résumé d'état.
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