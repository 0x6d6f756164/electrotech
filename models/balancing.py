"""Équilibrage des phases : détermine sur quelle phase (L1, L2, L3) raccorder chaque circuit monophasé.

Intérêt : des charges monophasées mal réparties créent du courant dans le NEUTRE (somme vectorielle des trois
courants de phase) et chargent davantage un conducteur de phase par rapport aux autres.

Coût d'un jeu de trois courants de phase (en ampères, pour rester lisible) :
        coût = |I_neutre| + (courant de phase maximal - courant de phase minimal)
La recherche minimise   coût(installation entière) + somme des coût(tableau) sur les tableaux,
car chaque tableau possède son propre câble d'alimentation (et son neutre) ET la source alimente l'ensemble.
Les circuits triphasés sont équilibrés par nature et ne sont jamais déplacés.

Méthode : recherche locale (déplacer un circuit ou en permuter deux, jusqu'à ce qu'aucune amélioration ne soit
trouvée) à partir d'une initialisation gloutonne puis de 30 démarrages aléatoires. Rapide et déterministe,
sans garantir l'optimum mathématique absolu.
"""
import random
from cmath import rect
from dataclasses import dataclass, field, replace
from math import radians

from models.totals import PHASE_ANGLE, circuit_phasors, phase_currents

PHASES = list(PHASE_ANGLE)
# Calcule le facteur unitaire de déphasage pour chaque phase (0°, -120°, +120°).
ROTATION = {ph: rect(1, radians(a)) for ph, a in PHASE_ANGLE.items()}


def cost(totals):
    """Calcule le coût d'un jeu de courants de phase : courant de neutre + écart entre phases."""
    magnitudes = [abs(t) for t in totals.values()]
    return abs(sum(totals.values())) + max(magnitudes) - min(magnitudes)


def neutral_and_spread(totals):
    # Retourne le courant de neutre et l'écart entre phases pour un ensemble de phaseurs.
    magnitudes = [abs(t) for t in totals.values()]
    return abs(sum(totals.values())), max(magnitudes) - min(magnitudes)


def whole_stats(currents):
    """Extrait le courant de neutre et l'écart entre phases à partir des résultats de phase_currents()."""
    return neutral_and_spread({ph: currents[ph] for ph in PHASES})


def solve(fixed, items, per_board=True, restarts=30):
    """Recherche une affectation des circuits monophasés réduisant le déséquilibre global et par tableau.

    `fixed` contient les courants fixes (circuits triphasés) par tableau et par phase.
    `items` contient pour chaque circuit déplaçable (tableau, phaseur_sur_L1), ramené à L1 pour pouvoir
    le faire pivoter facilement vers n'importe quelle phase. Retourne les phases choisies et les bilans par tableau.
    """
    # Utilise une graine fixe pour obtenir exactement le même résultat à chaque exécution.
    rng = random.Random(0)
    by_board, whole = {}, {}
    choice = [None] * len(items)

    def reset():
        # Réinitialise les totaux par tableau et sur l'installation à partir des charges fixes.
        by_board.clear()
        by_board.update({board: dict(t) for board, t in fixed.items()})
        whole.clear()
        whole.update({ph: sum(t[ph] for t in by_board.values()) for ph in PHASES})

    def put(i, phase, sign=1):
        # Ajoute (sign=1) ou retire (sign=-1) la contribution du circuit i sur la phase choisie.
        board, base = items[i]
        by_board[board][phase] += sign * base * ROTATION[phase]
        whole[phase] += sign * base * ROTATION[phase]

    def total_cost():
        # Évalue le coût global de l'installation en y ajoutant celui de chaque tableau si demandé.
        return cost(whole) + (sum(cost(t) for t in by_board.values()) if per_board else 0)

    def greedy_start():
        # Place d'abord les plus gros circuits sur la phase qui minimise immédiatement le coût.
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
        # Tire une répartition initiale aléatoire des circuits monophasés sur les trois phases.
        reset()
        for i in range(len(items)):
            choice[i] = rng.choice(PHASES)
            put(i, choice[i])

    def improve():
        # Améliore la répartition courante par déplacements unitaires puis permutations de deux circuits.
        for _ in range(100):
            current, improved = total_cost(), False
            # Teste le déplacement de chaque circuit vers une autre phase.
            for i in range(len(items)):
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
            # Teste l'échange de phases entre deux circuits différents.
            for i in range(len(items)):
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

    # Lance la recherche depuis l'initialisation gloutonne puis depuis plusieurs tirages aléatoires et garde le meilleur score.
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
    new_phase: dict = field(default_factory=dict)     # Nouvelle phase proposée par indice de circuit monophasé
    moves: list = field(default_factory=list)         # Liste (index, nom, ancienne_phase, nouvelle_phase) des circuits déplacés
    boards: dict = field(default_factory=dict)        # Statistiques avant/après par tableau
    neutral_before: float = 0.0                       # Courant de neutre global avant équilibrage (A)
    neutral_after: float = 0.0                        # Courant de neutre global après équilibrage (A)
    spread_before: float = 0.0                        # Écart entre phases global avant équilibrage (A)
    spread_after: float = 0.0                         # Écart entre phases global après équilibrage (A)


def balance_phases(circuits, source, per_board=True):
    """Calcule une proposition d'équilibrage des phases sans modifier la liste des circuits d'origine."""
    result = Balance()
    # Aucun équilibrage n'est possible ou nécessaire sur une source monophasée ou sans circuit.
    if source.phases != 3 or not circuits:
        return result

    fixed = {c.board: {ph: 0j for ph in PHASES} for c in circuits}
    before = {c.board: {ph: 0j for ph in PHASES} for c in circuits}
    movable, items = [], []

    # Cumule les courants initiaux par tableau, isole les charges fixes et prépare les circuits monophasés.
    for index, c in enumerate(circuits):
        phasors = circuit_phasors(c, source)
        for ph, value in phasors.items():
            before[c.board][ph] += value
            if c.phases == 3:
                fixed[c.board][ph] += value
        if c.phases == 1:
            (ph, value), = phasors.items()
            movable.append(index)
            items.append((c.board, value / ROTATION[ph]))

    choice, after = solve(fixed, items, per_board)
    for index, phase in zip(movable, choice):
        result.new_phase[index] = phase
    for board in before:
        result.boards[board] = BoardStats(*neutral_and_spread(before[board]), *neutral_and_spread(after[board]))

    # Recense les circuits qui changent de phase et compare les indicateurs globaux avant et après équilibrage.
    result.moves = [(i, circuits[i].name, circuits[i].phase, p) for i, p in result.new_phase.items() if circuits[i].phase != p]
    balanced = [replace(c, phase=result.new_phase.get(i, c.phase)) for i, c in enumerate(circuits)]
    result.neutral_before, result.spread_before = whole_stats(phase_currents(circuits, source))
    result.neutral_after, result.spread_after = whole_stats(phase_currents(balanced, source))
    return result


def apply_balance(circuits, balance):
    """Applique les phases retenues dans `balance` directement sur les circuits."""
    for index, phase in balance.new_phase.items():
        circuits[index].phase = phase