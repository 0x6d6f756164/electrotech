"""Phase balancing: decide which phase (L1, L2, L3) each single-phase circuit should be wired to.

Why it matters: single-phase loads on an uneven split make the NEUTRAL carry current (the phasor sum of the three
phase currents) and make one phase conductor carry more than the others.

Cost of a set of three phase currents (in amperes, so it is easy to read):
        cost = |I_neutral| + (largest phase current - smallest phase current)
The search minimises   cost(whole installation) + sum of cost(board) over the boards,
because each board has its own feeder cable (its own neutral) AND the source feeds the whole installation.
Three-phase circuits are balanced by nature: they never move.

Method: local search (try moving one circuit, or swapping two, until nothing improves) from a greedy start and from
30 random starts. Fast and deterministic; it does not PROVE the optimum, but
tests/test_balancing.py compares it with the exact optimum on small cases.
"""
import random
from cmath import rect
from dataclasses import dataclass, field, replace
from math import radians

from engine.totals import PHASE_ANGLE, circuit_phasors, phase_currents

PHASES = list(PHASE_ANGLE)
ROTATION = {ph: rect(1, radians(a)) for ph, a in PHASE_ANGLE.items()}       # phase voltage direction of L1, L2, L3


def cost(totals):
    """totals = {phase: complex current}. Neutral current + spread between the phase currents."""
    magnitudes = [abs(t) for t in totals.values()]
    return abs(sum(totals.values())) + max(magnitudes) - min(magnitudes)


def neutral_and_spread(totals):
    magnitudes = [abs(t) for t in totals.values()]
    return abs(sum(totals.values())), max(magnitudes) - min(magnitudes)


def whole_stats(currents):
    """neutral and spread of a phase_currents() result (only the three phase entries count, not the "N" one)."""
    return neutral_and_spread({ph: currents[ph] for ph in PHASES})


def solve(fixed, items, per_board=True, restarts=30):
    """fixed = {board: {phase: complex}} already present (three-phase circuits).
    items = for each movable circuit, (board, base) where base is its current phasor IF it were on L1
    (it is rotated by 120 degrees on L2 / L3).  Returns the chosen phases and the resulting totals per board.

    Local search can get stuck, so it is run from the greedy start AND from `restarts` random starts
    (fixed seed: the answer is the same every time); the best result is kept."""
    rng = random.Random(0)
    by_board, whole = {}, {}
    choice = [None] * len(items)

    def reset():
        by_board.clear()
        by_board.update({board: dict(t) for board, t in fixed.items()})
        whole.clear()
        whole.update({ph: sum(t[ph] for t in by_board.values()) for ph in PHASES})

    def put(i, phase, sign=1):
        board, base = items[i]
        by_board[board][phase] += sign * base * ROTATION[phase]
        whole[phase] += sign * base * ROTATION[phase]

    def total_cost():
        return cost(whole) + (sum(cost(t) for t in by_board.values()) if per_board else 0)

    def greedy_start():                                                               # biggest circuits first
        reset()
        for i in sorted(range(len(items)), key=lambda i: -abs(items[i][1])):
            best = None
            for ph in PHASES:
                put(i, ph)
                c = total_cost()
                put(i, ph, -1)
                if best is None or c < best[0]:
                    best = (c, ph)
            choice[i] = best[1]
            put(i, best[1])

    def random_start():
        reset()
        for i in range(len(items)):
            choice[i] = rng.choice(PHASES)
            put(i, choice[i])

    def improve():                                                                    # local search
        for _ in range(100):
            current, improved = total_cost(), False
            for i in range(len(items)):                                               # try moving one circuit
                for ph in PHASES:
                    if ph == choice[i]:
                        continue
                    old = choice[i]
                    put(i, old, -1)
                    put(i, ph)
                    if total_cost() < current - 1e-9:
                        choice[i], current, improved = ph, total_cost(), True
                    else:
                        put(i, ph, -1)
                        put(i, old)
            for i in range(len(items)):                                               # try swapping two circuits
                for j in range(i + 1, len(items)):
                    a, b = choice[i], choice[j]
                    if a == b:
                        continue
                    put(i, a, -1); put(j, b, -1); put(i, b); put(j, a)
                    if total_cost() < current - 1e-9:
                        choice[i], choice[j], current, improved = b, a, total_cost(), True
                    else:
                        put(i, b, -1); put(j, a, -1); put(i, a); put(j, b)
            if not improved:
                return

    best = None
    for start in [greedy_start] + [random_start] * restarts:
        start()
        improve()
        if best is None or total_cost() < best[0] - 1e-9:
            best = (total_cost(), list(choice), {board: dict(t) for board, t in by_board.items()})
    return best[1], best[2]


@dataclass
class BoardStats:
    neutral_before: float
    spread_before: float
    neutral_after: float
    spread_after: float


@dataclass
class Balance:
    new_phase: dict = field(default_factory=dict)     # circuit index -> phase, for every single-phase circuit
    moves: list = field(default_factory=list)         # (index, name, old phase, new phase) of the circuits that change
    boards: dict = field(default_factory=dict)        # board name -> BoardStats
    neutral_before: float = 0.0                       # whole installation
    neutral_after: float = 0.0
    spread_before: float = 0.0
    spread_after: float = 0.0


def balance_phases(circuits, source, per_board=True):
    """Propose a phase for every single-phase circuit. Does NOT modify the circuits (see apply_balance).
    per_board=False ignores the boards and only balances the whole installation."""
    result = Balance()
    if source.phases != 3 or not circuits:
        return result                                  # a single-phase source has nothing to balance

    fixed = {c.board: {ph: 0j for ph in PHASES} for c in circuits}
    before = {c.board: {ph: 0j for ph in PHASES} for c in circuits}
    movable, items = [], []
    for index, c in enumerate(circuits):
        phasors = circuit_phasors(c, source)
        for ph, value in phasors.items():
            before[c.board][ph] += value
            if c.phases == 3:
                fixed[c.board][ph] += value
        if c.phases == 1:
            (ph, value), = phasors.items()
            movable.append(index)
            items.append((c.board, value / ROTATION[ph]))          # the same current as if the circuit were on L1

    choice, after = solve(fixed, items, per_board)
    for index, phase in zip(movable, choice):
        result.new_phase[index] = phase
    for board in before:
        result.boards[board] = BoardStats(*neutral_and_spread(before[board]), *neutral_and_spread(after[board]))

    result.moves = [(i, circuits[i].name, circuits[i].phase, p) for i, p in result.new_phase.items() if circuits[i].phase != p]
    balanced = [replace(c, phase=result.new_phase.get(i, c.phase)) for i, c in enumerate(circuits)]
    result.neutral_before, result.spread_before = whole_stats(phase_currents(circuits, source))
    result.neutral_after, result.spread_after = whole_stats(phase_currents(balanced, source))
    return result


def apply_balance(circuits, balance):
    """Write the proposed phases into the circuits."""
    for index, phase in balance.new_phase.items():
        circuits[index].phase = phase
