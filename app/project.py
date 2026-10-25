"""The application state: everything the user is working on. One object, no Qt, no widgets."""
from dataclasses import dataclass, field
from typing import Optional

from engine.analysis import Analysis, analyze
from app.importer import import_xlsx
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

    def load(self, path):
        if str(path).lower().endswith(".xlsx"):         # filled-in Excel template from the data team
            source, circuits, meta = import_xlsx(path)
        else:                                           # JSON preset
            source, circuits, raw = load_preset(path)   # may raise OSError / KeyError / ValueError
            meta = {k: v for k, v in raw.items() if k not in ("source", "circuits")}
        self.source = source
        self.circuits[:] = circuits                     # same list object: the table model keeps pointing to it
        self.meta = meta
        self.result = None

    def save(self, path):
        save_preset(path, self.source, self.circuits, self.meta)

    def add_circuit(self, circuit=None):
        """Append the given circuit, or a blank default one."""
        self.circuits.append(circuit or Circuit("Nouveau circuit", "Principal", 1, power_from_s(1.0, 0.9)))
        self.result = None

    def remove_circuit(self, index):
        del self.circuits[index]
        self.result = None

    def calculate(self):
        if not self.circuits:
            raise ValueError("Ajoutez au moins un circuit.")
        self.result = analyze(self.source, self.circuits, self.target_cos, self.step_kvar or None)
        return self.result
