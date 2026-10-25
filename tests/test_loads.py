from math import sqrt
from pytest import approx
from engine.loads import current_a, power_from_p, power_from_s, unit_power


def test_motor_uses_electrical_not_mechanical_power():
    p = unit_power("motor", p_mech_kw=7.5, eta=0.9, cos_phi=0.85)
    assert p.p_kw == approx(7.5 / 0.9)
    assert p.s_kva == approx(9.804, abs=0.001)


def test_power_triangle_3_4_5():
    p = power_from_p(10, 0.8)                 # classic: P=10, S=12.5, Q=7.5
    assert p.s_kva == approx(12.5) and p.q_kvar == approx(7.5)


def test_power_from_kva():
    assert power_from_s(8.5, 0.9).p_kw == approx(7.65)


def test_adding_loads_adds_p_and_q_not_s():
    a, b = power_from_p(10, 0.8), power_from_p(10, 0.8)
    total = a + b
    assert total.p_kw == approx(20) and total.q_kvar == approx(15)
    assert total.s_kva == approx(25)          # = sqrt(20^2 + 15^2); also here 12.5 + 12.5


def test_scaling_by_unit_count():
    assert (power_from_p(2, 1.0) * 4).p_kw == approx(8)


def test_data_center_pdu_single_phase_current():     # 8.5 kVA, 230 V  -> ~37 A
    assert current_a(8.5, 1, 230) == approx(36.96, abs=0.01)


def test_data_center_clim_three_phase_current():     # 20 kVA, 400 V -> ~28.9 A
    assert current_a(20, 3, 400) == approx(20000 / (sqrt(3) * 400))
