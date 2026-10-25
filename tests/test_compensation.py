from pytest import approx
from engine.compensation import compensate
from engine.installation import Source
from engine.loads import power_from_p
from engine.totals import phase_currents
from engine.installation import Circuit

SRC = Source()


def test_textbook_case_100kw_from_08_to_095():
    c = compensate(power_from_p(100, 0.8), 0.95, SRC, step_kvar=None)
    assert c.qc_needed_kvar == approx(42.13, abs=0.01)
    assert c.after.cos_phi == approx(0.95, abs=1e-6)


def test_bank_steps_round_up_so_target_is_reached():
    c = compensate(power_from_p(100, 0.8), 0.95, SRC, step_kvar=5)
    assert c.qc_installed_kvar == 45 and c.after.cos_phi >= 0.95


def test_already_good_power_factor_needs_nothing():
    assert compensate(power_from_p(100, 0.97), 0.95, SRC).qc_installed_kvar == 0


def test_star_capacitors_are_three_times_delta():
    c = compensate(power_from_p(100, 0.8), 0.95, SRC)
    assert c.c_star_uf == approx(3 * c.c_delta_uf)


def test_compensation_lowers_the_line_current_and_p_is_unchanged():
    loads = [Circuit("x", "B", 3, power_from_p(100, 0.8))]
    comp = compensate(loads[0].power, 0.95, SRC, step_kvar=None)
    before = phase_currents(loads, SRC)
    after = phase_currents(loads, SRC, qc_kvar=comp.qc_installed_kvar)
    assert abs(after["L1"]) < abs(before["L1"])
    assert abs(after["L1"]) == approx(abs(before["L1"]) * 0.8 / 0.95, rel=1e-6)   # I ~ P / cos_phi


def test_single_phase_source_uses_one_capacitor():
    src = Source(phases=1)
    c = compensate(power_from_p(10, 0.8), 0.95, src, step_kvar=None)
    assert c.c_delta_uf == approx(c.c_star_uf)                       # no delta/star choice with one capacitor
    omega = 2 * 3.141592653589793 * 50
    assert c.c_star_uf == approx(c.qc_installed_kvar * 1000 / (omega * 230 ** 2) * 1e6)
