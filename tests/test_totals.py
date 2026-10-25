from cmath import phase, rect
from math import degrees, radians
from pytest import approx, raises
from engine.installation import PRESETS_DIR, Circuit, Source, load_preset
from engine.loads import power_from_p
from engine.totals import PHASE_ANGLE, phase_currents, total_power

SRC = Source()


def circuit(phases, p_kw, cos_phi, phase="L1"):
    return Circuit("x", "B", phases, power_from_p(p_kw, cos_phi), phase)


def test_balanced_three_phase_has_no_neutral_current():
    i = phase_currents([circuit(3, 30, 0.8)], SRC)
    assert abs(i["N"]) == approx(0, abs=1e-9)
    assert abs(i["L1"]) == approx(abs(i["L2"]))
    assert abs(i["L1"]) == approx(abs(i["L3"]))


def test_single_phase_load_returns_through_the_neutral():
    i = phase_currents([circuit(1, 2.3, 1.0, "L2")], SRC)
    assert abs(i["N"]) == approx(10.0) and abs(i["L2"]) == approx(10.0) and abs(i["L1"]) == approx(0, abs=1e-9)


def test_inductive_current_lags_voltage_by_phi():
    i = phase_currents([circuit(1, 2.3, 0.8, "L1")], SRC)["L1"]
    assert degrees(phase(i)) == approx(-36.87, abs=0.01)       # acos(0.8)


def test_phasors_reproduce_the_power_totals():
    """Strongest check: S = sum(V * conj(I)) over the phases must equal the power triangle."""
    source, circuits, _ = load_preset(PRESETS_DIR / "data_center.json")
    i = phase_currents(circuits, source)
    s = sum(rect(source.v_phase, radians(a)) * i[ph].conjugate()
            for ph, a in PHASE_ANGLE.items()) / 1000
    total = total_power(circuits)
    assert s.real == approx(total.p_kw, rel=1e-6) and s.imag == approx(total.q_kvar, rel=1e-6)


def test_preset_ups_board_total():
    _, circuits, _ = load_preset(PRESETS_DIR / "data_center.json")
    assert len(circuits) == 28
    assert total_power(circuits, "UPS1").p_kw == approx(8 * 8.5 * 0.95 + 3 * 0.8 * 0.9)


def test_empty_installation_does_not_crash():
    assert total_power([]).cos_phi == 1.0


def test_single_phase_source_puts_everything_on_l1():
    src = Source(phases=1)
    i = phase_currents([circuit(1, 2.3, 1.0, "L3")], src)         # "L3" is ignored on a single-phase source
    assert abs(i["L1"]) == approx(10.0) and abs(i["L3"]) == approx(0, abs=1e-9)


def test_single_phase_source_rejects_three_phase_circuits():
    with raises(ValueError):
        phase_currents([circuit(3, 10, 0.9)], Source(phases=1))
