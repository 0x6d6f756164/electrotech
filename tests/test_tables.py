from app import tables
from app.project import Project
from engine.billing import SEASONS
from engine.installation import PRESETS_DIR, Circuit, Source
from engine.loads import power_from_s


def calculated(circuits=None):
    p = Project()
    p.load(PRESETS_DIR / "data_center.json")
    if circuits is not None:
        p.circuits[:] = circuits
    p.calculate()
    return p


def test_cable_table_has_one_row_per_circuit_with_matching_columns_and_flags_failures():
    p = calculated([Circuit("trop long", "B", 1, power_from_s(8.5, 0.95), length_m=3000), Circuit("ok", "B", 1, power_from_s(1, 0.9))])
    headers, rows, red = tables.cable_table(p.result)
    assert all(len(r) == len(headers) for r in rows) and red == [0] and rows[0][8] == "Chute de tension trop élevée" and rows[1][8] == "OK"


def test_power_and_current_tables():
    p = calculated()
    headers, rows = tables.power_table(p.result)
    assert [r[0] for r in rows] == ["CLIM", "UPS1", "UPS2", "ALL", "TOTAL après compensation"] and all(len(r) == len(headers) for r in rows)
    headers, rows = tables.current_table(p.result)
    assert [r[0] for r in rows] == ["L1", "L2", "L3", "N"] and rows[0][1] == f"{abs(p.result.currents_before['L1']):.1f}"


def test_billing_table_and_texts():
    p = calculated()
    headers, rows = tables.billing_table(p.result, SEASONS[0])
    assert rows[-1][0] == "TOTAL TTC" and all(len(r) == len(headers) for r in rows)
    assert "PROVISOIRES" in tables.billing_text(p.result) and "Facture annuelle" in tables.billing_text(p.result)
    broken = calculated([Circuit("x", "B", 1, power_from_s(1, 0.9), hours_per_month=900, profile="jour")])
    assert tables.billing_table(broken.result, SEASONS[0]) is None and "indisponible" in tables.billing_text(broken.result)


def test_summary_lines_mention_the_provisional_tables_and_the_failures():
    p = calculated()
    labels = dict(tables.summary_lines(p))
    assert labels["Nombre de circuits"] == "28" and "triphasée" in labels["Source"] and "ATTENTION" in labels
    assert labels["Circuits non conformes"] == "0 sur 28"
