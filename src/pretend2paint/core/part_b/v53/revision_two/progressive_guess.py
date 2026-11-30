"""Isolated guessing, private views and competitive settlement experiments."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import IntEnum, StrEnum
from types import MappingProxyType

from ...config import ScoreRules
from ...foundation import is_correct_guess, normalize_guess
from ...rules import apply_scores
from ...types import DrawingId, PlayerId, RuleError
from ...words import WordBank, WordCard
from ..rounds import BallotResult
from ..voting import guess_required, resolve_ballots
from .economy import EliminationReward, ReportReward, redistribute
from .review import resolve
from .settlement import Accounting, Attempt, SettlementPolicy, Snapshot, commit

_RULES = ScoreRules()


class Model(IntEnum):
    """The ten comparable guessing and reward variants."""

    TG0 = 0
    TG1 = 1
    TG2 = 2
    TG3 = 3
    TG4 = 4
    TG5 = 5
    TG6 = 6
    TG7 = 7
    TG8 = 8
    TG9 = 9


class Disclosure(StrEnum):
    """Content independently selected for the second stage."""

    FLAGGED_IF_ANY = "flagged_if_any"
    ALL = "all"
    HINT = "hint"
    TIME = "time"


class Result(StrEnum):
    """Completed paths, including skipped historical guess and reference void."""

    FIRST = "first"
    SECOND = "second"
    MISS = "miss"
    SKIPPED = "skipped"
    VOID = "reference_void"


_DEFAULT_DISCLOSURE = {
    Model.TG6: Disclosure.HINT,
    Model.TG9: Disclosure.TIME,
}


@dataclass(frozen=True)
class GuessPolicy:
    """Optional research settings. Timings use the authoritative monotonic clock."""

    model: Model
    first_seconds: int = 30
    second_seconds: int = 8
    first_bonus: int = 6
    second_bonus: int = 3
    basic_percent: int = 50
    round_reward_cap: int = 5
    player_reward_cap: int = 2
    disclosure: Disclosure | None = None

    def __post_init__(self) -> None:
        if (
            not isinstance(self.model, Model)
            or any(
                type(x) is not int
                for x in (
                    self.first_seconds,
                    self.second_seconds,
                    self.first_bonus,
                    self.second_bonus,
                    self.basic_percent,
                    self.round_reward_cap,
                    self.player_reward_cap,
                )
            )
            or not 0 < self.second_seconds <= self.first_seconds
            or not self.first_bonus > self.second_bonus > 0
            or not 0 <= self.basic_percent <= 100
            or min(self.round_reward_cap, self.player_reward_cap) < 0
            or (self.disclosure is not None and not isinstance(self.disclosure, Disclosure))
        ):
            raise RuleError("Invalid guessing policy")

    @property
    def reveal(self) -> Disclosure:
        """Return this configuration's second-stage disclosure."""
        return self.disclosure or _DEFAULT_DISCLOSURE.get(self.model, Disclosure.FLAGGED_IF_ANY)


@dataclass(frozen=True)
class GuessView:
    """Single authenticated spy recipient only. Drawing IDs must be public anonymous labels."""

    stage: int
    deadline_ms: int
    drawing_labels: tuple[DrawingId, ...]
    confirmed_labels: frozenset[DrawingId]
    extra_hint: str | None


@dataclass(frozen=True)
class GuessSession:
    """Server-private immutable next state. Keep one current instance per attempt."""

    attempt: Attempt
    reference: DrawingId
    ballots: Mapping[PlayerId, PlayerId | None]
    card: WordCard
    policy: GuessPolicy
    flagged: frozenset[DrawingId]
    extra_hint: str | None
    stage: int
    opened_ms: int
    result: Result | None = None
    receipts: tuple[tuple[int, str, str | None], ...] = ()

    @property
    def deadline_ms(self) -> int:
        """Absolute referee cutoff for the current stage."""
        seconds = self.policy.first_seconds if self.stage == 1 else self.policy.second_seconds
        return self.opened_ms + 1000 * seconds

    def view_for(self, player: PlayerId) -> GuessView | None:
        """Expose only this stage's intentionally disclosed clues."""
        plan = self.attempt.review.clock.plan
        if player != plan.spy or self.result is not None:
            return None
        reveal = self.stage == 2 and self.policy.reveal in (
            Disclosure.ALL,
            Disclosure.FLAGGED_IF_ANY,
        )
        return GuessView(
            self.stage,
            self.deadline_ms,
            tuple(d for d in plan.order if reveal or d not in self.flagged),
            self.flagged if reveal else frozenset(),
            self.extra_hint if self.stage == 2 and self.policy.reveal is Disclosure.HINT else None,
        )

    def submit(
        self,
        *,
        match_id: str,
        attempt_id: int,
        stage: int,
        player: PlayerId,
        now_ms: int,
        request_id: str,
        answer: str,
    ) -> GuessSession:
        """Apply a current guess, returning the latest session on an exact retry."""
        self._identify(match_id, attempt_id, stage)
        if (
            player != self.attempt.review.clock.plan.spy
            or not isinstance(request_id, str)
            or not request_id.strip()
            or not isinstance(answer, str)
            or not normalize_guess(answer)
        ):
            raise RuleError("Invalid guessing submission")
        receipt = (stage, request_id, normalize_guess(answer))
        if receipt in self.receipts:
            return self
        self._live(stage, now_ms)
        if now_ms >= self.deadline_ms or any(key == request_id for _, key, _ in self.receipts):
            raise RuleError("Expired stage or reused request ID")
        return self._advance(is_correct_guess(answer, self.card), now_ms, receipt)

    def timeout(self, *, match_id: str, attempt_id: int, stage: int, now_ms: int) -> GuessSession:
        """Close a stage when its deadline arrives; duplicate timers are harmless."""
        self._identify(match_id, attempt_id, stage)
        receipt = (stage, "", None)
        if receipt in self.receipts:
            return self
        self._live(stage, now_ms)
        if now_ms < self.deadline_ms:
            raise RuleError("Guess timer fired before the deadline")
        return self._advance(False, now_ms, receipt)

    def _identify(self, match_id: str, attempt_id: int, stage: int) -> None:
        plan = self.attempt.review.clock.plan
        if (
            match_id != plan.match_id
            or type(attempt_id) is not int
            or attempt_id != plan.attempt_id
            or type(stage) is not int
            or stage not in (1, 2)
        ):
            raise RuleError("Guess event belongs to another attempt or invalid stage")

    def _live(self, stage: int, now_ms: int) -> None:
        if (
            self.result is not None
            or stage != self.stage
            or type(now_ms) is not int
            or now_ms < self.opened_ms
        ):
            raise RuleError("Guess stage is closed or has not opened")

    def _advance(
        self, success: bool, now_ms: int, receipt: tuple[int, str, str | None]
    ) -> GuessSession:
        receipts = (*self.receipts, receipt)
        if success:
            return replace(
                self, result=Result.FIRST if self.stage == 1 else Result.SECOND, receipts=receipts
            )
        available = {
            Disclosure.FLAGGED_IF_ANY: bool(self.flagged),
            Disclosure.ALL: True,
            Disclosure.HINT: self.extra_hint is not None,
            Disclosure.TIME: True,
        }[self.policy.reveal]
        if self.stage == 1 and self.policy.model >= Model.TG2 and available:
            return replace(self, stage=2, opened_ms=now_ms, receipts=receipts)
        return replace(self, result=Result.MISS, receipts=receipts)


def open_guess(
    state: Snapshot,
    attempt: Attempt,
    *,
    match_id: str,
    attempt_id: int,
    reference: DrawingId,
    ballots: Mapping[PlayerId, PlayerId | None] | None,
    card: WordCard,
    policy: GuessPolicy,
    now_ms: int,
    extra_hint: str | None = None,
    rules: ScoreRules = _RULES,
) -> GuessSession:
    """Freeze the current review, finalized ballots and a pre-vetted research clue."""
    attempt.open_for(state, match_id=match_id, attempt_id=attempt_id)
    if type(now_ms) is not int or now_ms < attempt.review.clock.opened_at_ms:
        raise RuleError("Invalid guess opening time")
    review, _ = resolve(attempt.review, state.game, rules)
    plan = review.plan
    if reference not in plan.drawing_authors or plan.drawing_authors[reference] == plan.spy:
        raise RuleError("Expected a civilian reference")
    WordBank((card,))
    if extra_hint is not None:
        # The existing lexical validation also checks normalized answer aliases.
        WordBank((replace(card, hint=extra_hint),))
        if normalize_guess(extra_hint) == normalize_guess(card.hint):
            raise RuleError("The extra clue must add to the initial hint")
    result = None
    if reference in review.flagged_drawings:
        if ballots is not None:
            raise RuleError("Reference-void attempts cannot accept ballots")
        result = Result.VOID
    else:
        if ballots is None:
            raise RuleError("Finalized ballots required")
        vote = resolve_ballots(plan.players, plan.spy, plan.drawing_authors[reference], ballots)
        if policy.model is Model.TG0 and not guess_required(vote):
            result = Result.SKIPPED
    return GuessSession(
        attempt,
        reference,
        MappingProxyType(dict(ballots or {})),
        card,
        policy,
        review.flagged_drawings,
        extra_hint,
        1,
        now_ms,
        result,
    )


def relative_improvements(
    better: Mapping[PlayerId, int], worse: Mapping[PlayerId, int], spy: PlayerId
) -> dict[PlayerId, int]:
    """Compute complete pairwise margin changes from two finalized board projections."""
    if better.keys() != worse.keys() or spy not in better:
        raise RuleError("Cannot compare different scoreboards")
    spy_gain = better[spy] - worse[spy]
    return {p: spy_gain - (better[p] - worse[p]) for p in better if p != spy}


def _project(
    state: Snapshot,
    session: GuessSession,
    result: Result,
    policy: SettlementPolicy,
    rules: ScoreRules,
) -> Accounting:
    model = session.policy.model
    plan = session.attempt.review.clock.plan
    vote = (
        None
        if result is Result.VOID
        else resolve_ballots(
            plan.players,
            plan.spy,
            plan.drawing_authors[session.reference],
            session.ballots,
        )
    )
    correct = result is Result.FIRST or (result is Result.SECOND and model is not Model.TG8)
    ballots = (
        None
        if vote is None
        else BallotResult(
            session.ballots,
            correct if guess_required(vote) else None,
        )
    )
    conditional = model in (Model.TG3, Model.TG4, Model.TG5) and vote is not None
    separated = model in (Model.TG7, Model.TG8)
    if conditional and policy.economy.elimination is EliminationReward.E5:
        raise RuleError("Shared penalty debit requires a single allocation")
    economy = policy.economy
    if conditional or separated:
        economy = replace(economy, report=ReportReward.R0)
    if separated:
        economy = replace(economy, elimination=EliminationReward.E0)
    accounting = commit(
        state,
        session.attempt,
        match_id=plan.match_id,
        attempt_id=plan.attempt_id,
        reference=session.reference,
        outcome=ballots,
        policy=replace(policy, economy=economy),
        rules=rules,
    )
    bonus = 0
    if vote is not None and model is not Model.TG0:
        if result is Result.FIRST:
            bonus = session.policy.first_bonus
        elif result is Result.SECOND and model is not Model.TG8:
            bonus = session.policy.second_bonus
    normal_guess = MappingProxyType(apply_scores(accounting.normal.guess, {plan.spy: bonus}))
    board = apply_scores(accounting.state.game.board, {plan.spy: bonus})
    transfers = accounting.transfers
    if conditional:
        basic = 0 if model is Model.TG3 else session.policy.basic_percent
        percent = 100 if result is Result.SECOND else basic
        _, voters = resolve(session.attempt.review, state.game, rules)
        limited = model is Model.TG5
        payout = redistribute(
            policy=replace(
                economy,
                report=ReportReward.R6 if limited else ReportReward.R4,
                percent=percent,
                cap=session.policy.player_reward_cap,
                elimination=EliminationReward.E0,
            ),
            balance=board,
            penalties=accounting.penalty,
            removed=accounting.removed,
            supporters={plan.drawing_authors[d]: voters[d] for d in session.flagged},
            report_cap=session.policy.round_reward_cap if limited else None,
        )
        board = apply_scores(board, payout.reports)
        transfers = replace(
            transfers,
            reports=payout.reports,
            penalty_reallocated=transfers.penalty_reallocated + payout.penalty_reallocated,
        )
    return replace(
        accounting,
        normal=replace(accounting.normal, guess=normal_guess),
        transfers=transfers,
        state=replace(accounting.state, game=replace(accounting.state.game, board=board)),
    )


def settle(
    state: Snapshot, session: GuessSession, policy: SettlementPolicy, rules: ScoreRules = _RULES
) -> Accounting:
    """Commit exactly one completed path against the current referee snapshot."""
    if session.result is None:
        raise RuleError("Guess stage is still live")
    actual = _project(state, session, session.result, policy, rules)
    if session.policy.model is Model.TG5 and session.result is not Result.VOID:
        boards = [
            _project(state, session, result, policy, rules).state.game.board
            for result in (Result.FIRST, Result.SECOND, Result.MISS)
        ]
        spy = session.attempt.review.clock.plan.spy
        if any(
            gain <= 0
            for a, b in zip(boards[:-1], boards[1:], strict=True)
            for gain in relative_improvements(a, b, spy).values()
        ):
            raise RuleError("TG5 violates required pairwise margin ordering")
    return actual
