"""Paired synthetic information arms and independent ranking counterexamples."""

import csv
import sys
from collections import Counter
from itertools import product
from math import sqrt
from random import Random

SEED = 20261202
TRIALS = 2400
ARMS = ("time", "flagged", "hint", "random_tile")
PROFILES = {
    "TG0": (False, None, 0, 0),
    "TG1": (True, None, 0, 0),
    "TG2": (True, "flagged", 0, 0),
    "TG3": (True, "flagged", 0, 1),
    "TG4": (True, "flagged", 0.5, 1),
    "TG5": (True, "flagged", 0.5, 1),
    "TG6": (True, "hint", 0, 0),
    "TG7": (True, "flagged", 0, 0),
    "TG8": (True, "flagged", 0, 0),
    "TG9": (True, "time", 0, 0),
}


def cohort():
    """Generate truth, reviewer choices, legal evidence and response quantiles before treatment."""
    rng = Random(SEED)
    for n, population in product(range(4, 11), ("normal", "mixed", "majority")):
        electorate = n - 1
        threshold = (2 * electorate + 2) // 3
        quota = (n - 2) // 2
        coordinated = {"normal": 0, "mixed": 2, "majority": threshold}[population]
        for _ in range(TRIALS):
            reference = rng.randrange(1, n)
            labels = tuple(range(n))
            violation = {
                d for d in labels if rng.random() < (0.12 if population == "normal" else 0.18)
            }
            truth_leak = {d for d in violation if rng.random() < 0.42}
            obvious = {d for d in labels if d not in violation and rng.random() < 0.12}
            target = rng.choice(labels)  # The coalition does not know the reference.
            reports = {}
            for voter in range(1, n):
                if voter <= coordinated:
                    reports[voter] = (target,)
                    continue
                order = rng.sample(labels, n)
                noise = [(d, rng.random()) for d in order]
                cutoff = 0.04 + rng.random() * 0.13
                reports[voter] = tuple(
                    d for d, signal in noise if signal < (0.83 if d in violation else cutoff)
                )[:quota]
            flagged = {
                d for d in labels if sum(d in flags for flags in reports.values()) >= threshold
            }
            eligible_credit = Counter()
            for d in sorted(flagged):
                recipients = [v for v, vote in reports.items() if d in vote and v != d]
                for p in recipients:
                    eligible_credit[p] += 15 // len(recipients)

            # Vote status is exogenous to the information arms. A proxy leads only with real votes.
            valid = sum(rng.random() > 0.16 for _ in range(electorate))
            hits = sum(rng.random() < 0.46 for _ in range(valid))
            strongest_other = (valid - hits + 1) // 2
            escaped = valid > 0 and hits < strongest_other
            caught = hits > strongest_other
            latent_skill = rng.betavariate(3, 3)
            first_roll, retry_roll = rng.random(), rng.random()
            # Anonymous artwork access supplies evidence, not an oracle's truth labels.
            gallery = set(labels) - flagged - {0, reference}
            useful = len(gallery.intersection(obvious | truth_leak))
            first_probability = min(0.84, 0.10 + 0.40 * latent_skill + 0.13 * useful)
            extra_effect = (
                0.34 if (flagged - {0, reference}) & truth_leak else 0.04 if flagged else 0
            )
            one = rng.choice(sorted(flagged)) if flagged else None
            # Only supplied to the evaluator. A player receives an anonymous clue or no new data.
            random_effect = (
                0.29 if one in truth_leak and one != 0 else 0.03 if one is not None else 0
            )
            hint_effect = (0.08, 0.16, 0.25)[rng.randrange(3)]
            public_gap = rng.randint(-12, 12)
            # Private rival reward is unknown; bound is estimated from visible flagged count.
            estimated_rival_award = 3 * len(flagged)
            yield (
                n,
                population,
                reference in flagged,
                flagged,
                violation,
                gallery,
                valid,
                hits,
                escaped,
                caught,
                first_roll,
                retry_roll,
                first_probability,
                (extra_effect, hint_effect, random_effect),
                public_gap,
                estimated_rival_award,
                max(eligible_credit.values(), default=0),
                sum(eligible_credit.values()),
            )


def compare():
    """Output per-roster aggregate estimates with paired arm differences."""
    rates = Counter()
    for row in cohort():
        (
            n,
            population,
            void,
            flagged,
            truth,
            gallery,
            valid,
            hits,
            escaped,
            caught,
            first_roll,
            retry_roll,
            base,
            effects,
            gap,
            belief_other,
            actual_other,
            actual_pool,
        ) = row
        for name, (universal, arm, basic, full) in PROFILES.items():
            for t1, t2 in product((20, 25, 30), (5, 8, 10)):
                group = (n, population, name, t1, t2)
                rates[group, "attempts"] += 1
                rates[group, "detected"] += len(flagged & truth)
                rates[group, "truth"] += len(truth)
                rates[group, "false"] += len(flagged - truth)
                rates[group, "clean"] += n - len(truth)
                rates[group, "voids"] += void
                if void:
                    continue
                rates[group, "normal"] += 1
                rates[group, "new_labels"] += len(gallery)
                if escaped and not universal:
                    continue
                rates[group, "guesses"] += 1
                first_hit = first_roll < base * (0.70 + 0.01 * t1)
                rates[group, "first"] += first_hit
                rates[group, "wait_ms"] += t1 * (600 if first_hit else 1000)
                if first_hit or arm is None or (arm == "flagged" and not flagged):
                    continue
                rates[group, "stage2"] += 1
                rates[group, "wait_ms"] += t2 * 1000
                baseline_retry = 0.055 + 0.012 * t2
                extra = dict(zip(("flagged", "hint", "random_tile"), effects, strict=True))
                success = retry_roll < baseline_retry + extra.get(arm, 0)
                rates[group, "second_truthful"] += success
                # Standing and known rule allow a rank seeker to skip an uncertain attempt.
                spy_gain = 0 if name == "TG8" else 3 + (4 if caught else int(not escaped))
                extra_rival = max(0, int(actual_other * (full - basic)))
                public_bound = int(belief_other * (full - basic))
                if name == "TG5":
                    extra_rival = min(extra_rival, 2)
                    public_bound = min(public_bound, 2)
                # Isolate the game margin against a designated pursuer. We do not assume the
                # spy can identify the actual successful reviewers or their awards.
                decline = bool(full and public_bound > spy_gain and 0 <= gap < public_bound)
                rates[group, "second_rank_agent"] += success and not decline
                rates[group, "own_score_agent"] += success and spy_gain > 0
                rates[group, "oracle_would_skip"] += success and extra_rival > spy_gain
                rates[group, "uncapped_pool_proxy"] += (
                    int(actual_pool * (full - basic)) if success else 0
                )
                rates[group, "valid"] += valid
                rates[group, "hits"] += hits
        if void or first_roll < base or not flagged:
            continue
        # Paired potential outcomes on the identical failed, flagged trials. This is possible
        # in simulation, whereas human participants see only one randomized arm.
        time = retry_roll < 0.151
        for arm, effect in zip(ARMS, (0, *effects), strict=True):
            sec = retry_roll < 0.151 + effect
            group = (n, population, arm, 30, 8)
            rates[group, "paired_n"] += 1
            rates[group, "second"] += sec
            rates[group, "paired_diff"] += int(sec) - int(time)
            rates[group, "paired_diff_sq"] += (int(sec) - int(time)) ** 2
    rows = {}
    for (group, key), num in rates.items():
        rows.setdefault(group, {})[key] = num
    return rows


def best_response_grid():
    """Exhaust joint outcomes over plausible closing score offsets and payout multiplicity."""
    for spy_gain, per_target, count, future_swing in product(
        range(1, 9), range(1, 8), range(1, 5), (-4, 0, 4)
    ):
        rival_gain = per_target * count
        for lead in range(-12, 13):
            before = lead + future_swing
            after = before + spy_gain - rival_gain
            # Track a paid rival's position at a fixed remaining swing, not total match equilibrium.
            yield spy_gain, rival_gain, lead, future_swing, (before >= 0 and after < 0)


def first_stage_strategies():
    """Compare truthful-now versus intentional delay for different objectives.

    The ally-weighted utility uses a public upper-bound estimate, never an
    actual private reporter's identity. Rank includes a fixed future swing.
    """
    for objective, spy_now, spy_later, ally_bound, probability, gap in product(
        ("score", "rank", "kingmaker"),
        range(4, 10),
        range(1, 4),
        (0, 3, 8, 15),
        (0.2, 0.5, 0.8, 1.0),
        (-2, 0, 3),
    ):
        if objective == "score":
            early, late = spy_now, probability * spy_later
        elif objective == "rank":
            early = int(gap + spy_now > 0)
            late = probability * (gap + spy_later - ally_bound > 0) + (1 - probability) * (gap > 0)
        else:
            early, late = spy_now, probability * (spy_later + 2 * ally_bound)
        yield objective, late > early


def main():
    """Print deterministic CSV. Compare paired risk differences with descriptive standard errors."""
    report = compare()
    total = Counter()
    for (_n, population, name, _t1, _t2), metrics in report.items():
        if "paired_n" in metrics:
            for key, value in metrics.items():
                total[population, name, key] += value
    writer = csv.writer(sys.stdout)
    writer.writerow(
        ("table", "n", "population", "profile", "first_sec", "second_sec", "metric", "value")
    )
    for key in sorted(report):
        for metric, value in sorted(report[key].items()):
            writer.writerow(("cell", *key, metric, value))
    for population, arm in sorted({(pop, arm) for pop, arm, _ in total}):
        n = total[population, arm, "paired_n"]
        mean = total[population, arm, "paired_diff"] / n
        se = sqrt(max(0, total[population, arm, "paired_diff_sq"] / n - mean**2) / n)
        for metric, value in (
            ("n", n),
            ("rate", total[population, arm, "second"] / n),
            ("relative", mean),
            ("descriptive_se", se),
        ):
            writer.writerow(("paired", "all", population, arm, 30, 8, metric, value))
    rank_cases = list(best_response_grid())
    for metric, value in (
        ("states", len(rank_cases)),
        ("strict_rank_reversal", sum(r[-1] for r in rank_cases)),
        ("unsafe_with_strict_margin", sum(r[-1] and r[0] > r[1] for r in rank_cases)),
    ):
        writer.writerow(("rank_grid", "all", "oracle", "", "", "", metric, value))

    for objective in ("score", "rank", "kingmaker"):
        options = [delay for user, delay in first_stage_strategies() if user == objective]
        writer.writerow(("first_strategy", "all", objective, "", "", "", "scenarios", len(options)))
        writer.writerow(
            ("first_strategy", "all", objective, "", "", "", "delay_preferred", sum(options))
        )


if __name__ == "__main__":
    main()
