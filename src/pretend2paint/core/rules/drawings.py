"""Finalize server-accepted drawings using the merged common drawing contract."""

from collections.abc import Mapping, Sequence

from pretend2paint.common.types import BLANK_DRAWING, Drawing, PlayerId

from ..part_b.rules import complete_drawings as complete_legacy_drawings
from ..part_b.types import RuleError


def complete_drawings(
    players: Sequence[PlayerId], submitted: Mapping[PlayerId, Drawing]
) -> dict[PlayerId, Drawing]:
    """Keep valid submissions and supply the shared blank drawing for absent authors."""
    if not isinstance(submitted, Mapping) or any(
        not isinstance(drawing, Drawing) for drawing in submitted.values()
    ):
        raise RuleError("Submitted data must map PlayerIds to common Drawing values")
    return complete_legacy_drawings(players, submitted, lambda: BLANK_DRAWING)
