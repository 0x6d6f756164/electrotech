from math import acos, sqrt, tan
from pytest import approx, raises
from engine.analysis import analyze
from engine.billing import (DAYS_PER_MONTH, SEASONS, Tariff, TariffRow, Transformer, bill, compute_billing, hourly_load,
                            load_tariff, load_transformer, resolve_transformer)
from engine.installation import PRESETS_DIR, Circuit, Source, load_preset
from engine.loads import power_from_p


def flat_tariff(price=1.0, premium=10.0, subscribed=20.0, vat=20.0, threshold=0.8, reactive_price=0.5):
    """One slot covering the whole day: easy to check by hand."""
    return Tariff("test", False, vat, premium, 0.0, subscribed, threshold, reactive_price, (TariffRow("tout", "toutes", 0, 24, price),))


TRANSFORMER = Transformer(s_kva=100, p0_w=200, pcc_w=1000, provisional=False)


def circuit(p_kw=10, cos=1.0, hours=720, profile="24h", lf=1.0):
    return Circuit("c", "B", 3, power_from_p(p_kw, cos), hours_per_month=hours, profile=profile, load_factor=lf)


def test_monthly_energy_equals_power_times_hours_whatever_the_profile():
    for profile, hours in (("24h", 720), ("jour", 250), ("commerce", 300), ("nuit", 200)):
        p, _ = hourly_load([circuit(10, hours=hours, profile=profile, lf=0.5)])
        assert sum(p) * DAYS_PER_MONTH == approx(10 * 0.5 * hours)


def test_load_factor_scales_the_energy_and_zero_hours_means_no_load():
    assert sum(hourly_load([circuit(lf=0.5)])[0]) == approx(0.5 * sum(hourly_load([circuit()])[0]))
    assert hourly_load([circuit(hours=0)]) == ([0.0] * 24, [0.0] * 24)


def test_impossible_running_hours_are_refused_with_the_circuit_name():
    with raises(ValueError) as e:
        hourly_load([circuit(hours=800, profile="jour")])             # 10 h/day x 30.4 days = 304 h at most
    assert "c" in str(e.value) and "304" in str(e.value)


def test_bill_by_hand_flat_tariff():
    load = hourly_load([circuit(10, hours=720)])                       # 10 kW, 720 h -> 7200 kWh
    b = bill(load, flat_tariff(), TRANSFORMER, "hiver")
    s_kva = 10 * 720 / 24 / DAYS_PER_MONTH                             # average power in every hour
    loss_kwh = (200 + 1000 * (s_kva / 100) ** 2) / 1000 * 24 * DAYS_PER_MONTH
    assert b.kwh_load["tout"] == approx(7200) and b.kwh_loss["tout"] == approx(loss_kwh)
    assert b.fixed_dh == approx(10.0 * 20) and b.subscribed_kw == 20
    assert b.total_ht == approx(7200 + loss_kwh + 200) and b.vat == approx(b.total_ht * 0.2) and b.total_ttc == approx(b.total_ht * 1.2)


def test_time_slots_get_their_own_prices():
    cheap_night = Tariff("t", False, 0.0, 0.0, 0.0, 0.0, 0.8, 0.0, (TariffRow("creuses", "toutes", 22, 6, 0.5), TariffRow("jour", "toutes", 6, 22, 1.0)))
    day = bill(hourly_load([circuit(hours=250, profile="jour")]), cheap_night, TRANSFORMER, "hiver")
    night = bill(hourly_load([circuit(hours=200, profile="nuit")]), cheap_night, TRANSFORMER, "hiver")
    assert day.kwh_load["creuses"] == 0 and day.dh_load["jour"] == approx(2500)
    assert night.dh_load["creuses"] == approx(0.5 * 2000 * (7 / 8)) and night.dh_load["jour"] == approx(0.5 * 0 + 1.0 * 0 + 2000 * (1 / 8) * 1.0)


def test_reactive_energy_is_charged_only_above_the_threshold():
    load = hourly_load([circuit(100, cos=0.8, hours=720)])             # cos 0.8 -> exactly at a 0.8 threshold
    assert bill(load, flat_tariff(threshold=0.8), TRANSFORMER, "hiver").excess_kvarh == approx(0, abs=1e-6)
    b = bill(load, flat_tariff(threshold=0.9), TRANSFORMER, "hiver")
    energy, q_energy = 100 * 720, 75 * 720
    assert b.inductive_kvarh == approx(q_energy) and b.excess_kvarh == approx(q_energy - tan(acos(0.9)) * energy)
    assert b.reactive_dh == approx(b.excess_kvarh * 0.5)


def test_compensation_removes_the_reactive_charge_and_reduces_transformer_losses():
    load = hourly_load([circuit(100, cos=0.8, hours=720)])
    tariff = flat_tariff(threshold=0.9)
    before, after = bill(load, tariff, TRANSFORMER, "hiver"), bill(load, tariff, TRANSFORMER, "hiver", qc_kvar=45)
    assert before.reactive_dh > 0 and after.reactive_dh == approx(0, abs=1e-6)
    assert sum(after.kwh_loss.values()) < sum(before.kwh_loss.values()) and after.total_ttc < before.total_ttc
    assert after.cos_phi > before.cos_phi


def test_a_bank_too_big_for_the_idle_hours_does_not_create_reactive_charges_but_costs_losses():
    load = hourly_load([circuit(100, cos=0.8, hours=240, profile="jour")])    # only runs 10 h a day
    tariff = flat_tariff(threshold=0.9)
    oversized = bill(load, tariff, TRANSFORMER, "hiver", qc_kvar=75)
    assert oversized.inductive_kvarh == approx(0, abs=1e-6)                   # leading energy is not counted as inductive
    assert sum(oversized.kwh_loss.values()) > sum(bill(load, tariff, TRANSFORMER, "hiver", qc_kvar=40).kwh_loss.values())


def test_transformer_is_estimated_when_unknown_and_used_as_given_otherwise():
    load = hourly_load([circuit(100, cos=0.8, hours=720)])                    # peak S about 123 kVA
    assert resolve_transformer(Transformer(), load) == (160, 400.0, 1920.0)
    assert resolve_transformer(Transformer(s_kva=250, p0_w=500, pcc_w=3000), load) == (250, 500, 3000)


def test_default_tariff_files_cover_every_hour_of_both_seasons_and_are_flagged_provisional():
    t = load_tariff()
    assert t.provisional and load_transformer().provisional
    for season in SEASONS:
        assert len(t.hourly(season)) == 24


def test_a_tariff_with_a_gap_or_an_overlap_is_refused():
    gap = Tariff("g", False, 0, 0, 0, 0, 0.8, 0, (TariffRow("a", "toutes", 0, 12, 1.0),))
    overlap = Tariff("o", False, 0, 0, 0, 0, 0.8, 0, (TariffRow("a", "toutes", 0, 24, 1.0), TariffRow("b", "toutes", 5, 6, 1.0)))
    for bad in (gap, overlap):
        with raises(ValueError):
            bad.hourly("hiver")


def test_data_center_study_includes_a_bill_and_a_billing_problem_never_blocks_the_sizing():
    source, circuits, _ = load_preset(PRESETS_DIR / "data_center.json")
    a = analyze(source, circuits)
    assert a.billing is not None and a.billing_error == "" and a.billing.annual_ttc("before") > 0
    assert a.billing.saving_year_ttc >= 0
    circuits[0].hours_per_month, circuits[0].profile = 800, "jour"           # impossible
    b = analyze(source, circuits)
    assert b.billing is None and "impossible" in b.billing_error and len(b.rows) == 28
