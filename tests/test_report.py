import os
import re
import tempfile
from openpyxl import load_workbook
from pytest import approx

from app.controller import Controller
from app.project import Project
from engine.installation import PRESETS_DIR, Circuit
from engine.loads import power_from_s
from report.excel import as_cell, export_excel
from report.pdf import export_pdf
from tests.test_controller import FakeView


def calculated(circuits=None):
    p = Project()
    p.load(PRESETS_DIR / "data_center.json")
    if circuits is not None:
        p.circuits[:] = circuits
    p.calculate()
    return p


def pdf_pages(path):
    return len(re.findall(rb"/Type /Page\b", open(path, "rb").read()))


def test_numbers_come_back_as_numbers_and_text_stays_text():
    assert as_cell("36.96") == 36.96 and as_cell("40") == 40 and isinstance(as_cell("40"), int)
    assert as_cell("OK") == "OK" and as_cell("26 968 kWh") == "26 968 kWh"


def test_excel_export_has_one_sheet_per_tab_with_the_same_numbers():
    p = calculated()
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "r.xlsx")
        export_excel(p, path)
        wb = load_workbook(path)
    assert wb.sheetnames == ["Résumé", "Circuits", "Câbles", "Puissances", "Courants", "Facture MT"]
    cables = wb["Câbles"]
    assert cables.max_row == 1 + 28 and cables["A1"].value == "Circuit"
    first = p.result.rows[0]
    assert cables["A2"].value == first.circuit.name and cables["C2"].value == approx(round(first.ib, 1)) and cables["D2"].value == first.sizing.breaker_a
    assert wb["Circuits"].max_row == 1 + 28
    summary = {r[0].value: r[1].value for r in wb["Résumé"].iter_rows(min_row=3) if r[0].value}
    assert summary["Nombre de circuits"] == "28" and "ATTENTION" in summary
    bill = wb["Facture MT"]
    assert any(cell.value == "TOTAL TTC" for row in bill.iter_rows() for cell in row)


def test_pdf_export_is_a_valid_multi_page_report():
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "r.pdf")
        export_pdf(calculated(), path)
        assert open(path, "rb").read(5) == b"%PDF-" and pdf_pages(path) == 12      # summary, cables x2, powers, diagram, 5 charts, 2 bills


def test_long_installations_get_more_table_pages():
    many = [Circuit(f"c{i}", "B", 1, power_from_s(1 + i % 5, 0.9)) for i in range(65)]
    with tempfile.TemporaryDirectory() as d:
        small, big = os.path.join(d, "s.pdf"), os.path.join(d, "b.pdf")
        export_pdf(calculated(), small)
        export_pdf(calculated(many), big)
        assert pdf_pages(big) > pdf_pages(small)


def test_exports_still_work_when_there_is_no_bill():
    broken = [Circuit("x", "B", 1, power_from_s(1, 0.9), hours_per_month=900, profile="jour")]          # impossible hours: no bill
    p = calculated(broken)
    assert p.result.billing is None
    with tempfile.TemporaryDirectory() as d:
        export_pdf(p, os.path.join(d, "r.pdf"))
        export_excel(p, os.path.join(d, "r.xlsx"))
        assert "indisponible" in str(load_workbook(os.path.join(d, "r.xlsx"))["Facture MT"]["A1"].value)


# ---- the controller side (fake window, no Qt)
def exporting_view():
    view = FakeView()
    view.export_path = ""
    view.ask_export_path = lambda: view.export_path
    controller = Controller(Project(), view)
    controller.start()
    return controller, view


def test_export_calculates_by_itself_and_cancel_does_nothing():
    controller, view = exporting_view()
    assert controller.project.result is None
    controller.export_results()                                         # dialog cancelled: path ""
    assert controller.project.result is not None and not view.errors      # the results were calculated for the export
    assert "exportés" not in view.status[-1]


def test_export_writes_pdf_and_excel_and_refuses_other_formats():
    controller, view = exporting_view()
    controller.calculate()
    with tempfile.TemporaryDirectory() as d:
        for name in ("rapport.pdf", "resultats.xlsx"):
            view.export_path = os.path.join(d, name)
            controller.export_results()
            assert os.path.getsize(view.export_path) > 1000 and f"exportés dans {name}" in view.status[-1]
        view.export_path = os.path.join(d, "resultats.docx")
        controller.export_results()
        assert "Format non reconnu" in view.errors[-1] and not os.path.exists(view.export_path)
        view.export_path = os.path.join(d, "missing_folder", "r.pdf")
        controller.export_results()
        assert "Impossible d'écrire" in view.errors[-1]


def test_results_that_are_out_of_date_are_recalculated_before_exporting():
    controller, view = exporting_view()
    controller.calculate()
    controller.project.circuits[0].length_m = 90.0
    controller.inputs_changed()                                        # a cell was edited: results are stale
    with tempfile.TemporaryDirectory() as d:
        view.export_path = os.path.join(d, "r.pdf")
        controller.export_results()
        assert os.path.getsize(view.export_path) > 1000 and controller.project.result is not None
    assert view.results[-1].rows[0].circuit.length_m == 90.0           # the export used the NEW values
