from pytest import approx, raises
from engine import cables
from engine.cables import base_capacity, breaker_for, capacity, capacity_a, k_grouping, k_temperature, size_circuit, voltage_drop
from engine.installation import Conditions


def test_breaker_is_next_standard_rating():
    assert breaker_for(36.96) == 40           # matches the 40 A breakers of the data center schema
    assert breaker_for(40) == 40
    assert breaker_for(40.01) == 50


def test_aluminium_carries_less_than_copper():
    assert capacity_a(25, "al") < capacity_a(25, "cu")


def test_voltage_drop_hand_calculation():
    # single-phase, 37 A, 50 m, 10 mm2 Cu, cos_phi 0.9  (computed by hand: 7.62 V = 3.31 %)
    du, pct = voltage_drop(37, 50, 10, "cu", 0.9, phases=1)
    assert du == approx(7.62, abs=0.01) and pct == approx(3.31, abs=0.01)


def test_short_circuit_is_limited_by_capacity_long_by_voltage_drop():
    short = size_circuit(37, 10, phases=1)
    long_ = size_circuit(37, 300, phases=1)
    assert short.limited_by == "current capacity"
    assert long_.limited_by == "voltage drop" and long_.section_mm2 > short.section_mm2
    assert short.ok and long_.ok


def test_aluminium_needs_a_bigger_section():
    assert size_circuit(60, 80, 3, "al").section_mm2 >= size_circuit(60, 80, 3, "cu").section_mm2


def test_impossible_voltage_drop_is_reported_not_hidden():
    assert size_circuit(37, 5000, phases=1).ok is False


def test_current_above_largest_breaker_gives_a_clear_error():
    with raises(ValueError):
        breaker_for(10_000)


# ---- installation conditions
def test_temperature_factor_is_interpolated_and_out_of_range_is_refused():
    assert k_temperature("PVC", 30) == approx(1.0) and k_temperature("PVC", 40) == approx(0.87)
    assert k_temperature("PVC", 32.5) == approx((1.0 + 0.94) / 2)
    assert k_temperature("PR", 45) > k_temperature("PVC", 45)                # XLPE tolerates heat better
    with raises(ValueError):
        k_temperature("PVC", 70)


def test_grouping_factor_takes_the_safe_side_between_table_rows():
    assert k_grouping(1, "C") == 1.0 and k_grouping(2, "C") == approx(0.80)
    assert k_grouping(10, "C") == k_grouping(12, "C") and k_grouping(10, "C") < k_grouping(9, "C")      # 10 is not a table row: next row up
    assert k_grouping(99, "C") == k_grouping(20, "C")


def test_capacity_is_base_times_both_factors():
    c = capacity(10, "cu", Conditions(ambient_c=40, grouped=4), loaded=3)
    base, _ = base_capacity(10, "cu", "C", "PVC", 3)
    assert c.iz_a == approx(base * 0.87 * 0.65) and c.k_temperature == approx(0.87) and c.k_grouping == approx(0.65)


def test_method_insulation_and_loaded_conductors_change_the_capacity():
    c = lambda **kw: capacity_a(16, "cu", Conditions(**kw))
    assert c(method="B") < c(method="C") < c(method="E")
    assert c(insulation="PR") > c(insulation="PVC")
    assert capacity_a(16, "cu", Conditions(), loaded=2) > capacity_a(16, "cu", Conditions(), loaded=3)
    with raises(ValueError):
        capacity(16, "cu", Conditions(method="Z"))


def test_derating_forces_a_bigger_section_and_is_reported():
    easy = size_circuit(36.96, 20, 1)
    hard = size_circuit(36.96, 20, 1, conditions=Conditions(ambient_c=45, grouped=6))
    assert hard.section_mm2 > easy.section_mm2 and hard.limited_by == "current capacity"
    assert hard.k_temperature == approx(0.79) and hard.k_grouping == approx(0.57)
    assert hard.iz_a >= hard.breaker_a                                          # the corrected capacity covers the breaker


def test_a_verified_table_row_overrides_the_derived_value():
    rows = cables.TABLES["iz_tables"]
    row = dict(insulation="PVC", method="C", material="cu", loaded_conductors=3, values=[100.0] * len(cables.SECTIONS))
    rows.append(row)
    try:
        value, derived = base_capacity(10, "cu", "C", "PVC", 3)
        assert value == 100.0 and derived is False
        assert base_capacity(10, "cu", "B", "PVC", 3)[1] is True                # other combinations are still estimated
    finally:
        rows.remove(row)
    assert base_capacity(10, "cu", "C", "PVC", 3)[1] is True


def test_results_are_flagged_provisional_while_the_tables_are_placeholders():
    assert size_circuit(20, 10, 3).provisional is True
