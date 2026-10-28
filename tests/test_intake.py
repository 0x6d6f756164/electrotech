import json
import os
import tempfile
from datetime import time
from openpyxl import load_workbook
from pytest import approx, raises

from engine import cables
from engine.billing import SEASONS, load_tariff, load_transformer
from tools.intake import Intake, hour, number, season
from tools.make_template import OUT, build

SECTIONS = cables.SECTIONS


def filled_workbook(directory, tweak=None):
    """The real template, filled in like the analysis team would (values taken from the program's own tables, so the
    hand-calculated cases below are consistent with it)."""
    build()
    wb = load_workbook(OUT)

    ws = wb["Intensités admissibles"]                                    # rows 2.. are pre-filled combinations (Isolant, '', Matériau, n)
    ws["B2"], ws["B3"] = "C", "C"                                        # PVC Cu 2 conductors / PVC Cu 3 conductors
    for row, factor in ((2, 1.11), (3, 1.0)):
        for i, section in enumerate(SECTIONS):
            ws.cell(row=row, column=5 + i, value=round(cables.IZ_BASE[section] * factor, 1))
        ws.cell(row=row, column=5 + len(SECTIONS), value="NF C 15-100, tableau test")

    ws = wb["Facteur température"]
    for r, t in enumerate(range(10, 65, 5), start=2):
        ws.cell(row=r, column=2, value=cables.TABLES["k_temperature"]["PVC"][str(t)])
        ws.cell(row=r, column=3, value=cables.TABLES["k_temperature"]["PR"][str(t)])
    ws = wb["Facteur groupement"]
    for r, n in enumerate((1, 2, 3, 4, 5, 6, 7, 8, 9, 12, 16, 20), start=2):
        ws.cell(row=r, column=2, value=cables.TABLES["k_grouping"]["default"][str(n)])

    ws = wb["Hypothèses"]
    for r, v in enumerate((35, "C", "PVC", 3, 5, 0.96, 0.92, 1, 0.9, 0.4, None, None), start=2):
        ws.cell(row=r, column=2, value=v)

    ws = wb["Tarif MT"]
    for r, v in enumerate(("Tarif test", "2026-01", "ONEE grille test", None, 40, 0, "14 %", "kvarh au-dessus du seuil", "0,8", 0.25), start=2):
        ws.cell(row=r, column=2, value=v)
    ws = wb["Tranches"]
    rows = [("creuses", "hiver", "22:00", "07:00", 0.6), ("pleines", "hiver", time(7, 0), time(17, 0), 0.9), ("pointe", "hiver", "17h", "22h", 1.3),
            ("creuses", "été", 23, 7, 0.6), ("pleines", "été", 7, 18, 0.9), ("pointe", "été", 18, 23, 1.3)]
    for r, row in enumerate(rows, start=2):
        for c, v in enumerate(row, start=1):
            ws.cell(row=r, column=c, value=v)

    ws = wb["Transformateur"]
    for r, v in enumerate((400, 20000, 400, 800, 4600, 4, "plaque signalétique"), start=2):
        ws.cell(row=r, column=2, value=v)

    ws = wb["Cas de référence câbles"]
    for c, v in enumerate(["CAS-X", "PDU 8,5 kVA", 1, 8.5, 0.95, 20, "Cu", "C", 36.96, 40, 6, 2.3, "calcul à la main", "PVC", 30, 1], start=1):
        ws.cell(row=2, column=c, value=v)                              # the first pre-numbered line of the sheet
    ws = wb["Cas de référence global"]
    ws["C2"], ws["D2"], ws["E2"], ws["F2"] = 100, 75, 0.95, 42.13
    if tweak:
        tweak(wb)
    path = os.path.join(directory, "filled.xlsx")
    wb.save(path)
    return path


def test_cell_parsers():
    assert number("14 %") == 14 and number("0,8") == 0.8 and number(None) is None and number("") is None
    with raises(ValueError):
        number("abc")
    assert hour("22:00") == 22 and hour("17h") == 17 and hour(time(7, 0)) == 7 and hour(23.0) == 23 and hour(0.5) == 12 and hour("24:00") == 0
    with raises(ValueError):
        hour("22:30")
    assert season("Hiver") == "hiver" and season("ETE") == "été" and season("été") == "été" and season("toutes") == "toutes"


def test_untouched_template_reports_nothing_delivered_and_writes_nothing():
    build()
    intake = Intake(OUT)
    assert intake.errors == [] and intake.delivered == []
    assert {"Tarif MT", "Tranches", "Transformateur", "Hypothèses"} <= {m.split(" (")[0] for m in intake.missing}
    with tempfile.TemporaryDirectory() as d:
        assert intake.apply(d) == []


def test_a_filled_workbook_is_read_without_errors():
    with tempfile.TemporaryDirectory() as d:
        intake = Intake(filled_workbook(d))
    assert intake.errors == [], intake.errors
    assert len(intake.data["iz_tables"]) == 2 and set(intake.data["k_temperature"]) == {"PVC", "PR"}
    assert intake.data["tariff"]["vat_pct"] == 14 and intake.data["tariff"]["cos_threshold"] == 0.8 and len(intake.data["tariff"]["slots"]) == 6
    assert intake.data["assumptions"]["ambient_c"] == 35 and intake.data["assumptions"]["cos_led"] == 0.92
    assert intake.data["transformer"]["pcc_w"] == 4600


def test_apply_writes_files_the_program_can_load_and_keeps_a_backup():
    with tempfile.TemporaryDirectory() as d:
        data_dir = os.path.join(d, "data")
        os.makedirs(data_dir)
        for name in ("cables.json", "tariff.json", "transformer.json", "assumptions.json"):
            with open(os.path.join(os.path.dirname(cables.__file__), "..", "data", name), encoding="utf-8") as f:
                open(os.path.join(data_dir, name), "w", encoding="utf-8").write(f.read())
        written = Intake(filled_workbook(d)).apply(data_dir)
        assert set(written) == {"cables.json", "tariff.json", "transformer.json", "assumptions.json", "reference_cases.json"}
        assert any(n.startswith("backup_") for n in os.listdir(data_dir))

        c = json.load(open(os.path.join(data_dir, "cables.json"), encoding="utf-8"))
        assert c["_STATUS"].startswith("VERIFIED") and len(c["iz_tables"]) == 2 and c["methods"] == ["C"]
        assert "derived" not in json.dumps(c["iz_tables"]) and "B" in c["iz_derived_factors"]["method"]       # estimates kept for the rest
        tariff = load_tariff(os.path.join(data_dir, "tariff.json"))
        assert not tariff.provisional and tariff.vat_pct == 14 and tariff.reactive_cos_threshold == 0.8
        assert all(len(tariff.hourly(s)) == 24 for s in SEASONS) and tariff.hourly("hiver")[22][0] == "creuses"
        tr = load_transformer(os.path.join(data_dir, "transformer.json"))
        assert (tr.s_kva, tr.p0_w, tr.pcc_w, tr.provisional) == (400, 800, 4600, False)
        a = json.load(open(os.path.join(data_dir, "assumptions.json"), encoding="utf-8"))
        assert a["_STATUS"].startswith("VERIFIED") and a["ambient_c"] == 35 and a["drop_other_pct"] == 5
        assert len(json.load(open(os.path.join(data_dir, "reference_cases.json"), encoding="utf-8"))["cable_cases"]) == 1


def test_errors_name_the_sheet_and_the_line_and_block_the_import():
    def spoil(wb):
        wb["Facteur température"]["B4"] = 3.0                           # impossible factor
        wb["Tranches"]["D2"] = "21:30"                                    # half hours are not supported
        wb["Tarif MT"]["B6"] = "beaucoup"                                 # text where a number is expected
        wb["Intensités admissibles"]["E3"] = None                         # one empty section cell
    with tempfile.TemporaryDirectory() as d:
        intake = Intake(filled_workbook(d, spoil))
        text = " ".join(intake.errors)
        assert "[Facteur température] ligne 4" in text and "[Tranches] ligne 2" in text and "[Tarif MT]" in text and "[Intensités admissibles] ligne 3" in text
        with raises(ValueError):
            intake.apply(os.path.join(d, "data"))


def test_a_tariff_that_leaves_an_hour_uncovered_is_refused():
    def spoil(wb):
        wb["Tranches"]["D4"] = "21:00"                                    # winter peak now ends at 21h: hour 21 is uncovered
    with tempfile.TemporaryDirectory() as d:
        assert any("non couvertes" in e for e in Intake(filled_workbook(d, spoil)).errors)


def test_tariff_sheets_must_be_filled_together():
    def spoil(wb):
        for row in wb["Tranches"].iter_rows(min_row=2, max_row=7):
            for cell in row:
                cell.value = None
    with tempfile.TemporaryDirectory() as d:
        assert any("« Tranches » est vide" in e for e in Intake(filled_workbook(d, spoil)).errors)


def test_comparison_with_hand_calculations_reports_matches_and_gaps():
    with tempfile.TemporaryDirectory() as d:
        report = Intake(filled_workbook(d)).report()
    assert "CAS-X" in report and "Ib 36.96 vs 36.96 OK" in report and "calibre 40.00 vs 40 OK" in report
    assert "GLOB-1" in report and "Qc 42.13 vs 42.13 OK" in report
    assert "PRÊT À IMPORTER" in report

    def wrong(wb):
        wb["Cas de référence câbles"]["K2"] = 16                          # the hand calculation says 16 mm2, the program says 6
    with tempfile.TemporaryDirectory() as d:
        bad = Intake(filled_workbook(d, wrong)).report()
    assert "ÉCART" in bad and "1 écart(s)" in bad
