"""Deterministic paper analysis for the S0 rules and isolated scoring alternatives."""

import csv
import sys
from collections import defaultdict
from fractions import Fraction
from itertools import product

from pretend2paint.core.part_b import ScoreRules
from pretend2paint.core.part_b.v53 import score_ballots

RULES = ScoreRules()


def weighted_roles(players: int, rounds: int) -> tuple[Fraction, Fraction, Fraction]:
    """Compute mean distinct spies, per-player no-spy probability and repeat probability."""
    states = {(0,) * players: Fraction(1)}
    for _ in range(rounds):
        following = defaultdict(Fraction)
        for counts, probability in states.items():
            weight = sum(Fraction(1, (count + 1) ** 2) for count in counts)
            for count in set(counts):
                updated = list(counts)
                updated[updated.index(count)] += 1
                key = tuple(sorted(updated))
                following[key] += probability * counts.count(count) / ((count + 1) ** 2 * weight)
        states = following
    assert sum(states.values()) == 1
    none = sum(p * c.count(0) / players for c, p in states.items())
    repeat = sum(p for c, p in states.items() if c[-1] >= 2)
    return players * (1 - none), none, repeat


def emit() -> None:
    """Print deterministic role and scoring results with explicit model assumptions."""
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        (
            "players",
            "valid_rounds",
            "assignment",
            "expected_distinct",
            "p_player_never_spy",
            "p_any_repeat",
        )
    )
    for players, rounds in product(range(4, 11), (2, 5, 10)):
        uniform_none = Fraction(players - 1, players) ** rounds
        no_repeat = Fraction(1)
        for i in range(min(players + 1, rounds)):
            no_repeat *= Fraction(players - i, players)
        for method, values in (
            ("uniform", (players * (1 - uniform_none), uniform_none, 1 - no_repeat)),
            ("weighted", weighted_roles(players, rounds)),
            (
                "shuffled_bag",
                (
                    min(players, rounds),
                    Fraction(max(0, players - rounds), players),
                    int(rounds > players),
                ),
            ),
        ):
            writer.writerow((players, rounds, method, *(f"{float(v):.6f}" for v in values)))
    writer.writerow(())
    writer.writerow(
        ("players", "caught_guess", "system", "each_correct_civilian", "civilian_total", "spy")
    )
    for players, correct in product(range(4, 11), (True, False)):
        roster = tuple(str(i) for i in range(players))
        unanimous = {p: "0" for p in roster[1:]}
        scores = score_ballots(roster, "0", "1", unanimous, correct, RULES)
        # Compare the three isolated paper-score shapes on the same caught outcome.
        team = 0 if correct else 2
        for system, civilian in (
            ("S0_G0", scores["1"]),
            ("S1_individual", 5),
            ("S1_team", team),
            ("S1_hybrid", 4 + team),
        ):
            writer.writerow(
                (
                    players,
                    "correct" if correct else "miss",
                    system,
                    civilian,
                    (players - 1) * civilian,
                    scores["0"],
                )
            )


if __name__ == "__main__":
    emit()
