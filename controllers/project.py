"""L'état de l'application : tout ce sur quoi travaille l'utilisateur."""
from dataclasses import dataclass, field
from typing import Optional

from models.analysis import Analysis, analyze
from controllers.assumptions import ASSUMPTIONS as A
from controllers.importer import import_installation
from controllers.writers import write_csv
from controllers.phasors import build_arrows
from models.installation import Circuit, Conditions, Source, load_installation, save_installation
from models.loads import power_from_s


@dataclass
class Project:
    source: Source = field(default_factory=Source)
    circuits: list = field(default_factory=list)
    target_cos: float = A["target_cos"]
    step_kvar: float = 5.0                  # Pas de gradin de la batterie de condensateurs (0 = valeur exacte sans gradins)
    defaults: Conditions = field(default_factory=lambda: Conditions(A["method"], A["insulation"], A["ambient_c"]))    # Conditions par défaut : mode de pose, isolant et température ambiante
    meta: dict = field(default_factory=dict)        # Métadonnées supplémentaires issues du fichier chargé (nom, hypothèses...)
    result: Optional[Analysis] = None       # Résultats du dernier calcul (None si aucun calcul n'a été fait ou si les données ont changé)
    arrows: Optional[tuple] = None          # Couple de listes de flèches (avant, après) pour le diagramme de phaseurs, lié à result

    def invalidate(self):
        """Efface les résultats enregistrés lorsque les données d'entrée ont été modifiées."""
        self.result = self.arrows = None

    def load(self, path):
        """Charge une installation depuis un fichier .json ou un tableur/CSV pris en charge, en conservant la source actuelle si absente."""
        if str(path).lower().endswith(".json"):
            # Lit le format JSON natif puis sépare les métadonnées et les conditions par défaut.
            source, circuits, raw = load_installation(path)
            meta = {k: v for k, v in raw.items() if k not in ("source", "circuits", "conditions")}
            conditions = raw.get("conditions")
            self.defaults = Conditions(**conditions) if conditions else Conditions(A["method"], A["insulation"], A["ambient_c"])
        else:
            # Importe les données depuis un fichier externe (Excel, CSV, etc.).
            source, circuits, meta = import_installation(path)
        # Met à jour la source uniquement si le fichier en fournit une.
        if source is not None:
            self.source = source
        # Remplace le contenu de la liste sur place pour conserver la référence utilisée par le modèle de tableau.
        self.circuits[:] = circuits
        self.meta = meta
        self.invalidate()

    def save(self, path):
        """Enregistre l'installation complète en .json ou la source et les circuits en .csv."""
        suffix = str(path).lower().rsplit(".", 1)[-1]
        if suffix == "csv":
            write_csv(path, self.source, self.circuits)
        elif suffix == "json":
            # Ajoute les conditions par défaut actuelles aux métadonnées avant d'écrire le fichier JSON.
            d = self.defaults
            save_installation(path, self.source, self.circuits,
                        dict(self.meta, conditions={"method": d.method, "insulation": d.insulation, "ambient_c": d.ambient_c}))
        else:
            raise ValueError("Enregistrement possible en .json ou .csv")

    def add_circuit(self, circuit=None):
        """Ajoute le circuit fourni ou un circuit par défaut, puis invalide les résultats précédents."""
        self.circuits.append(circuit or Circuit("Nouveau circuit", "Principal", 1, power_from_s(1.0, 0.9)))
        self.invalidate()

    def remove_circuit(self, index):
        """Supprime le circuit à l'indice indiqué et invalide les résultats précédents."""
        del self.circuits[index]
        self.invalidate()

    def calculate(self):
        """Lance l'analyse électrique complète et prépare les flèches avant et après compensation."""
        if not self.circuits:
            raise ValueError("Ajoutez au moins un circuit.")
        self.result = analyze(self.source, self.circuits, self.target_cos, self.step_kvar or None, self.defaults)
        self.arrows = (build_arrows(self.circuits, self.source, self.result.currents_before),
                       build_arrows(self.circuits, self.source, self.result.currents_after,
                                    self.result.compensation.qc_installed_kvar))
        return self.result