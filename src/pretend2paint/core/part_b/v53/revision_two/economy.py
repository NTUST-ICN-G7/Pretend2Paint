"""Score funding, redistribution and auditable integer receipts."""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from enum import IntEnum
from types import MappingProxyType

from ...types import PlayerId, RuleError


class ReportReward(IntEnum):
    """Reporter incentive alternatives."""

    R0 = 0
    R1 = 1
    R2 = 2
    R3 = 3
    R4 = 4
    R5 = 5
    R6 = 6


class EliminationReward(IntEnum):
    """Elimination funding alternatives."""

    E0 = 0
    E1 = 1
    E2 = 2
    E3 = 3
    E4 = 4
    E5 = 5


@dataclass(frozen=True)
class EconomyPolicy:
    """R1–R3 and E3 explicitly issue points; other incentives are funded transfers."""

    report: ReportReward = ReportReward.R0
    elimination: EliminationReward = EliminationReward.E0
    fixed: int = 5
    pool: int = 15
    percent: int = 50
    cap: int = 5


@dataclass(frozen=True)
class Transfers:
    """Separate credits, debits, historical balance and the ledger of funding."""

    reports: Mapping[PlayerId, int]
    elimination: Mapping[PlayerId, int]
    outgoing: Mapping[PlayerId, int]
    historical: Mapping[PlayerId, int]
    penalty_reallocated: int
    minted: int


def _share(pool: int, recipients: frozenset[PlayerId]) -> dict[PlayerId, int]:
    if not recipients or pool < len(recipients):
        return {}
    return dict.fromkeys(recipients, pool // len(recipients))


def _cap(
    allocations: dict[PlayerId, dict[PlayerId, int]], cap: int | None, cap_total: int | None
) -> dict[PlayerId, dict[PlayerId, int]]:
    by_recipient: Counter[PlayerId] = Counter()
    for shares in allocations.values():
        by_recipient.update(shares)
    if cap is not None:
        allocations = {
            author: {
                p: points * min(cap, by_recipient[p]) // by_recipient[p]
                for p, points in shares.items()
            }
            for author, shares in allocations.items()
        }
    total = sum(sum(shares.values()) for shares in allocations.values())
    if cap_total is not None and total > cap_total:
        return {
            author: {p: points * cap_total // total for p, points in shares.items()}
            for author, shares in allocations.items()
        }
    return allocations


def redistribute(
    *,
    policy: EconomyPolicy,
    balance: Mapping[PlayerId, int],
    penalties: Mapping[PlayerId, int],
    removed: frozenset[PlayerId],
    supporters: Mapping[PlayerId, frozenset[PlayerId]],
    report_cap: int | None = None,
) -> Transfers:
    """Pay only eligible non-authors. Divide integer amounts evenly, leaving remainders unfunded."""
    if (
        not isinstance(policy.report, ReportReward)
        or not isinstance(policy.elimination, EliminationReward)
        or any(
            type(value) is not int or value < 0 for value in (policy.fixed, policy.pool, policy.cap)
        )
        or type(policy.percent) is not int
        or not 0 <= policy.percent <= 100
        or (report_cap is not None and (type(report_cap) is not int or report_cap < 0))
        or not removed <= balance.keys()
        or not supporters.keys() <= balance.keys()
        or any(not voters <= balance.keys() for voters in supporters.values())
        or not penalties.keys() <= balance.keys()
        or any(type(value) is not int or value > 0 for value in penalties.values())
        or any(type(value) is not int for value in balance.values())
    ):
        raise RuleError("Invalid redistribution inputs")
    recipients = {a: voters - removed - {a} for a, voters in supporters.items()}
    report, elimination = policy.report, policy.elimination
    minted = reallocated = 0
    reported: Counter[PlayerId] = Counter()
    eliminated: Counter[PlayerId] = Counter()
    used: dict[PlayerId, int] = {}
    debits = {}
    by_source = {}
    for author, voters in recipients.items():
        penalty = -penalties.get(author, 0)
        if report is ReportReward.R1:
            shares = dict.fromkeys(voters, policy.fixed)
        elif report is ReportReward.R2:
            shares = (
                dict.fromkeys(voters, min(policy.fixed, policy.pool // len(voters)))
                if voters
                else {}
            )
        elif report in (ReportReward.R4, ReportReward.R5, ReportReward.R6):
            pool = penalty if report is ReportReward.R5 else penalty * policy.percent // 100
            shares = _share(pool, voters)
        else:
            shares = {}
        by_source[author] = {p: amount for p, amount in shares.items() if amount}
    if report is ReportReward.R3:
        shared = _share(policy.pool, frozenset(p for voters in recipients.values() for p in voters))
        reported.update(
            shared
            if report_cap is None
            else _share(min(policy.pool, report_cap), frozenset(shared))
        )
        minted += sum(reported.values())
    by_source = _cap(by_source, policy.cap if report is ReportReward.R6 else None, report_cap)
    for author, shares in by_source.items():
        reported.update(shares)
        paid = sum(shares.values())
        if report in (ReportReward.R4, ReportReward.R5, ReportReward.R6):
            used[author] = paid
            reallocated += paid
        else:
            minted += paid

    historical = {}
    for author in removed:
        historical[author] = balance[author]
        voters = recipients.get(author, frozenset())
        positive = max(balance[author], 0)
        remaining_penalty = -penalties.get(author, 0) - used.get(author, 0)
        pool = {
            EliminationReward.E0: 0,
            EliminationReward.E1: positive,
            EliminationReward.E2: positive * policy.percent // 100,
            EliminationReward.E3: policy.pool,
            EliminationReward.E4: min(policy.cap, positive * policy.percent // 100),
            EliminationReward.E5: remaining_penalty,
        }[elimination]
        shares = _share(pool, voters)
        eliminated.update(shares)
        paid = sum(shares.values())
        if elimination is EliminationReward.E3:
            minted += paid
        elif elimination is EliminationReward.E5:
            reallocated += paid
        elif paid:
            debits[author] = -paid
    return Transfers(
        *map(MappingProxyType, (dict(reported), dict(eliminated), debits, historical)),
        penalty_reallocated=reallocated,
        minted=minted,
    )
