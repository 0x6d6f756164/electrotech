"""The application state: everything the user is working on. One object, no Qt, no widgets."""
from dataclasses import dataclass, field
from typing import Optional

from engine.analysis import Analysis, analyze
from app.assumptions import ASSUMPTIONS as A
from app.importer import import_installation
from app.writers import write_csv
from app.phasors import build_arrows
from engine.installation import Circuit, Conditions, Source, load_preset, save_preset
from engine.loads import power_from_s


@dataclass
class Project:
    source: Source = field(default_factory=Source)
    circuits: list = field(default_factory=list)
    target_cos: float = A["target_cos"]
    step_kvar: float = 5.0                  # 0 = exact value, no bank steps
    defaults: Conditions = field(default_factory=lambda: Conditions(A["method"], A["insulation"], A["ambient_c"]))    # ambient temperature, default installation method and insulation
    meta: dict = field(default_factory=dict)        # extra keys of the loaded file (name, assumptions, ...)
    result: Optional[Analysis] = None       # None = nothing calculated yet, or inputs changed since
    arrows: Optional[tuple] = None          # (before, after) lists of phasor Arrow for the current diagram, same lifetime as result

    def invalidate(self):
        """The inputs changed: the stored results no longer match them."""
        self.result = self.arrows = None

    def load(self, path):
        """Open an installation: .json (our own format) or any file app/readers.py can read (Excel, .ods, .xls, .csv...).
        A file that gives no source (a CSV without # lines) keeps the current one."""
        if str(path).lower().endswith(".json"):
            source, circuits, raw = load_preset(path)   # may raise OSError / KeyError / ValueError
            meta = {k: v for k, v in raw.items() if k not in ("source", "circuits", "conditions")}
            conditions = raw.get("conditions")
            self.defaults = Conditions(**conditions) if conditions else Conditions(A["method"], A["insulation"], A["ambient_c"])
        else:
            source, circuits, meta = import_installation(path)
        if source is not None:
            self.source = source
        self.circuits[:] = circuits                     # same list object: the table model keeps pointing to it
        self.meta = meta
        self.invalidate()

    def save(self, path):
        """.json keeps everything; .csv keeps the circuits and the source (a table that opens in Excel)."""
        suffix = str(path).lower().rsplit(".", 1)[-1]
        if suffix == "csv":
            write_csv(path, self.source, self.circuits)
        elif suffix == "json":
            d = self.defaults
            save_preset(path, self.source, self.circuits,
                        dict(self.meta, conditions={"method": d.method, "insulation": d.insulation, "ambient_c": d.ambient_c}))
        else:
            raise ValueError("Enregistrement possible en .json ou .csv")

    def add_circuit(self, circuit=None):
        """Append the given circuit, or a blank default one."""
        self.circuits.append(circuit or Circuit("Nouveau circuit", "Principal", 1, power_from_s(1.0, 0.9)))
        self.invalidate()

    def remove_circuit(self, index):
        del self.circuits[index]
        self.invalidate()

    def calculate(self):
        if not self.circuits:
            raise ValueError("Ajoutez au moins un circuit.")
        self.result = analyze(self.source, self.circuits, self.target_cos, self.step_kvar or None, self.defaults)
        self.arrows = (build_arrows(self.circuits, self.source, self.result.currents_before),
                       build_arrows(self.circuits, self.source, self.result.currents_after,
                                    self.result.compensation.qc_installed_kvar))
        return self.result
