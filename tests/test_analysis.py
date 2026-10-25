from pytest import approx, raises
from engine.analysis import analyze
from engine.installation import PRESETS_DIR, Circuit, Source, load_preset
from engine.loads import power_from_p


def test_full_study_of_the_data_center_preset():
    source, circuits, _ = load_preset(PRESETS_DIR / "data_center.json")
    a = analyze(source, circuits, target_cos=0.95)
    assert len(a.rows) == 28 and all(r.sizing is not None for r in a.rows)
    assert set(a.totals) == {"CLIM", "UPS1", "UPS2", "ALL"}
    assert a.compensation.after.cos_phi >= 0.95
    assert abs(a.currents_after["L1"]) < abs(a.currents_before["L1"])


def test_oversized_circuit_is_reported_in_its_row_not_a_crash():
    huge = Circuit("huge", "B", 3, power_from_p(2000, 0.9))
    a = analyze(Source(), [huge])
    assert a.rows[0].sizing is None and "breaker" in a.rows[0].error


def test_invalid_installation_is_rejected_before_computing():
    with raises(ValueError):
        analyze(Source(phases=1), [Circuit("m", "B", 3, power_from_p(10, 0.9))])


def test_empty_installation():
    a = analyze(Source(), [])
    assert a.rows == [] and a.compensation.qc_installed_kvar == 0
