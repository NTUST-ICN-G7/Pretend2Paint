"""Fixed-seed strategy simulation. Run with uv run python tests/core/simulate_moderation_revision_two.py."""

import argparse
import csv
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from itertools import product
from math import comb
from random import Random

from pretend2paint.core.part_b import ModerationLedger, RoundProgress, ScoreRules
from pretend2paint.core.part_b.v53 import (
    BallotResult,
    CommittedState,
    RoundStatus,
    guess_required,
    resolve_ballots,
    settle_round,
)
from pretend2paint.core.part_b.v53.moderation_revision import (
    ReviewerPolicy,
    ReviewSettings,
    begin_review,
    resolve_review,
    review_galleries,
)
from pretend2paint.core.part_b.v53.revision_two.adaptation import (
    BudgetMode,
    Mark,
    QuotaPolicy,
    ReputationPolicy,
    reputation,
)
from pretend2paint.core.part_b.v53.revision_two.economy import (
    EconomyPolicy,
    EliminationReward,
    ReportReward,
)
from pretend2paint.core.part_b.v53.revision_two.review import ReviewPolicy, resolve
from pretend2paint.core.part_b.v53.revision_two.scoring import CivilianScore, GameScorePolicy
from pretend2paint.core.part_b.v53.revision_two.settlement import (
    ReferencePolicy,
    SettlementPolicy,
    Snapshot,
    begin,
    commit,
)

SEED = 20261130
RULES = ScoreRules()


class Agent(StrEnum):
    """Behavior switches. The decision functions receive only role-appropriate observations."""

    HONEST = "honest"
    CONSERVATIVE = "conservative"
    EAGER = "eager"
    LOW_SKILL = "low_skill"
    POINTS = "points"
    REPUTATION = "reputation"
    QUOTA = "quota"
    RANK = "rank"
    WRITER = "writer"
    ABSTAIN = "abstain"
    FALSE_REPORT = "false_report"
    COALITION = "coalition"
    SACRIFICE = "sacrifice"
    MAJORITY = "majority"


@dataclass(frozen=True)
class Profile:
    """Independent feature switches and the preserved Revision 1 baselines."""

    name: str
    review: ReviewPolicy = ReviewPolicy()
    settle: SettlementPolicy = SettlementPolicy(reputation_enabled=False)
    legacy: ReviewerPolicy | None = None


@dataclass(frozen=True)
class Observation:
    """What one reviewer could know when looking at a single anonymous tile."""

    signal: float
    electorate: int
    threshold: int
    own_drawing: bool
    own_score: int
    leader_score: int
    own_reputation: float
    common_target: bool


def best_response(agent: Agent, o: Observation, policy: Profile) -> Mark:
    """Compare reporting, suspicion and inaction using subjective agreement probabilities."""
    if agent in (Agent.COALITION, Agent.MAJORITY, Agent.SACRIFICE) and o.common_target:
        return Mark.REPORT
    if agent is Agent.FALSE_REPORT:
        return Mark.REPORT if o.signal < 0.3 else Mark.CLEAR
    cutoffs = {Agent.CONSERVATIVE: 0.82, Agent.EAGER: 0.58, Agent.LOW_SKILL: 0.68}
    if agent not in (Agent.POINTS, Agent.REPUTATION, Agent.QUOTA, Agent.RANK):
        if o.signal >= cutoffs.get(agent, 0.71):
            return Mark.REPORT
        return Mark.SUSPECT if policy.review.allow_suspicion and o.signal >= 0.48 else Mark.CLEAR

    others = o.electorate - 1
    chance = 0.1 + 0.7 * o.signal
    mass = [comb(others, k) * chance**k * (1 - chance) ** (others - k) for k in range(others + 1)]
    confirm_with = sum(mass[o.threshold - 1 :])
    confirm_without = sum(mass[o.threshold :])
    economy = policy.settle.economy
    report_payoff = (
        economy.fixed
        if economy.report in (ReportReward.R1, ReportReward.R2)
        else economy.pool / o.threshold
        if economy.report is ReportReward.R3
        else 15 / o.threshold
        if economy.report is ReportReward.R5
        else 7 / o.threshold
        if economy.report in (ReportReward.R4, ReportReward.R6)
        else 0
    )
    if agent is Agent.RANK and economy.elimination is not EliminationReward.E0:
        report_payoff += min(12, max(0, o.leader_score - o.own_score) / 2)
    values_reputation = agent in (Agent.REPUTATION, Agent.QUOTA)
    reputation_value = (
        (3 + int(agent is Agent.QUOTA and policy.review.quota.adaptive))
        if values_reputation and policy.settle.reputation_enabled
        else 0
    )
    if o.own_drawing:
        report_payoff = -15
        reputation_value = 0
    # Rationing reflects a reservation cost for keeping a slot for a later tile.
    report_utility = (
        confirm_with * report_payoff
        + reputation_value * (confirm_without - o.own_reputation)
        + 2 * (o.signal - 0.68)
    )
    suspect_utility = (
        reputation_value * policy.review.reputation.suspicion_weight * confirm_without - 0.15
        if policy.review.allow_suspicion
        else -1
    )
    if report_utility > max(0, suspect_utility):
        return Mark.REPORT
    return Mark.SUSPECT if suspect_utility > 0 else Mark.CLEAR


def profiles() -> tuple[Profile, ...]:
    """One-factor baselines plus representative interactions."""
    rep = SettlementPolicy()
    base_review = ReviewPolicy()
    adaptive = QuotaPolicy(adaptive=True)
    return (
        *(Profile(p.name, legacy=p) for p in ReviewerPolicy),
        Profile("S", replace(base_review, allow_suspicion=True)),
        Profile("R", settle=rep),
        *(
            Profile(
                f"RS-w{w}",
                ReviewPolicy(
                    reputation=ReputationPolicy(suspicion_weight=w),
                    allow_suspicion=True,
                ),
                rep,
            )
            for w in (0.1, 0.25, 0.5)
        ),
        Profile("Q", replace(base_review, quota=adaptive), rep),
        Profile(
            "B-floating", replace(base_review, quota=replace(adaptive, mode=BudgetMode.FLOATING))
        ),
        Profile(
            "RQSB-history",
            ReviewPolicy(
                quota=replace(adaptive, mode=BudgetMode.HISTORY),
                allow_suspicion=True,
                batch_size=2,
            ),
            rep,
        ),
        *(
            Profile(
                r.name,
                settle=replace(rep, reputation_enabled=False, economy=EconomyPolicy(report=r)),
            )
            for r in ReportReward
            if r is not ReportReward.R0
        ),
        *(
            Profile(
                e.name,
                settle=replace(rep, reputation_enabled=False, economy=EconomyPolicy(elimination=e)),
            )
            for e in EliminationReward
            if e is not EliminationReward.E0
        ),
        *(
            Profile(g.name, settle=replace(rep, reputation_enabled=False, score=GameScorePolicy(g)))
            for g in CivilianScore
            if g is not CivilianScore.G0
        ),
        Profile(
            "G1-valid",
            settle=replace(
                rep,
                reputation_enabled=False,
                score=GameScorePolicy(CivilianScore.G1, use_valid_ballots=True),
            ),
        ),
        Profile(
            "G5-spy",
            settle=replace(
                rep,
                reputation_enabled=False,
                score=GameScorePolicy(CivilianScore.G5, deception_max=3, comeback_max=2),
            ),
        ),
        Profile(
            "R5-full-void",
            settle=replace(
                rep, economy=EconomyPolicy(report=ReportReward.R5), reference=ReferencePolicy.FULL
            ),
        ),
        Profile(
            "bundle",
            ReviewPolicy(
                quota=replace(adaptive, mode=BudgetMode.HISTORY),
                allow_suspicion=True,
                batch_size=2,
            ),
            SettlementPolicy(
                EconomyPolicy(ReportReward.R6, EliminationReward.E4),
                GameScorePolicy(CivilianScore.G4),
                ReferencePolicy.LIMITED,
            ),
        ),
    )


def cast_ballots(
    roster: Sequence[str], spy: str, safe: str, agents: Mapping[str, Agent], rng: Random
) -> dict[str, str | None]:
    """Generate ballots via noisy per-player evidence. The referee supplies legal targets only."""
    ballots = {}
    for p in roster:
        if p == spy:
            continue
        candidates = {
            t: rng.random() + (0.32 if t == spy else 0) for t in roster if t not in (p, safe)
        }
        if agents[p] in (Agent.ABSTAIN, Agent.SACRIFICE) or rng.random() < 0.12:
            ballots[p] = None
        else:
            ballots[p] = max(candidates, key=candidates.__getitem__)
    return ballots


def match(profile: Profile, n: int, goal: int, trial: int, population: str) -> Counter[str]:
    """Simulate one match with paired exogenous seeds and a finite attempt budget."""
    initial = tuple(f"p{i}" for i in range(n))
    if population == "honest":
        types = (Agent.HONEST, Agent.CONSERVATIVE, Agent.EAGER, Agent.LOW_SKILL)
    elif population == "majority":
        types = (Agent.MAJORITY,) * ((2 * (n - 1) + 2) // 3 + 1) + (Agent.HONEST,) * n
    else:
        rotating = tuple(Agent)
        types = rotating[trial % len(rotating) :] + rotating[: trial % len(rotating)]
        types = tuple(
            Agent.COALITION if behavior is Agent.MAJORITY else behavior for behavior in types
        )
    agents = dict(zip(initial, (types[i % len(types)] for i in range(n)), strict=True))
    state = Snapshot(
        CommittedState(
            "sim", RoundProgress(goal), dict.fromkeys(initial, 0), {}, ModerationLedger()
        )
    )
    stats: Counter[str] = Counter(matches=1, goal=goal)
    roster = initial
    incentive_points: Counter[str] = Counter()
    for index in range(3 * goal):
        if len(roster) < 4 or state.game.progress.completed_rounds == goal:
            break
        rng = Random(SEED + 10_000 * trial + 250 * n + index)
        state = state.begin_attempt()
        weights = [1 / (1 + state.game.spy_history.get(p, 0)) ** 2 for p in roster]
        spy = rng.choices(roster, weights=weights)[0]
        civilians = tuple(p for p in roster if p != spy)
        safe = rng.choice(civilians)
        shuffled = rng.sample(roster, len(roster))
        authors = {f"d{i}": p for i, p in enumerate(shuffled)}
        reference = next(d for d, p in authors.items() if p == safe)
        blind = rng.choice(tuple(authors))
        # Deliberately written drawings are independent of the voting workflow.
        truth = {
            d
            for d, p in authors.items()
            if rng.random() < (0.6 if agents[p] in (Agent.WRITER, Agent.SACRIFICE) else 0.1)
        }
        signals = {
            p: {
                d: min(
                    1.0,
                    rng.random() * 0.72
                    + ((0.21 if agents[p] is Agent.LOW_SKILL else 0.45) if d in truth else 0),
                )
                for d in authors
            }
            for p in civilians
        }
        useful = {
            d
            for d, p in authors.items()
            if p not in {spy, safe} and d not in truth and rng.random() < 0.65
        }
        old_rep = {
            p: reputation(state.history.get(p, ()), profile.review.reputation) for p in civilians
        }
        ballots = cast_ballots(roster, spy, safe, agents, rng)
        guess_roll = rng.random()
        plan_rng = Random(rng.getrandbits(64))
        if profile.legacy is None:
            attempt = begin(
                state=state,
                players=roster,
                spy=spy,
                authors=authors,
                rng=plan_rng,
                review_policy=profile.review,
                now_ms=0,
            )
            session = attempt.review.clock
            quotas = attempt.review.quotas
        else:
            session = begin_review(
                state=state.game,
                players=roster,
                spy=spy,
                drawing_authors=authors,
                rng=plan_rng,
                settings=ReviewSettings(profile.legacy),
                now_ms=0,
            )
            quotas = dict.fromkeys(sorted(session.plan.eligible), session.plan.quota)
        stats["quota_share_ppm"] += round(1e6 * max(quotas.values()) / sum(quotas.values()))
        stats["minimum_quota"] += min(quotas.values())
        remaining = dict(quotas)
        choices = {}
        for drawing in session.plan.order:
            for p in civilians:
                if p not in quotas:
                    continue
                observation = Observation(
                    signals[p][drawing],
                    len(civilians),
                    session.plan.threshold,
                    authors[drawing] == p,
                    state.game.board[p],
                    max(state.game.board[q] for q in roster),
                    old_rep[p],
                    drawing == blind,
                )
                choice = best_response(agents[p], observation, profile)
                if choice is Mark.REPORT and not remaining[p]:
                    choice = Mark.SUSPECT if profile.review.allow_suspicion else Mark.CLEAR
                if choice is Mark.REPORT:
                    remaining[p] -= 1
                if choice is not Mark.CLEAR:
                    choices[p, drawing] = choice
        stats["report_actions"] += sum(mark is Mark.REPORT for mark in choices.values())
        stats["suspect_actions"] += sum(mark is Mark.SUSPECT for mark in choices.values())

        for step, batch in enumerate(session.batches):
            event = {"match_id": "sim", "attempt_id": index + 1, "step": step}
            if profile.legacy is None:
                review = attempt.review
                for (p, drawing), mark in choices.items():
                    if drawing in batch:
                        review = review.set_mark(
                            **event,
                            player=p,
                            drawing=drawing,
                            mark=mark,
                            sequence=review.sequences.get(p, 0) + 1,
                            now_ms=review.clock.opened_at_ms,
                        )
                session = review.clock.lock(**event, now_ms=review.clock.closes_at_ms)
                attempt = replace(attempt, review=replace(review, clock=session))
            else:
                for (p, drawing), mark in choices.items():
                    if drawing in batch and mark is Mark.REPORT:
                        session = session.report(
                            **event, player=p, drawing=drawing, now_ms=session.opened_at_ms
                        )
                session = session.lock(**event, now_ms=session.closes_at_ms)
        stats["review_ms"] += session.opened_at_ms
        if profile.legacy is None:
            result, _ = resolve(attempt.review, state.game, RULES)
        else:
            result = resolve_review(session, state.game, RULES)
        flags = result.flagged_drawings
        gallery = review_galleries(result, reference)
        vote = resolve_ballots(roster, spy, safe, ballots)
        useful_new = len(useful.intersection(gallery.newly_visible_to_spy))
        chance = min(0.75, 0.18 + 0.12 * useful_new + 0.10 * (reference in truth))
        outcome = (
            None
            if reference in flags
            else BallotResult(
                ballots,
                guess_roll < chance if guess_required(vote) else None,
            )
        )
        before = state.game.board
        if profile.legacy is None:
            accounting = commit(
                state,
                attempt,
                match_id="sim",
                attempt_id=index + 1,
                reference=reference,
                outcome=outcome,
                policy=profile.settle,
            )
            state = accounting.state
            status, removed = accounting.status, accounting.removed
            credits = Counter(accounting.transfers.reports)
            credits.update(accounting.transfers.elimination)
            incentive_points.update(credits)
            stats["report_reward"] += sum(accounting.transfers.reports.values())
            stats["elimination_reward"] += sum(accounting.transfers.elimination.values())
            stats["report_reward_sq"] += sum(x * x for x in accounting.transfers.reports.values())
            stats["largest_reward"] = max(stats["largest_reward"], max(credits.values(), default=0))
        else:
            settled = settle_round(
                state=state.game,
                match_id="sim",
                attempt_id=index + 1,
                players=roster,
                spy=spy,
                drawing_authors=authors,
                reference_drawing=reference,
                review=result,
                rules=RULES,
                outcome=outcome,
            )
            status, removed = settled.status, settled.removed_players
            state = Snapshot(settled.state)
        stats["attempts"] += 1
        stats["tp"] += len(flags & truth)
        stats["true_drawings"] += len(truth)
        stats["fp"] += len(flags - truth)
        stats["clean"] += len(authors) - len(truth)
        stats["void"] += status is RoundStatus.VOID_REFERENCE
        if outcome is not None and guess_required(vote):
            stats["guess_rounds"] += 1
            stats["new_visible"] += len(gallery.newly_visible_to_spy)
            stats["new_useful"] += useful_new
            minimum = len(gallery.newly_visible_to_spy)
            stats["minimum_new"] = min(stats.get("minimum_new", minimum), minimum)
        for p in roster:
            delta = state.game.board[p] - before[p]
            role = "spy" if p == spy else "civilian"
            stats[f"{role}_points"] += delta
            stats[f"{role}_n"] += 1
            stats[f"{role}_sq"] += delta * delta
            agent = agents[p]
            stats[f"payoff_{agent}"] += delta
            stats[f"turns_{agent}"] += 1
            if (
                agent in (Agent.HONEST, Agent.CONSERVATIVE, Agent.EAGER, Agent.LOW_SKILL)
                and p != spy
            ):
                current = reputation(state.history.get(p, ()), profile.review.reputation)
                stats["honest_reviews"] += 1
                stats["honest_rep_drop"] += current < old_rep[p]
                stats["honest_rep_recovery"] += old_rep[p] < 0.5 and current > old_rep[p]
        roster = tuple(p for p in roster if p not in removed)
    stats["completed"] = state.game.progress.completed_rounds
    if roster:
        active_scores = {p: state.game.board[p] for p in roster}
        leaders = {p for p in roster if active_scores[p] == max(active_scores.values())}
        without_incentives = {p: active_scores[p] - incentive_points[p] for p in roster}
        leaders_without = {
            p for p in roster if without_incentives[p] == max(without_incentives.values())
        }
        stats["champion_changes"] = leaders != leaders_without
        stats["mostly_incentive_leader"] = any(
            active_scores[p] > 0 and incentive_points[p] * 2 > active_scores[p] for p in leaders
        )
        stats["final_spread"] = max(active_scores.values()) - min(active_scores.values())
    return stats


def run(trials: int, verbose: bool) -> None:
    """Emit aggregate or per-cell CSV. A match is the simulation unit."""
    rows = []
    for profile, population in product(profiles(), ("honest", "mixed", "majority")):
        total: Counter[str] = Counter()
        minimum = None
        maximum = 0
        for n, length in product(range(4, 11), (5, 12)):
            cell: Counter[str] = Counter()
            cell_min = None
            cell_max = 0
            for trial in range(trials):
                results = match(profile, n, length, trial, population)
                value = results.pop("minimum_new", None)
                if value is not None:
                    cell_min = value if cell_min is None else min(cell_min, value)
                cell_max = max(cell_max, results.pop("largest_reward", 0))
                cell.update(results)
            total.update(cell)
            if cell_min is not None:
                minimum = cell_min if minimum is None else min(minimum, cell_min)
            maximum = max(maximum, cell_max)
            if verbose:
                rows.append(
                    {
                        "policy": profile.name,
                        "population": population,
                        "n": n,
                        "goal_rounds": length,
                        **cell,
                        "minimum_new": cell_min,
                        "largest_reward": cell_max,
                    }
                )
        rows.append(
            {
                "policy": profile.name,
                "population": population,
                "n": "all",
                "goal_rounds": "all",
                **total,
                "minimum_new": minimum,
                "largest_reward": maximum,
            }
        )
    writer = csv.DictWriter(
        sys.stdout, fieldnames=list(dict.fromkeys(k for row in rows for k in row))
    )
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=10)
    parser.add_argument("--by-cell", action="store_true")
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("--trials must be positive")
    run(args.trials, args.by_cell)
