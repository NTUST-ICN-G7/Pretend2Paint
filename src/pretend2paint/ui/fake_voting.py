"""預覽用的假 Core：只提供 REVEAL / VOTING 的 ``PlayerView``（不碰 tkinter，方便測試）。

跟 ``fake_core.py``（成員 D）分開，避免兩個人的預覽互相覆蓋。

規則比照 Core 的 ``valid_vote_targets()``：**不能投自己、不能投被標記的參考圖**，
所以這裡固定把 ``D1``（自己的畫）與 ``D2``（參考圖）排除在 ``vote_options`` 之外。
"""

from types import SimpleNamespace as NS

from pretend2paint.common.types import Drawing, Stroke

ROUND_NO = 1
TOTAL_ROUNDS = 5
VOTE_SECONDS = 30.0

MY_ID = "p1"
SAFE_LABEL = "D2"
"""參考圖：間諜抽到的畫，代表這張一定不是間諜畫的。"""

NAMES: dict[str, str] = {
    "p1": "Alice",
    "p2": "Bob",
    "p3": "Charlie",
    "p4": "Dave",
    "p5": "Erin",
    "p6": "Frank",
}


def _line(color: str, width: float, *points: tuple[float, float]) -> Stroke:
    return Stroke(color=color, width=width, points=points)


CROSS = Drawing(
    strokes=(
        _line("#1E293B", 0.012, (0.30, 0.30), (0.70, 0.70)),
        _line("#1E293B", 0.012, (0.70, 0.30), (0.30, 0.70)),
    )
)

TRIANGLE = Drawing(
    strokes=(_line("#E11D48", 0.012, (0.50, 0.20), (0.80, 0.80), (0.20, 0.80), (0.50, 0.20)),)
)

SQUARE = Drawing(
    strokes=(
        _line(
            "#4F46E5",
            0.012,
            (0.25, 0.25),
            (0.75, 0.25),
            (0.75, 0.75),
            (0.25, 0.75),
            (0.25, 0.25),
        ),
    )
)

MOUNTAIN = Drawing(
    strokes=(
        _line(
            "#059669",
            0.014,
            (0.15, 0.80),
            (0.40, 0.35),
            (0.60, 0.65),
            (0.75, 0.45),
            (0.85, 0.80),
        ),
    )
)

FACE = Drawing(
    strokes=(
        _line(
            "#D97706", 0.012, (0.50, 0.15), (0.80, 0.50), (0.50, 0.85), (0.20, 0.50), (0.50, 0.15)
        ),
        _line("#D97706", 0.010, (0.40, 0.45), (0.42, 0.45)),
        _line("#D97706", 0.010, (0.60, 0.45), (0.62, 0.45)),
    )
)

WAVE = Drawing(
    strokes=(
        _line(
            "#7C3AED",
            0.014,
            (0.15, 0.55),
            (0.30, 0.35),
            (0.45, 0.60),
            (0.60, 0.35),
            (0.75, 0.60),
            (0.85, 0.45),
        ),
    )
)

GALLERY: tuple[NS, ...] = (
    NS(label="D1", drawing=CROSS),
    NS(label="D2", drawing=TRIANGLE),
    NS(label="D3", drawing=SQUARE),
    NS(label="D4", drawing=MOUNTAIN),
    NS(label="D5", drawing=FACE),
    NS(label="D6", drawing=WAVE),
)

OWN_LABEL = "D1"
"""自己的畫（假資料固定是自己畫 D1）。"""


class FakeVotingCore:
    """假的 Core：固定 6 人、D2 是參考圖、自己是一般玩家。"""

    def __init__(self, my_id: str = MY_ID) -> None:
        self.my_id = my_id
        self.round_no = ROUND_NO
        self.votes: dict[str, str] = {}

    def _base(self) -> dict[str, object]:
        return {
            "attempt_id": self.round_no,
            "round_no": self.round_no,
            "total_rounds": TOTAL_ROUNDS,
            "players": tuple(NS(id=pid, nickname=name) for pid, name in NAMES.items()),
            "my_role": "civilian",
            "gallery": GALLERY,
            "safe_label": SAFE_LABEL,
        }

    def reveal_view(self) -> NS:
        """``REVEAL``：畫廊公開、投票尚未開始。"""
        return NS(
            **self._base(),
            phase="reveal",
            seconds_left=None,
            vote_state="not_eligible",
            vote_options=frozenset(),
            my_vote=None,
        )

    def voting_view(self) -> NS:
        """``VOTING``：同一份畫廊，啟用投票。"""
        if self.my_id in self.votes:
            state = "abstained" if self.votes[self.my_id] is None else "voted"
        else:
            state = "open"
        return NS(
            **self._base(),
            phase="voting",
            seconds_left=VOTE_SECONDS,
            vote_state=state,
            vote_options=self._options(),
            my_vote=self.votes.get(self.my_id),
        )

    def vote(self, label: str) -> NS:
        """投一張畫；回傳已投票的畫面。"""
        self.votes[self.my_id] = label
        return self.voting_view()

    def abstain(self) -> NS:
        """棄票（對應 ``CastVote(label=None)``）；回傳已棄票的畫面。"""
        self.votes[self.my_id] = None
        return self.voting_view()

    def _options(self) -> frozenset[str]:
        """不能投自己，也不能投被標記的參考圖。"""
        excluded = {OWN_LABEL, SAFE_LABEL}
        return frozenset(item.label for item in GALLERY if item.label not in excluded)
