"""Private reputation and quota experiments with a fixed head-count threshold."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from math import isfinite
from random import Random
from types import MappingProxyType

from ...types import DrawingId, PlayerId, RuleError


class Mark(StrEnum):
    """Only REPORT contributes a vote toward a violation."""

    CLEAR = "clear"
    SUSPECT = "suspect"
    REPORT = "report"


class Evidence(StrEnum):
    """How to weight a mark when formal reports are below the threshold."""

    NEGATIVE = "negative"
    GRADED = "graded"
    NEUTRAL = "neutral"


@dataclass(frozen=True)
class ReputationPolicy:
    """Beta prior, relative suspicion weight and optional private history discounting."""

    alpha: float = 2
    beta: float = 2
    suspicion_weight: float = 0.25
    suspicion_cap: float | None = 0.5
    window: int | None = 5
    retention: float = 1
    report_miss: Evidence = Evidence.GRADED
    suspicion_miss: Evidence = Evidence.NEUTRAL
    leave_one_out: bool = True

    def __post_init__(self) -> None:
        numbers = (self.alpha, self.beta, self.suspicion_weight, self.retention)
        if (
            any(not isfinite(number) or number < 0 for number in numbers)
            or self.suspicion_weight >= 1
            or not 0 < self.retention <= 1
            or (
                self.suspicion_cap is not None
                and (not isfinite(self.suspicion_cap) or self.suspicion_cap < 0)
            )
            or (self.window is not None and (type(self.window) is not int or self.window < 1))
            or not isinstance(self.report_miss, Evidence)
            or not isinstance(self.suspicion_miss, Evidence)
        ):
            raise RuleError("Invalid reputation policy")


type History = tuple[tuple[float, float], ...]


def reputation(history: History, policy: ReputationPolicy) -> float:
    """Estimate agreement with the rule's decision, using 0.5 for an empty raw rate."""
    observations = history if policy.window is None else history[-policy.window :]
    wins, losses = policy.alpha, policy.beta
    for age, (win, loss) in enumerate(reversed(observations)):
        weight = policy.retention**age
        wins += weight * win
        losses += weight * loss
    return wins / (wins + losses) if wins + losses else 0.5


def _evidence(support: int, threshold: int, miss: Evidence) -> tuple[float, float]:
    if support >= threshold:
        return 1, 0
    if miss is Evidence.NEGATIVE:
        return 0, 1
    if miss is Evidence.GRADED:
        return 0, 0.25 if support == 0 or support == threshold - 1 else 0.5
    return 0, 0


def observe(
    *,
    history: Mapping[PlayerId, History],
    marks: Mapping[tuple[PlayerId, DrawingId], Mark],
    authors: Mapping[DrawingId, PlayerId],
    support: Mapping[DrawingId, int],
    threshold: int,
    policy: ReputationPolicy,
) -> Mapping[PlayerId, History]:
    """Calculate private pending evidence without updating players who did not participate."""
    by_player: dict[PlayerId, list[tuple[bool, float, float]]] = {}
    for (player, drawing), mark in marks.items():
        if mark is Mark.CLEAR or player == authors[drawing]:
            continue
        suspect = mark is Mark.SUSPECT
        count = support.get(drawing, 0) - int(policy.leave_one_out and not suspect)
        miss = policy.suspicion_miss if suspect else policy.report_miss
        evidence = _evidence(count, threshold, miss)
        by_player.setdefault(player, []).append((suspect, *evidence))

    updated = dict(history)
    for player, evidence in by_player.items():
        # Scale all suspicion observations equally so timing and drawing order carry no reward.
        weight = policy.suspicion_weight
        total_suspicion = sum(win + loss for suspect, win, loss in evidence if suspect)
        if total_suspicion and policy.suspicion_cap is not None:
            weight = min(weight, policy.suspicion_cap / total_suspicion)
        wins = sum(win * (weight if suspect else 1) for suspect, win, _ in evidence)
        losses = sum(loss * (weight if suspect else 1) for suspect, _, loss in evidence)
        if wins or losses:
            series = (*history.get(player, ()), (wins, losses))
            updated[player] = series if policy.window is None else series[-policy.window :]
    return MappingProxyType(updated)


def capacity(quotas: Sequence[int], threshold: int, drawings: int) -> int:
    """Return the exact maximum when each reviewer can report every drawing at most once."""
    if threshold <= 0 or drawings < 0 or any(type(q) is not int or q < 0 for q in quotas):
        raise RuleError("Invalid report capacity")
    return max(
        size
        for size in range(drawings + 1)
        if sum(min(q, size) for q in quotas) >= size * threshold
    )


class BudgetMode(StrEnum):
    """Strategies for total formal report availability."""

    FIXED = "fixed"
    FLOATING = "floating"
    HISTORY = "history"


@dataclass(frozen=True)
class QuotaPolicy:
    """Separate budget selection from the distribution of that budget."""

    mode: BudgetMode = BudgetMode.FIXED
    adaptive: bool = False
    minimum: int | None = None
    maximum: int | None = None
    budget_min: int | None = None
    budget_max: int | None = None
    minimum_new: int = 1
    max_history_bonus: int = 2


def allocate(
    players: Sequence[PlayerId], ranks: Mapping[PlayerId, float], policy: QuotaPolicy, rng: Random
) -> Mapping[PlayerId, int]:
    """Freeze feasible integer quotas; break equal priorities using the injected RNG."""
    electorate = len(players)
    if (
        not 3 <= electorate <= 9
        or len(set(players)) != electorate
        or not isinstance(policy.mode, BudgetMode)
    ):
        raise RuleError("Invalid quota roster or mode")
    n = electorate + 1
    baseline, threshold = (n - 2) // 2, (2 * electorate + 2) // 3
    low = max(1, baseline - 1) if policy.minimum is None else policy.minimum
    high = baseline + 1 if policy.maximum is None else policy.maximum
    floor = electorate * low if policy.budget_min is None else policy.budget_min
    ceiling = electorate * high if policy.budget_max is None else policy.budget_max
    if any(
        type(value) is not int
        for value in (low, high, floor, ceiling, policy.minimum_new, policy.max_history_bonus)
    ):
        raise RuleError("Quota limits must be integers")
    maximum_hidden = n - 2 - policy.minimum_new
    if (
        not 1 <= low <= high <= n
        or floor < 0
        or floor > ceiling
        or not 0 <= policy.minimum_new <= n - 3
        or policy.max_history_bonus < 0
        or any(not isfinite(ranks.get(p, 0.5)) or not 0 <= ranks.get(p, 0.5) <= 1 for p in players)
    ):
        raise RuleError("Infeasible quota bounds")
    floor, ceiling = max(floor, electorate * low), min(ceiling, electorate * high)
    if not policy.adaptive:
        floor, ceiling = max(floor, electorate * baseline), min(ceiling, electorate * baseline)
    if policy.mode is BudgetMode.FIXED:
        floor, ceiling = max(floor, electorate * baseline), min(ceiling, electorate * baseline)
    bonus = 0
    if policy.mode is BudgetMode.FLOATING:
        bonus = policy.max_history_bonus
    if policy.mode is BudgetMode.HISTORY:
        mean = sum(ranks.get(p, 0.5) for p in players) / electorate
        bonus = round((2 * mean - 1) * policy.max_history_bonus)
    target = max(floor, min(ceiling, electorate * baseline + bonus))

    priority = list(players)
    rng.shuffle(priority)
    priority.sort(key=lambda p: ranks.get(p, 0.5), reverse=True)
    quotas = dict.fromkeys(players, low if policy.adaptive else baseline)
    if floor > ceiling or not low <= min(quotas.values()) <= high:
        raise RuleError("Infeasible total budget")
    for player in priority:
        for _ in range(high - low):
            if sum(quotas.values()) >= target:
                break
            quotas[player] += 1
            if capacity(tuple(quotas.values()), threshold, n) > maximum_hidden:
                quotas[player] -= 1
                break
    confirmed = capacity(tuple(quotas.values()), threshold, n)
    if sum(quotas.values()) < floor or not 1 <= confirmed <= maximum_hidden:
        raise RuleError("Budget cannot preserve the requested guess gallery")
    return MappingProxyType(quotas)
