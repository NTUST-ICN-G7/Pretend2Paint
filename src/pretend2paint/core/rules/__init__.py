"""Core A integration surface for the referee. All calls are synchronous."""

from ..part_b.foundation import (
    Deal,
    apply_scores,
    deal_words,
    is_correct_guess,
    normalize_guess,
    resolve_blind_pick,
    shuffle_gallery,
)
from ..part_b.foundation import (
    choose_spy_uniformly as choose_spy,
)
from ..part_b.moderation import ModerationLedger
from ..part_b.rounds import RoundProgress, RoundSettlement, settle_void_disconnect
from ..part_b.rules import rank_with_ties, ranking, winners
from ..part_b.types import RuleError
from ..part_b.words import WordBank, WordCard
from .drawings import complete_drawings

__all__ = [
    "Deal",
    "ModerationLedger",
    "RoundProgress",
    "RoundSettlement",
    "RuleError",
    "WordBank",
    "WordCard",
    "apply_scores",
    "choose_spy",
    "complete_drawings",
    "deal_words",
    "is_correct_guess",
    "normalize_guess",
    "rank_with_ties",
    "ranking",
    "resolve_blind_pick",
    "settle_void_disconnect",
    "shuffle_gallery",
    "winners",
]
