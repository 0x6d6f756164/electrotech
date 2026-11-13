import csv
import io
import os
import sys
import tempfile
import zipfile
from xml.sax.saxutils import escape

from openpyxl import Workbook
from pytest import approx, raises

from app.controller import Controller
from app.fields import FIELDS
from app.importer import SOURCE_LABELS, import_installation, norm
from app.project import Project
from app.readers import read_sheets
from engine.installation import PRESETS_DIR, Source
from tests.test_controller import FakeView

HEADER = ["Circuit", "Tableau", "Phases", "S (kVA)", "cos φ", "Phase", "Longueur (m)", "Matériau", "Chute max (%)"]
ROWS = [["CLIM 1", "CLIM", 3, 20, 0.85, None, 15, "Cu", 5], ["PDU 1", "UPS1", 1, 8.5, 0.95, "L2", 20, "Al", 5]]
SOURCE_ROWS = list(zip(SOURCE_LABELS, (3, 230, 50)))


def summary(circuits):
    return [(c.name, c.board, c.phases, round(c.power.s_kva, 4), round(c.power.cos_phi, 4), c.phase if c.phases == 1 else None,
             c.length_m, c.material) for c in circuits]


EXPECTED = [("CLIM 1", "CLIM", 3, 20.0, 0.85, None, 15.0, "cu"), ("PDU 1", "UPS1", 1, 8.5, 0.95, "L2", 20.0, "al")]


# ---------------------------------------------------------------- file builders (what Excel / LibreOffice would write)
def delimited(path, rows, delimiter=";", encoding="utf-8-sig", header=HEADER, comments=()):
    out = io.StringIO()
    for line in comments:
        out.write(f"# {line}\n")
    w = csv.writer(out, delimiter=delimiter, lineterminator="\n")
    w.writerow(header)
    for row in rows:
        w.writerow(["" if v is None else (str(v).replace(".", ",") if isinstance(v, float) and delimiter != "," else v) for v in row])
    open(path, "wb").write(out.getvalue().encode(encoding, errors="replace"))      # like Excel: a character the encoding lacks (φ in ANSI) becomes "?"


def xlsx(path, sheets):
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(list(row))
    wb.save(path)


def ods(path, sheets):
    """A spreadsheet the way LibreOffice writes it: every row padded with a repeated empty cell, a million empty rows at the end."""
    body = ""
    for name, rows in sheets.items():
        body += f'<table:table table:name="{name}"><table:table-column table:number-columns-repeated="12"/>'
        for row in rows:
            cells = ""
            for v in row:
                if v is None:
                    cells += "<table:table-cell/>"
                elif isinstance(v, (int, float)):
                    cells += f'<table:table-cell office:value-type="float" office:value="{v}"><text:p>{v}</text:p></table:table-cell>'
                else:
                    cells += f'<table:table-cell office:value-type="string"><text:p>{escape(str(v))}</text:p></table:table-cell>'
            body += f'<table:table-row>{cells}<table:table-cell table:number-columns-repeated="1000"/></table:table-row>'
        body += '<table:table-row table:number-rows-repeated="1048000"><table:table-cell table:number-columns-repeated="1024"/></table:table-row></table:table>'
    content = ('<?xml version="1.0" encoding="UTF-8"?><office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
               'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">'
               f'<office:body><office:spreadsheet>{body}</office:spreadsheet></office:body></office:document-content>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet", compress_type=zipfile.ZIP_STORED)
        z.writestr("content.xml", content)


def in_tmp(fn):
    def wrapper():
        with tempfile.TemporaryDirectory() as d:
            fn(d)
    wrapper.__name__ = fn.__name__
    return wrapper


# ---------------------------------------------------------------- every format gives the same installation
@in_tmp
def test_every_supported_format_reads_the_same_installation(d):
    paths = {}
    for name, delimiter in (("semicolon.csv", ";"), ("comma.csv", ","), ("tab.tsv", "\t"), ("pipe.txt", "|")):
        paths[name] = os.path.join(d, name)
        delimited(paths[name], ROWS, delimiter)
    paths["book.xlsx"], paths["book.ods"] = os.path.join(d, "book.xlsx"), os.path.join(d, "book.ods")
    xlsx(paths["book.xlsx"], {"Source": SOURCE_ROWS, "Circuits": [HEADER] + ROWS})
    ods(paths["book.ods"], {"Source": SOURCE_ROWS, "Circuits": [HEADER] + ROWS})
    for name, path in paths.items():
        source, circuits, meta = import_installation(path)
        assert summary(circuits) == EXPECTED, name
        assert name in meta["name"]
        assert (source is None) == name.endswith((".csv", ".tsv", ".txt"))                  # only the workbooks carry a Source sheet here
    assert import_installation(paths["book.ods"])[0] == Source(3, 230, 50)


@in_tmp
def test_csv_accents_work_with_excel_windows_encoding_and_with_utf8(d):
    for encoding in ("cp1252", "utf-8-sig", "utf-8"):
        path = os.path.join(d, f"{encoding}.csv")
        delimited(path, ROWS, encoding=encoding)
        assert summary(import_installation(path)[1]) == EXPECTED, encoding


@in_tmp
def test_csv_source_lines_set_the_source_and_blank_lines_are_ignored(d):
    path = os.path.join(d, "a.csv")
    delimited(path, ROWS, comments=[f"{SOURCE_LABELS[0]};1", f"{SOURCE_LABELS[1]};127", f"{SOURCE_LABELS[2]};60"])
    text = open(path, encoding="utf-8-sig").read().replace("\n", "\n\n")                  # blank lines everywhere
    open(path, "w", encoding="utf-8-sig").write(text)
    source, circuits, _ = import_installation(path)
    assert source == Source(1, 127.0, 60.0) and len(circuits) == 2


@in_tmp
def test_headers_ignore_case_accents_spaces_and_a_few_synonyms(d):
    path = os.path.join(d, "a.csv")
    delimited(path, ROWS, header=["nom", "TABLEAU", "phases", "S(kVA)", "cos phi", "phase", "longueur (m)", "materiau", "chute MAX (%)"])
    assert summary(import_installation(path)[1]) == EXPECTED
    assert norm("S (kVA)") == norm("s(kva)") == norm("kVA") and norm("cos φ") == norm("COS PHI") == norm("cos")


@in_tmp
def test_numbers_written_as_text_are_understood(d):
    path = os.path.join(d, "a.csv")
    delimited(path, [["x", "B", "3.0", "20,5", "0.9", "", "10", "Cu", "5"]])
    c = import_installation(path)[1][0]
    assert c.phases == 3 and c.power.s_kva == approx(20.5) and c.power.cos_phi == approx(0.9)


@in_tmp
def test_ods_with_libreoffice_style_padding_and_repeated_cells(d):
    path = os.path.join(d, "a.ods")
    ods(path, {"Circuits": [HEADER] + ROWS})
    sheets = read_sheets(path)
    assert list(sheets) == ["Circuits"] and len(sheets["Circuits"]) == 3                      # the million empty rows and the padding are gone
    assert sheets["Circuits"][1] == ("CLIM 1", "CLIM", 3.0, 20.0, 0.85, None, 15.0, "Cu", 5.0)


@in_tmp
def test_a_workbook_with_one_oddly_named_sheet_is_taken_as_the_circuits(d):
    path = os.path.join(d, "a.xlsx")
    xlsx(path, {"Feuille1": [HEADER] + ROWS})
    assert summary(import_installation(path)[1]) == EXPECTED


# ---------------------------------------------------------------- readable errors
@in_tmp
def test_problems_are_reported_in_plain_language(d):
    with raises(ValueError) as e:
        read_sheets(os.path.join(d, "a.docx"))
    assert ".docx" in str(e.value) and ".ods" in str(e.value) and ".csv" in str(e.value)
    with raises(OSError):
        read_sheets(os.path.join(d, "missing.csv"))
    empty = os.path.join(d, "empty.csv")
    open(empty, "w").write("\n\n# only a comment\n")
    with raises(ValueError):
        read_sheets(empty)
    nosep = os.path.join(d, "nosep.csv")
    open(nosep, "w").write("Circuit\nPDU\n")
    with raises(ValueError) as e:
        read_sheets(nosep)
    assert "Séparateur" in str(e.value)
    broken = os.path.join(d, "broken.ods")
    open(broken, "w").write("this is not a zip")
    with raises(ValueError) as e:
        read_sheets(broken)
    assert ".ods illisible" in str(e.value)
    missing_col = os.path.join(d, "m.csv")
    delimited(missing_col, [["x", 1, 5]], header=["Circuit", "Phases", "S (kVA)"])
    with raises(ValueError) as e:
        import_installation(missing_col)
    assert "cos φ" in str(e.value)
    two = os.path.join(d, "two.xlsx")
    xlsx(two, {"A": [HEADER] + ROWS, "B": [HEADER]})
    with raises(ValueError) as e:
        import_installation(two)
    assert "introuvable" in str(e.value) and "A, B" in str(e.value)


@in_tmp
def test_bad_value_error_names_the_line_and_column_whatever_the_format(d):
    for ext in ("csv", "ods"):
        path = os.path.join(d, f"bad.{ext}")
        rows = [["ok", "B", 1, 5, 0.9, "L1", 10, "Cu", 5], ["bad", "B", 1, 5, 1.5, "L1", 10, "Cu", 5]]
        (delimited(path, rows) if ext == "csv" else ods(path, {"Circuits": [HEADER] + rows}))
        with raises(ValueError) as e:
            import_installation(path)
        assert "ligne 3" in str(e.value) and "cos" in str(e.value), ext


@in_tmp
def test_old_xls_files_explain_what_is_missing_when_xlrd_is_not_installed(d):
    path = os.path.join(d, "old.xls")
    open(path, "wb").write(b"\xd0\xcf\x11\xe0")
    saved = sys.modules.get("xlrd", "absent")
    sys.modules["xlrd"] = None                                       # makes "import xlrd" fail, as on a computer without it
    try:
        with raises(ValueError) as e:
            read_sheets(path)
    finally:
        if saved == "absent":
            del sys.modules["xlrd"]
        else:
            sys.modules["xlrd"] = saved
    assert "xlrd" in str(e.value) and ".xlsx" in str(e.value)


# ---------------------------------------------------------------- project and controller
@in_tmp
def test_csv_round_trip_keeps_every_column(d):
    p = Project()
    p.load(PRESETS_DIR / "data_center.json")
    path = os.path.join(d, "copy.csv")
    p.save(path)
    assert open(path, "rb").read().startswith(b"\xef\xbb\xbf# ")                # BOM + the source lines first
    q = Project()
    q.load(path)
    assert q.source == p.source and len(q.circuits) == 28
    assert [[f.get(c) for f in FIELDS] for c in q.circuits] == [[f.get(c) for f in FIELDS] for c in p.circuits]


@in_tmp
def test_a_csv_without_source_lines_keeps_the_current_source(d):
    path = os.path.join(d, "a.csv")
    delimited(path, ROWS)
    p = Project()
    p.source = Source(phases=3, v_phase=240.0, freq_hz=60.0)
    p.load(path)
    assert p.source == Source(3, 240.0, 60.0) and len(p.circuits) == 2


@in_tmp
def test_saving_in_another_format_is_refused_instead_of_writing_a_wrong_file(d):
    p = Project()
    p.load(PRESETS_DIR / "data_center.json")
    with raises(ValueError):
        p.save(os.path.join(d, "x.xlsx"))
    assert not os.path.exists(os.path.join(d, "x.xlsx"))


@in_tmp
def test_the_controller_opens_every_format_and_reports_unknown_ones(d):
    view = FakeView()
    controller = Controller(Project(), view)
    controller.start()
    for name, make in (("a.csv", lambda p: delimited(p, ROWS)), ("a.ods", lambda p: ods(p, {"Circuits": [HEADER] + ROWS})),
                       ("a.xlsx", lambda p: xlsx(p, {"Circuits": [HEADER] + ROWS}))):
        path = os.path.join(d, name)
        make(path)
        view.open_path = path
        controller.open_file()
        assert len(controller.project.circuits) == 2 and f"depuis {name}" in view.status[-1], name
    before = len(view.errors)
    view.open_path = os.path.join(d, "a.docx")
    controller.open_file()
    assert len(view.errors) == before + 1 and "non pris en charge" in view.errors[-1] and len(controller.project.circuits) == 2
    view.save_path = os.path.join(d, "x.xlsx")
    controller.save_file()
    assert len(view.errors) == before + 2 and "Enregistrement possible" in view.errors[-1]
