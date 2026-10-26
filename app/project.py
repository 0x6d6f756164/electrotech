"""The application state: everything the user is working on. One object, no Qt, no widgets."""
from dataclasses import dataclass, field
from typing import Optional

from engine.analysis import Analysis, analyze
from app.importer import import_xlsx
from app.phasors import build_arrows
from engine.installation import Circuit, Source, load_preset, save_preset
from engine.loads import power_from_s


@dataclass
class Project:
    source: Source = field(default_factory=Source)
    circuits: list = field(default_factory=list)
    target_cos: float = 0.95
    step_kvar: float = 5.0                  # 0 = exact value, no bank steps
    meta: dict = field(default_factory=dict)        # extra keys of the loaded file (name, assumptions, ...)
    result: Optional[Analysis] = None       # None = nothing calculated yet, or inputs changed since
    arrows: Optional[tuple] = None          # (before, after) lists of phasor Arrow for the current diagram, same lifetime as result

    def invalidate(self):
        """The inputs changed: the stored results no longer match them."""
        self.result = self.arrows = None

    def load(self, path):
        if str(path).lower().endswith(".xlsx"):         # filled-in Excel template from the data team
            source, circuits, meta = import_xlsx(path)
        else:                                           # JSON preset
            source, circuits, raw = load_preset(path)   # may raise OSError / KeyError / ValueError
            meta = {k: v for k, v in raw.items() if k not in ("source", "circuits")}
        self.source = source
        self.circuits[:] = circuits                     # same list object: the table model keeps pointing to it
        self.meta = meta
        self.invalidate()

    def save(self, path):
        save_preset(path, self.source, self.circuits, self.meta)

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
        self.result = analyze(self.source, self.circuits, self.target_cos, self.step_kvar or None)
        self.arrows = (build_arrows(self.circuits, self.source, self.result.currents_before),
                       build_arrows(self.circuits, self.source, self.result.currents_after,
                                    self.result.compensation.qc_installed_kvar))
        return self.result
