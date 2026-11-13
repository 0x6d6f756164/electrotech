import matplotlib
matplotlib.use("Agg")
import os
import re
import tempfile
from copy import deepcopy
from matplotlib.figure import Figure
from openpyxl import load_workbook
from pytest import approx, raises

from app import tables
from app.comparison import BY_KEY, INDICATORS, ComparisonState, Slot, compare_values, indicator_values
from app.controller import Controller
from app.project import Project
from app.scenarios import SCENARIOS
from engine.installation import PRESETS_DIR, Circuit
from engine.loads import power_from_s
from report.excel import export_excel
from report.pdf import export_pdf
from tests.test_controller import FakeView
from ui.charts import COMPARISON_CHART_NAMES, draw_comparison_chart


def data_center():
    p = Project()
    p.load(PRESETS_DIR / "data_center.json")
    p.calculate()
    return p


def variant(key):
    p = deepcopy(data_center())
    SCENARIOS[key][1](p)
    p.calculate()
    return p


def comparison_of(a, b, surface_a=None, surface_b=None):
    state = ComparisonState()
    state.set("A", Slot(a, "A", surface_a))
    state.set("B", Slot(b, "B", surface_b))
    return state.comparison()


# ---------------------------------------------------------------- indicators
def test_indicators_agree_with_the_calculation():
    p = data_center()
    v = indicator_values(p)
    assert v["n_circuits"] == 28 and v["p_kw"] == approx(p.result.totals["ALL"].p_kw) and v["cos_after"] >= 0.95
    assert v["i_neutral"] == approx(abs(p.result.currents_after["N"])) and v["qc_bank"] == p.result.compensation.qc_installed_kvar
    assert v["failing"] == 0 and v["drop_max"] == approx(max(r.sizing.drop_pct for r in p.result.rows))
    assert v["annual_after"] == approx(p.result.billing.annual_ttc("after")) and v["saving"] == approx(p.result.billing.saving_year_ttc)
    assert set(v) == {i.key for i in INDICATORS}


def test_conductor_volume_by_hand():
    p = Project()
    p.circuits[:] = [Circuit("mono", "B", 1, power_from_s(2, 0.9), length_m=50), Circuit("tri", "B", 3, power_from_s(20, 0.9), length_m=100)]
    p.calculate()
    s1, s3 = (r.sizing.section_mm2 for r in p.result.rows)
    assert indicator_values(p)["conductor_volume"] == approx((s1 * 50 * 2 + s3 * 100 * 4) / 1000)      # 2 conductors, 4 with the neutral


def test_per_square_metre_indicators_need_a_surface():
    p = data_center()
    assert [indicator_values(p)[k] for k in ("w_m2", "kwh_m2", "cost_m2")] == [None, None, None]
    v = indicator_values(p, 5000)
    assert v["w_m2"] == approx(p.result.totals["ALL"].p_kw * 1000 / 5000) and v["kwh_m2"] == approx(v["annual_kwh"] / 5000)
    assert v["cost_m2"] == approx(v["annual_after"] / 5000)


def test_missing_bill_gives_none_for_the_bill_indicators_only():
    p = Project()
    p.circuits[:] = [Circuit("x", "B", 1, power_from_s(1, 0.9), hours_per_month=900, profile="jour")]            # impossible hours: no bill
    p.calculate()
    v = indicator_values(p)
    assert v["annual_after"] is None and v["cost_kwh"] is None and v["p_kw"] > 0


# ---------------------------------------------------------------- differences and verdicts
def test_identical_installations_are_all_the_same():
    rows = compare_values(indicator_values(data_center()), indicator_values(data_center()))
    assert rows and all(r.verdict == "same" and r.delta == approx(0, abs=1e-9) for r in rows)


def test_verdict_follows_the_direction_of_each_indicator():
    rows = {r.indicator.key: r for r in compare_values({"cos_after": 0.90, "i_neutral": 80.0, "p_kw": 100.0}, {"cos_after": 0.95, "i_neutral": 20.0, "p_kw": 120.0})}
    assert rows["cos_after"].verdict == "better"                    # higher is better
    assert rows["i_neutral"].verdict == "better" and rows["i_neutral"].pct == approx(-75.0)       # lower is better
    assert rows["p_kw"].verdict is None and rows["p_kw"].delta == approx(20.0)                    # just information
    worse = {r.indicator.key: r for r in compare_values({"cos_after": 0.95, "i_neutral": 20.0}, {"cos_after": 0.90, "i_neutral": 80.0})}
    assert worse["cos_after"].verdict == "worse" and worse["i_neutral"].verdict == "worse"


def test_unknown_values_and_zero_denominators_do_not_crash():
    rows = {r.indicator.key: r for r in compare_values({"failing": 0.0, "w_m2": None, "qc_bank": 15.0}, {"failing": 2.0, "w_m2": 30.0, "qc_bank": None})}
    assert rows["failing"].pct is None and rows["failing"].verdict == "worse"
    assert rows["w_m2"].delta is None and rows["w_m2"].verdict is None
    assert "n_circuits" not in rows                                  # unknown on both sides: not shown


# ---------------------------------------------------------------- scenarios
def test_balanced_phases_scenario_is_better_for_the_neutral_and_the_imbalance():
    rows = {r.indicator.key: r for r in comparison_of(data_center(), variant("balanced")).rows}
    for key in ("i_neutral", "spread", "spread_pct", "i_max"):
        assert rows[key].verdict == "better", key
    assert rows["p_kw"].verdict == "same"                            # same loads, only the wiring changed


def test_aluminium_scenario_needs_bigger_sections_and_has_more_voltage_drop():
    rows = {r.indicator.key: r for r in comparison_of(data_center(), variant("aluminium")).rows}
    assert rows["section_mean"].delta > 0 and rows["drop_max"].verdict == "worse"


def test_compensation_scenarios_move_the_bank_in_the_expected_direction():
    none = {r.indicator.key: r for r in comparison_of(data_center(), variant("no_compensation")).rows}
    assert none["qc_bank"].b == 0 and none["cos_after"].verdict == "worse" and none["saving"].verdict == "worse"
    high = {r.indicator.key: r for r in comparison_of(data_center(), variant("cos98")).rows}
    assert high["qc_bank"].delta > 0 and high["cos_after"].verdict == "better"


def test_hotter_scenario_needs_bigger_cables_and_copper_scenario_changes_nothing_on_a_copper_installation():
    assert {r.indicator.key: r for r in comparison_of(data_center(), variant("hotter")).rows}["section_mean"].delta > 0
    assert all(r.verdict == "same" for r in comparison_of(data_center(), variant("copper")).rows)


def test_a_scenario_never_changes_the_original_installation():
    p = data_center()
    before = [(c.material, c.phase) for c in p.circuits]
    d = deepcopy(p)
    for key in SCENARIOS:
        SCENARIOS[key][1](d)
    assert [(c.material, c.phase) for c in p.circuits] == before and p.target_cos == 0.95


# ---------------------------------------------------------------- state and table
def test_a_comparison_exists_only_when_both_sides_are_chosen():
    state = ComparisonState()
    assert state.comparison() is None
    state.set("A", Slot(data_center(), "A"))
    assert state.comparison() is None
    state.set("B", Slot(variant("balanced"), "B"))
    assert state.comparison() is not None


def test_comparison_table_text():
    headers, rows, verdicts = tables.comparison_table(comparison_of(data_center(), variant("balanced")))
    assert headers[0] == "Indicateur" and all(len(r) == len(headers) for r in rows) and len(rows) == len(verdicts)
    neutral = rows[[r[0] for r in rows].index("Courant de neutre (A)")]
    assert neutral[1] == "82.0" and neutral[3].startswith("-") and neutral[4].endswith("%") and verdicts[rows.index(neutral)] == "better"
    assert tables.format_value(None, BY_KEY["p_kw"]) == "—"


# ---------------------------------------------------------------- charts
def test_comparison_charts_draw_with_the_expected_bars_and_explain_missing_surfaces():
    c = comparison_of(data_center(), variant("balanced"), 5000, 5000)
    counts = {}
    for name in COMPARISON_CHART_NAMES:
        fig = Figure()
        draw_comparison_chart(fig, name, c)
        counts[name] = len(fig.axes[0].patches)
    assert counts == {"Puissances": 6, "Courants par conducteur": 8, "Facture annuelle par poste": 8, "Indicateurs par m²": 6}
    fig = Figure()
    draw_comparison_chart(fig, "Indicateurs par m²", comparison_of(data_center(), variant("balanced")))
    assert any("surface" in t.get_text() for t in fig.axes[0].texts)


# ---------------------------------------------------------------- controller
def started():
    view = FakeView()
    view.comparisons, view.export_path = [], ""
    view.show_comparison = lambda a, b, c: view.comparisons.append((a, b, c))
    view.ask_export_path = lambda: view.export_path
    controller = Controller(Project(), view)
    controller.start()
    return controller, view


def test_the_current_installation_button_calculates_first_when_needed_and_takes_a_snapshot():
    controller, view = started()
    assert controller.project.result is None                            # just opened: nothing calculated yet (the case that "did nothing")
    controller.comparison_use_current("A")
    assert controller.project.result is not None and controller.comparison.a is not None and len(view.comparisons) == 1
    assert view.switched is False                                       # the user stays on the Comparaison tab
    snapshot = controller.comparison.a.project
    controller.project.circuits[0].material = "al"                      # changing the live installation must not change the snapshot
    assert snapshot.circuits[0].material == "cu" and view.comparisons[-1][2] is None            # only A chosen: no comparison yet


def test_the_button_also_recalculates_stale_results_and_reports_invalid_inputs():
    controller, view = started()
    controller.calculate()
    controller.project.circuits[0].length_m = 77.0
    controller.inputs_changed()
    controller.comparison_use_current("A")
    assert controller.comparison.a.project.circuits[0].length_m == 77.0           # the snapshot has the new value
    controller2, view2 = started()
    controller2.project.circuits[:] = []                                           # nothing to calculate
    controller2.comparison_use_current("A")
    assert view2.errors and controller2.comparison.a is None


def test_scenario_needs_a_reference_then_fills_b_and_the_surface_follows():
    controller, view = started()
    controller.apply_scenario("balanced")
    assert "référence (A)" in view.status[-1]
    controller.comparison_use_current("A")
    controller.set_surface("A", 4000)
    controller.apply_scenario("aluminium")
    a, b, comparison = view.comparisons[-1]
    assert b.name.endswith("Câbles en aluminium") and b.surface_m2 == 4000 and comparison is not None
    assert all(c.material == "al" for c in b.project.circuits) and all(c.material == "cu" for c in a.project.circuits)
    controller.set_surface("B", 0)
    assert controller.comparison.b.surface_m2 is None                 # 0 means unknown


def test_comparing_with_another_file_calculates_it_with_the_current_settings():
    controller, view = started()
    controller.comparison_use_current("A")
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "mall.csv")
        open(path, "w", encoding="utf-8").write("Circuit;Tableau;Phases;S (kVA);cos φ\nBoutique 1;M;1;12;0,9\nBoutique 2;M;1;9;0,85\nClim;M;3;60;0,8\n")
        view.open_path = path
        controller.comparison_load_file("B")
        a, b, comparison = view.comparisons[-1]
        assert len(b.project.circuits) == 3 and comparison is not None and b.name.endswith("mall.csv")
        view.open_path = os.path.join(d, "missing.csv")
        before = len(view.comparisons)
        controller.comparison_load_file("B")
        assert len(view.errors) == 1 and len(view.comparisons) == before and controller.comparison.b is b          # B unchanged after a failure


def test_exports_include_the_comparison_when_there_is_one():
    controller, view = started()
    controller.calculate()
    controller.comparison_use_current("A")
    controller.apply_scenario("balanced")
    with tempfile.TemporaryDirectory() as d:
        view.export_path = os.path.join(d, "r.xlsx")
        controller.export_results()
        assert "Comparaison" in load_workbook(view.export_path).sheetnames
        view.export_path = os.path.join(d, "r.pdf")
        controller.export_results()
        with_comparison = len(re.findall(rb"/Type /Page\b", open(view.export_path, "rb").read()))
        plain = os.path.join(d, "plain.pdf")
        export_pdf(controller.project, plain)
        table_pages = -(-len(tables.comparison_table(controller.comparison.comparison())[1]) // 20)           # rows per page: 20, rounded up
        assert with_comparison == len(re.findall(rb"/Type /Page\b", open(plain, "rb").read())) + table_pages + len(COMPARISON_CHART_NAMES)
        no_comparison = os.path.join(d, "n.xlsx")
        export_excel(controller.project, no_comparison)
        assert "Comparaison" not in load_workbook(no_comparison).sheetnames


def test_pdf_with_a_comparison_that_has_worse_rows_on_the_second_table_page():
    from copy import deepcopy
    worse = variant("no_compensation")                                  # B is worse than A on several indicators
    state = ComparisonState()
    state.set("A", Slot(data_center(), "A", 5000))
    state.set("B", Slot(worse, "B", 5000))
    comparison = state.comparison()
    assert any(r.verdict == "worse" for r in comparison.rows)
    with tempfile.TemporaryDirectory() as d:
        export_pdf(data_center(), os.path.join(d, "r.pdf"), comparison)
        export_excel(data_center(), os.path.join(d, "r.xlsx"), comparison)
        assert os.path.getsize(os.path.join(d, "r.pdf")) > 5000
