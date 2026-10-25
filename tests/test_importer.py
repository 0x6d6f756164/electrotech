import os
import tempfile
from openpyxl import Workbook
from pytest import approx, raises
from app.importer import SOURCE_LABELS, import_xlsx
from app.project import Project
from tools.make_template import OUT as TEMPLATE

HEADER = ["Circuit", "Tableau", "Phases", "S (kVA)", "cos φ", "Phase", "Longueur (m)", "Matériau", "Chute max (%)"]


def workbook_file(directory, rows, header=HEADER, source=(3, 230, 50), skip_sheets=()):
    wb = Workbook()
    wb.active.title = "Source"
    for r, (label, value) in enumerate(zip(SOURCE_LABELS, source), start=1):
        wb["Source"].cell(row=r, column=1, value=label)
        wb["Source"].cell(row=r, column=2, value=value)
    ws = wb.create_sheet("Circuits")
    ws.append(header)
    for row in rows:
        ws.append(row)
    for name in skip_sheets:
        del wb[name]
    path = os.path.join(directory, "data.xlsx")
    wb.save(path)
    return path


def read(rows, **kwargs):
    with tempfile.TemporaryDirectory() as d:
        return import_xlsx(workbook_file(d, rows, **kwargs))


def test_normal_import_with_excel_number_quirks():
    source, circuits, _ = read([
        ["CLIM 1", "CLIM", 3.0, 20, "0,85", None, 15, "cu", 5],          # 3.0 float, decimal comma, empty phase, lowercase material
        ["PDU 1", "UPS1", 1, 8.5, 0.95, "L2", 20, "Cu", 5],
        [None] * 9,                                                       # blank line
        ["EXEMPLE - ignoré", "X", 1, 1, 0.9, "L1", 1, "Cu", 5],
    ])
    assert source.phases == 3 and source.v_phase == 230 and len(circuits) == 2
    a, b = circuits
    assert a.phases == 3 and a.power.cos_phi == approx(0.85) and a.material == "cu"
    assert b.phase == "L2" and b.power.s_kva == approx(8.5)


def test_columns_are_found_by_name_not_position():
    _, circuits, _ = read([[0.9, 5, 1, "A"]], header=["cos φ", "S (kVA)", "Phases", "Circuit"])
    assert circuits[0].name == "A" and circuits[0].power.s_kva == 5 and circuits[0].power.cos_phi == approx(0.9)


def test_errors_say_sheet_line_and_column():
    with raises(ValueError) as e:
        read([["ok", "B", 1, 5, 0.9, "L1", 10, "Cu", 5], ["bad", "B", 1, 5, 1.5, "L1", 10, "Cu", 5]])
    assert "ligne 3" in str(e.value) and "cos" in str(e.value)


def test_missing_column_missing_sheet_and_not_an_excel_file():
    with raises(ValueError):
        read([["x", 1, 5]], header=["Circuit", "Phases", "S (kVA)"])                 # no cos φ column
    with tempfile.TemporaryDirectory() as d:
        with raises(ValueError):
            import_xlsx(workbook_file(d, [], skip_sheets=("Source",)))
        fake = os.path.join(d, "fake.xlsx")
        open(fake, "w").write("not an excel file")
        with raises(ValueError):
            import_xlsx(fake)


def test_project_opens_xlsx_files():
    with tempfile.TemporaryDirectory() as d:
        path = workbook_file(d, [["A", "B", 1, 2, 0.9, "L1", 10, "Cu", 5]])
        p = Project()
        p.load(path)
        assert len(p.circuits) == 1 and p.calculate().rows[0].sizing is not None


def test_the_empty_template_is_refused_with_a_clear_message_not_a_crash():
    with raises(ValueError):
        import_xlsx(TEMPLATE)
