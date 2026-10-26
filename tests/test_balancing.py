import copy
import random
from itertools import product
from pytest import approx
from engine.balancing import PHASES, apply_balance, balance_phases, cost
from engine.installation import PRESETS_DIR, Circuit, Source, load_preset
from engine.loads import power_from_p, power_from_s
from engine.totals import phase_currents

SRC = Source()


def whole_cost(circuits, source=SRC):
    c = phase_currents(circuits, source)
    return cost({ph: c[ph] for ph in PHASES})


def single(name, s_kva, phase="L1", cos=0.9, board="B"):
    return Circuit(name, board, 1, power_from_s(s_kva, cos), phase=phase)


def test_six_equal_loads_all_on_l1_end_up_two_per_phase_with_no_neutral():
    circuits = [single(f"c{i}", 2.3) for i in range(6)]
    b = balance_phases(circuits, SRC)
    apply_balance(circuits, b)
    assert sorted(c.phase for c in circuits) == ["L1", "L1", "L2", "L2", "L3", "L3"]
    assert b.neutral_before > 40 and b.neutral_after == approx(0, abs=1e-6) and b.spread_after == approx(0, abs=1e-6)


def test_the_proposal_does_not_modify_the_circuits_until_applied():
    circuits = [single(f"c{i}", 2.3) for i in range(6)]
    b = balance_phases(circuits, SRC)
    assert all(c.phase == "L1" for c in circuits) and len(b.moves) == 4
    apply_balance(circuits, b)
    assert any(c.phase != "L1" for c in circuits)


def test_three_phase_circuits_never_move_and_an_already_balanced_installation_has_no_moves():
    circuits = [Circuit("m", "B", 3, power_from_p(30, 0.8))]
    b = balance_phases(circuits, SRC)
    assert b.moves == [] and b.new_phase == {} and b.neutral_after == approx(0, abs=1e-9)


def test_single_phase_source_and_empty_installation_have_nothing_to_balance():
    assert balance_phases([single("a", 2)], Source(phases=1)).moves == []
    assert balance_phases([], SRC).moves == []


def test_data_center_neutral_is_cut_by_at_least_70_percent_and_never_made_worse():
    source, circuits, _ = load_preset(PRESETS_DIR / "data_center.json")
    b = balance_phases(circuits, source)
    assert b.neutral_before == approx(82.0, abs=0.5)
    assert b.neutral_after < 0.3 * b.neutral_before and b.spread_after < 0.3 * b.spread_before
    for stats in b.boards.values():
        assert stats.neutral_after <= stats.neutral_before + 1e-6
    # the numbers in the report really are what you get after applying it
    apply_balance(circuits, b)
    assert abs(phase_currents(circuits, source)["N"]) == approx(b.neutral_after)


def test_heuristic_finds_the_exact_optimum_on_small_random_cases():
    for seed in range(15):
        rng = random.Random(seed)
        n = rng.randint(4, 7)
        circuits = [single(f"c{i}", rng.choice([0.2, 0.8, 2, 3.3, 5, 8.5]) * rng.uniform(0.8, 1.2), cos=rng.uniform(0.75, 1.0)) for i in range(n)]
        b = balance_phases(circuits, SRC)
        trial = copy.deepcopy(circuits)
        apply_balance(trial, b)
        best = min(whole_cost([Circuit(c.name, c.board, 1, c.power, phase=ph) for c, ph in zip(circuits, combo)])
                   for combo in product(PHASES, repeat=n))
        assert whole_cost(trial) == approx(best, abs=1e-6), seed


def test_result_is_the_same_every_run():
    _, circuits, _ = load_preset(PRESETS_DIR / "data_center.json")
    first = balance_phases(circuits, SRC).new_phase
    assert balance_phases(circuits, SRC).new_phase == first
