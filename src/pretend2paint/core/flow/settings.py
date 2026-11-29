"""大廳設定（暫時版）。

B 的 `GameConfig`（PR #5）合併後改用它；欄位名稱和預設值照 DESIGN.md 第 2.2 節，
到時候只要換掉這個檔案，GameServer 的其他部分不用動。
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from pretend2paint.common.types import Phase
from pretend2paint.core.flow.drawing_codec import PayloadError

MIN_PLAYERS = 4
MAX_PLAYERS = 10
MIN_ROUNDS, MAX_ROUNDS = 1, 10
MIN_SECONDS, MAX_SECONDS = 1.0, 300.0

TIMED_PHASES = (
    Phase.DEAL,
    Phase.DRAWING,
    Phase.SPY_ACTION,
    Phase.REVIEW,
    Phase.VOTING,
    Phase.SPY_GUESS,
    Phase.REVEAL,
)
"""有倒數的階段。REVIEW 是「每張」秒數；ROUND_END 沒有倒數（等開房者按下一局）。"""


def default_phase_seconds() -> Mapping[Phase, float]:
    """DESIGN.md 第 2.2 節的預設秒數。"""
    return MappingProxyType(
        {
            Phase.DEAL: 5.0,
            Phase.DRAWING: 30.0,
            Phase.SPY_ACTION: 30.0,
            Phase.REVIEW: 5.0,
            Phase.VOTING: 30.0,
            Phase.SPY_GUESS: 30.0,
            Phase.REVEAL: 10.0,
        }
    )


@dataclass(frozen=True, slots=True)
class LobbySettings:
    """開房者可以在大廳調整的設定。人數上下限固定 4～10，不能改。"""

    rounds: int = 5
    phase_seconds: Mapping[Phase, float] = field(default_factory=default_phase_seconds)
    submit_grace_seconds: float = 2.0

    def to_payload(self) -> dict[str, Any]:
        """轉成可以放進 ROOM_STATE 的 dict。"""
        return {
            "rounds": self.rounds,
            "phase_seconds": {phase.value: secs for phase, secs in self.phase_seconds.items()},
            "min_players": MIN_PLAYERS,
            "max_players": MAX_PLAYERS,
        }

    def updated(self, data: Any) -> LobbySettings:
        """套用開房者送來的修改（可以只送部分欄位），回傳新的設定。

        不合法就丟 PayloadError，原本的設定不變。
        """
        if not isinstance(data, Mapping):
            raise PayloadError("settings 必須是物件")
        unknown = set(data) - {"rounds", "phase_seconds"}
        if unknown:
            raise PayloadError(f"不能修改的欄位：{sorted(unknown)}")

        rounds = self.rounds
        if "rounds" in data:
            rounds = data["rounds"]
            if type(rounds) is not int or not MIN_ROUNDS <= rounds <= MAX_ROUNDS:
                raise PayloadError(f"rounds 必須是 {MIN_ROUNDS}～{MAX_ROUNDS} 的整數")

        seconds = dict(self.phase_seconds)
        if "phase_seconds" in data:
            raw = data["phase_seconds"]
            if not isinstance(raw, Mapping):
                raise PayloadError("phase_seconds 必須是物件")
            for name, value in raw.items():
                try:
                    phase = Phase(name)
                except ValueError:
                    raise PayloadError(f"未知的階段：{name!r}") from None
                if phase not in TIMED_PHASES:
                    raise PayloadError(f"{phase} 沒有倒數，不能設定秒數")
                if (
                    not isinstance(value, int | float)
                    or isinstance(value, bool)
                    or not MIN_SECONDS <= value <= MAX_SECONDS
                ):
                    raise PayloadError(f"秒數必須在 {MIN_SECONDS:g}～{MAX_SECONDS:g} 之間")
                seconds[phase] = float(value)

        return LobbySettings(
            rounds=rounds,
            phase_seconds=MappingProxyType(seconds),
            submit_grace_seconds=self.submit_grace_seconds,
        )
