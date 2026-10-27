import os
import tempfile
from pytest import approx, raises
from app.fields import FIELDS
from app.project import Project
from engine.installation import PRESETS_DIR, Circuit, Conditions, load_preset
from engine.loads import power_from_s

PRESET = PRESETS_DIR / "data_center.json"


def loaded_project():
    p = Project()
    p.load(PRESET)
    return p


def field(header):
    return next(f for f in FIELDS if f.header == header)


def test_load_keeps_the_same_list_object_for_the_table_model():
    p = Project()
    the_list = p.circuits
    p.load(PRESET)
    assert p.circuits is the_list and len(the_list) == 28 and p.meta["name"].startswith("Data center")


def test_save_then_load_gives_the_same_installation():
    p = loaded_project()
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "copy.json")
        p.save(path)
        source, circuits, raw = load_preset(path)
    assert source == p.source and len(circuits) == 28 and raw["boards"] == p.meta["boards"]
    for a, b in zip(p.circuits, circuits):
        assert (a.name, a.board, a.phases, a.phase) == (b.name, b.board, b.phases, b.phase)
        assert b.power.s_kva == approx(a.power.s_kva) and b.power.cos_phi == approx(a.power.cos_phi)
        assert b.installed_section_mm2 == a.installed_section_mm2


def test_calculate_stores_the_result_and_editing_clears_it():
    p = loaded_project()
    assert p.result is None
    assert p.calculate() is p.result and p.result.compensation.after.cos_phi >= 0.95
    p.add_circuit()
    assert p.result is None and len(p.circuits) == 29


def test_calculate_without_circuits_is_an_error():
    with raises(ValueError):
        Project().calculate()


# ---- the column spec (what the table model uses)
def test_every_column_can_show_and_reparse_its_own_text():
    c = loaded_project().circuits[6]                    # PDU 1.1
    before = [f.get(c) for f in FIELDS]
    for f, text in zip(FIELDS, before):
        f.set(c, text)
    assert [f.get(c) for f in FIELDS] == before


def test_decimal_comma_is_accepted_and_bad_values_are_refused():
    c = Circuit("x", "B", 1, power_from_s(10, 0.9))
    field("cos φ").set(c, "0,85")
    assert c.power.cos_phi == approx(0.85) and c.power.s_kva == approx(10)
    for header, bad in [("cos φ", "1.5"), ("S (kVA)", "abc"), ("S (kVA)", "-3"), ("Phases", "2"), ("Matériau", "or")]:
        with raises(ValueError):
            field(header).set(c, bad)


def test_optional_columns_can_be_emptied():
    c = loaded_project().circuits[0]
    field("Section installée (mm²)").set(c, "")
    assert c.installed_section_mm2 is None


def test_conditions_and_per_circuit_overrides_survive_save_and_load():
    p = loaded_project()
    p.defaults = Conditions(method="E", insulation="PR", ambient_c=40.0)
    p.circuits[0].method, p.circuits[0].insulation, p.circuits[0].grouped = "B", "PVC", 6
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "c.json")
        p.save(path)
        q = Project()
        q.load(path)
    assert q.defaults == p.defaults
    assert (q.circuits[0].method, q.circuits[0].insulation, q.circuits[0].grouped) == ("B", "PVC", 6)
    assert q.circuits[1].method is None and q.circuits[1].grouped == 1


def test_per_circuit_conditions_change_that_circuits_section_only():
    p = loaded_project()
    base = [r.sizing.section_mm2 for r in p.calculate().rows]
    p.circuits[6].grouped = 9                                                   # PDU 1.1 shares its route with 8 other circuits
    changed = [r.sizing.section_mm2 for r in p.calculate().rows]
    assert changed[6] > base[6] and changed[:6] == base[:6] and changed[7:] == base[7:]
