"""A countdown-only refresh must not change an in-flight attempt's action feedback."""

from dataclasses import replace

from pretend2paint.common.types import Drawing, Phase
from pretend2paint.core.flow import MessageReceived, MessageType, PlayerEngine, SubmitDrawing


def test_same_phase_sync_preserves_canvas_rejection_and_current_view():
    host = "host"
    engine = PlayerEngine("player", host)

    def sync(phase, seconds_left, attempt=1):
        return engine.handle(
            MessageReceived(
                host,
                MessageType.ROUND_STATE_SYNC,
                {
                    "match_id": "fixture-match",
                    "attempt_id": attempt,
                    "phase": phase,
                    "round_no": attempt,
                    "total_rounds": 4,
                    "seconds_left": seconds_left,
                },
            )
        )

    sync("deal", 5)
    engine.handle(
        MessageReceived(
            host,
            MessageType.DEAL_WORD,
            {"match_id": "fixture-match", "attempt_id": 1, "role": "civilian", "text": "test"},
        )
    )
    sync("drawing", 25)
    engine.handle(SubmitDrawing(Drawing()))
    assert engine.view().drawing_pending == 1
    sync("drawing", 12)
    assert engine.view().drawing_pending == 1
    engine.handle(
        MessageReceived(
            host,
            MessageType.ACTION_RESULT,
            {
                "req": 1,
                "action": "canvas_snapshot",
                "attempt_id": 1,
                "accepted": False,
                "reason": "bad_payload",
            },
        )
    )
    rejected = engine.view()
    assert rejected.errors and rejected.drawing_result == (1, False)
    sync("drawing", 8)
    assert engine.view() == replace(rejected, seconds_left=8.0)
    sync("spy_action", 15)
    assert engine.view().phase is Phase.SPY_ACTION
    assert engine.view().errors == () and engine.view().drawing_result is None
