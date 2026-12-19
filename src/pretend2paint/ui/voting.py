"""Voting 畫面的顯示邏輯（成員 C）。

這個畫面同時負責 ``REVEAL``（公開）與 ``VOTING``（投票）兩個階段，以**同一個畫面、
兩種狀態**呈現（``ui/README.md`` 畫面 7～8）：

- ``REVEAL``：顯示匿名畫廊與參考圖標記，投票控制停用。
- ``VOTING``：保留同一份畫廊，啟用投票。

這裡只把 Core 給的 ``PlayerView`` 轉成「畫面上要顯示什麼」，不碰 tkinter，方便測試。
tkinter 畫面另外放（``tk_voting.py``）。

讀取的欄位（Core ``core/flow/views.py``，尚未合併）。全部用 ``getattr`` 讀，
Core 合併或改欄位名稱時這個檔案不用動：

- ``phase``：``reveal`` / ``voting``。
- ``gallery``：``tuple[GalleryItem]``，每張只有 ``label`` 與 ``drawing``，**沒有作者**。
- ``vote_options``：可以被投的 label；Core 已經排除「自己」與「被標記的參考圖」。
- ``vote_state``：``open`` / ``voted`` / ``abstained`` / ``not_eligible``。
- ``my_vote``：自己投的 label（棄票時為 ``None``）。
- ``safe_label``：被標記「一定不是間諜」的畫作。
- ``my_role``、``attempt_id``。

UI 不判斷規則：能不能投、哪一張能投，一律用 Core 給的 ``vote_state`` 與
``vote_options``。送出的動作對應 Core 的 ``CastVote(label=...)``，``None`` 代表棄票。

畫作型別是 ``common.types.Drawing``（筆畫）；``CANVAS_SNAPSHOT`` 已確認為筆畫格式。
"""

from dataclasses import dataclass
from typing import Any

from pretend2paint.common.types import Drawing
from pretend2paint.ui.i18n import tr

PHASE_REVEAL = "reveal"
PHASE_VOTING = "voting"

STATE_OPEN = "open"
STATE_VOTED = "voted"
STATE_ABSTAINED = "abstained"

PROMPT_MESSAGE = "請選一張你認為是間諜畫的畫作"
REVEAL_MESSAGE = "畫作已公開，等待進入投票階段……"
WAITING_MESSAGE = "這一階段不需要你投票，請等待其他玩家……"
SPY_MESSAGE = "你是間諜，這回合不能投票，請等待結果……"
VOTED_MESSAGE = "已投票，等待其他玩家……"
ABSTAINED_MESSAGE = "已棄票，等待其他玩家……"
SUBMITTED_MESSAGE = "已送出，等待其他玩家……"


@dataclass(frozen=True, slots=True)
class VoteItem:
    """投票畫廊上的一張畫。"""

    label: str
    """畫作編號，例如 ``D1``；畫面上不顯示作者。"""

    display_label: str
    """畫面用的匿名編號，例如 ``#1``（見 ``display_label()``）。"""

    drawing: Drawing | None
    """畫作內容；Core 沒給時為 ``None``（顯示空白佔位）。"""

    selectable: bool
    """這張能不能投，由 Core 的 ``vote_options`` 決定。"""

    is_safe: bool
    """被標記為參考圖，代表這張一定不是間諜畫的。"""

    is_selected: bool
    """玩家目前選了這張（還沒送出）。"""


@dataclass(frozen=True, slots=True)
class VotingModel:
    """Voting 畫面要顯示的內容。"""

    show_gallery: bool
    """True＝顯示畫廊（``REVEAL`` 與 ``VOTING`` 都要顯示同一份）。"""

    can_vote: bool
    """True＝顯示畫廊並開放選取；False＝只顯示等待訊息。"""

    items: tuple[VoteItem, ...]
    """依 Core 給的順序排列，切換狀態時不可重排。"""

    selected: str | None
    """目前選取的 label。"""

    can_submit: bool
    """送出鍵能不能按：可投票、已選一張、且那張在 ``vote_options`` 裡。"""

    can_abstain: bool
    """棄票鍵能不能按：可投票且還沒送出（對應 ``CastVote(label=None)``）。"""

    message: str
    """畫面上方的狀態訊息。"""


@dataclass(slots=True)
class VoteSelection:
    """UI 這邊記住「這一局選了哪張、送出了沒」。"""

    attempt_id: int | None = None
    selected: str | None = None
    submitted: bool = False
    abstained: bool = False

    def sync(self, view: Any) -> bool:
        """換局（``attempt_id`` 改變）就重設；回傳是否換局。

        重設後若 Core 已經回報這一局投過哪張（例如重新連線），沿用 Core 的值。
        """
        attempt_id = getattr(view, "attempt_id", None)
        changed = attempt_id != self.attempt_id
        if changed:
            self.attempt_id = attempt_id
            self.selected = None
            self.submitted = False
            self.abstained = False
        if self.selected is None:
            my_vote = getattr(view, "my_vote", None)
            if my_vote is not None:
                self.selected = my_vote
        return changed

    def abstain(self) -> None:
        """玩家按棄票：清掉選取並鎖住，等 Core 回報。"""
        self.selected = None
        self.submitted = True
        self.abstained = True


def _vote_state(view: Any) -> str | None:
    """Core 的 ``VoteState`` 是 StrEnum，轉成字串再比較，避免 import core。"""
    state = getattr(view, "vote_state", None)
    return None if state is None else str(state)


def _phase(view: Any) -> str | None:
    """Core 的 ``Phase`` 也是 StrEnum，同樣轉成字串比較。"""
    phase = getattr(view, "phase", None)
    return None if phase is None else str(phase)


def _message(state: str | None, role: Any) -> str:
    if state == STATE_VOTED:
        return tr(VOTED_MESSAGE)
    if state == STATE_ABSTAINED:
        return tr(ABSTAINED_MESSAGE)
    if state == STATE_OPEN:
        return tr(PROMPT_MESSAGE)
    # not_eligible / Core 還沒給：間諜看到專屬說明，其他人看到一般等待。
    if role is not None and str(role) == "spy":
        return tr(SPY_MESSAGE)
    return tr(WAITING_MESSAGE)


def display_label(label: str) -> str:
    """把 Core 的畫作編號換成畫面上的匿名編號。

    Core 用 ``D1``…``Dn`` 當內部編號，畫面上依 ``ui/README.md`` 顯示 ``#1``…``#n``。
    認不得的格式原樣顯示，不猜。
    """
    if len(label) > 1 and label[0] == "D" and label[1:].isdigit():
        return f"#{label[1:]}"
    return label


def _items(
    view: Any,
    *,
    options: frozenset[str],
    safe_label: str | None,
    selected: str | None,
) -> tuple[VoteItem, ...]:
    gallery = tuple(getattr(view, "gallery", None) or ())
    return tuple(
        VoteItem(
            label=item.label,
            display_label=display_label(item.label),
            drawing=getattr(item, "drawing", None),
            selectable=item.label in options,
            is_safe=item.label == safe_label,
            is_selected=item.label == selected,
        )
        for item in gallery
    )


def voting_model(
    view: Any,
    *,
    selected: str | None = None,
    submitted: bool = False,
    abstained: bool = False,
) -> VotingModel:
    """把 ``PlayerView`` 轉成 Voting 畫面的內容。

    :param view: Core 的 ``PlayerView``（需要 ``phase``、``gallery``、``vote_options``、
        ``vote_state``）
    :param selected: 玩家目前選取的 label（UI 本地狀態）
    :param submitted: UI 這邊是否已經按過送出（送出後鎖住，等 Core 回報）
    :param abstained: UI 這邊是否已經按過棄票（棄票後鎖住，等 Core 回報）
    """
    phase = _phase(view)
    state = _vote_state(view)
    options = frozenset(getattr(view, "vote_options", None) or ())
    safe_label = getattr(view, "safe_label", None)
    role = getattr(view, "my_role", None)
    # 棄票後不能再選：清掉畫面上的選取。
    effective_selected = None if abstained else selected
    items = _items(view, options=options, safe_label=safe_label, selected=effective_selected)

    # REVEAL：畫廊公開但投票還沒開始（同一份畫廊，只是控制停用）。
    if phase == PHASE_REVEAL:
        return VotingModel(
            show_gallery=bool(items),
            can_vote=False,
            items=items,
            selected=None,
            can_submit=False,
            can_abstain=False,
            message=tr(REVEAL_MESSAGE),
        )

    if abstained and state == STATE_OPEN:
        message = tr(ABSTAINED_MESSAGE)
    elif submitted and state == STATE_OPEN:
        message = tr(SUBMITTED_MESSAGE)
    else:
        # Core 已經回報 voted / abstained 時，_message() 會顯示對應的等待訊息。
        message = _message(state, role)
    can_vote = state == STATE_OPEN and not submitted and not abstained and bool(options)

    return VotingModel(
        show_gallery=bool(items),
        can_vote=can_vote,
        items=items,
        selected=effective_selected,
        can_submit=can_vote and effective_selected is not None and effective_selected in options,
        can_abstain=can_vote,
        message=message,
    )
