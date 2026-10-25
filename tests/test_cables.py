from pytest import approx, raises
from engine.cables import breaker_for, capacity_a, size_circuit, voltage_drop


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
