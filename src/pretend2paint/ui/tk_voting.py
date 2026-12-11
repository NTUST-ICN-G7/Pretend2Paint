"""成員 C 的 tkinter 畫面：Reveal & Voting（畫面 7～8）。

一個畫面、兩種狀態：``REVEAL`` 顯示匿名畫廊但不能投，``VOTING`` 保留同一份畫廊並
啟用投票（見 ``ui/README.md`` 與 ``voting.py``）。

畫面本身不碰 queue、不碰網路，也不判斷規則；對外只有兩件事：

- ``show(view)``：收到 Core 的新 ``PlayerView`` 時呼叫，重畫畫面。
- 建構時傳入的 ``on_vote(label)`` 與 ``on_abstain()``：玩家送出投票或棄票時呼叫，
  由 UI 主程式轉成 Core 的 ``CastVote(label=...)`` / ``CastVote(label=None)`` 放進 queue。

預覽（假資料，不需要連線）::

    uv run python -m pretend2paint.ui.tk_voting
"""

import math
import tkinter as tk
from collections.abc import Callable
from typing import Any

from pretend2paint.ui.countdown import Countdown
from pretend2paint.ui.i18n import tr
from pretend2paint.ui.stroke_canvas import draw_drawing
from pretend2paint.ui.theme import COLORS, SPACE, PillButton, font, header_bar
from pretend2paint.ui.voting import VoteItem, VoteSelection, VotingModel, voting_model

PAD = SPACE["md"]
TICK_MS = 200

BG = COLORS["bg"]
CARD_BG = COLORS["surface"]
BORDER = COLORS["border"]
SELECTED = COLORS["primary"]
SELECTED_BG = COLORS["primary_soft"]
MUTED = COLORS["text_muted"]

HEADING_FONT = font("heading")
LABEL_FONT = font("body_bold")
SMALL_FONT = font("caption")


def gallery_layout(count: int) -> tuple[int, int, int]:
    """依畫作數量決定 (每列幾張, 縮圖寬, 縮圖高)，10 張也能一次看完。"""
    if count <= 4:
        return 4, 196, 147
    if count <= 8:
        return 4, 160, 120
    return 5, 132, 99


class _Card:
    """畫廊上的一張畫：縮圖、匿名編號、狀態徽章。"""

    def __init__(
        self,
        master: tk.Misc,
        item: VoteItem,
        on_click: Callable[[], None],
        size: tuple[int, int],
    ) -> None:
        width, height = size
        self.frame = tk.Frame(
            master,
            bg=CARD_BG,
            padx=6,
            pady=6,
            highlightthickness=2,
            highlightbackground=BORDER,
        )
        self.canvas = tk.Canvas(
            self.frame,
            width=width,
            height=height,
            bg="#FFFFFF",
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        self.canvas.pack()
        draw_drawing(self.canvas, item.drawing, width, height)

        self._caption = tk.Label(
            self.frame, text=item.display_label, font=LABEL_FONT, bg=CARD_BG, fg=COLORS["text"]
        )
        self._caption.pack(pady=(4, 0))

        self._badge = tk.Label(self.frame, font=SMALL_FONT, bg=CARD_BG)
        self._badge.pack()

        # 一律綁點擊；能不能選由畫面用 Core 的 vote_options 再判斷一次。
        for widget in (self.frame, self.canvas, self._caption, self._badge):
            widget.bind("<Button-1>", lambda _event: on_click())

        self.update(item)

    def update(self, item: VoteItem) -> None:
        """更新徽章與選取外框（畫作本身只在重建畫廊時重畫）。"""
        self._badge.config(
            text=self._badge_text(item),
            fg=COLORS["primary_text"] if item.selectable else MUTED,
        )
        cursor = "hand2" if item.selectable else "arrow"
        for widget in (self.frame, self.canvas):
            widget.config(cursor=cursor)
        self.set_selected(item.is_selected)

    @staticmethod
    def _badge_text(item: VoteItem) -> str:
        if item.is_safe:
            return tr("🛡 一定不是間諜")
        if not item.selectable:
            return tr("不可投")
        return tr("○ 點一下選這張")

    def set_selected(self, selected: bool) -> None:
        """選取中的卡片：粗外框、整張變色、徽章寫「✓ 已選這張」。"""
        bg = SELECTED_BG if selected else CARD_BG
        self.frame.config(
            bg=bg,
            highlightbackground=SELECTED if selected else BORDER,
            highlightthickness=4 if selected else 2,
        )
        self._caption.config(bg=bg, fg=COLORS["primary_text"] if selected else COLORS["text"])
        self._badge.config(bg=bg)
        if selected:
            self._badge.config(text=tr("✓ 已選這張"), fg=COLORS["primary_text"], font=LABEL_FONT)
        else:
            self._badge.config(font=SMALL_FONT)


class VotingScreen(tk.Frame):
    """Reveal & Voting 畫面。

    :param on_vote: 玩家按下「送出投票」時呼叫，參數是畫作編號（例如 ``D3``）。
        UI 主程式負責轉成 Core 的 ``CastVote(label=...)`` 放進 queue。
    :param on_abstain: 玩家按下「棄票」時呼叫，沒有參數。
        UI 主程式負責轉成 Core 的 ``CastVote(label=None)`` 放進 queue。
    """

    def __init__(
        self,
        master: tk.Misc,
        on_vote: Callable[[str], None],
        on_abstain: Callable[[], None],
    ) -> None:
        super().__init__(master, padx=PAD, pady=10, bg=BG)
        self._on_vote = on_vote
        self._on_abstain = on_abstain
        self._view: Any = None
        self._model: VotingModel | None = None
        self._state = VoteSelection()
        self._cards: dict[str, _Card] = {}
        self._gallery_key: tuple[tuple[str, Any], ...] | None = None
        self._vote_box_shown = False
        self._countdown = Countdown()
        self._tick_id: str | None = None

        self._timer_pill, self._timer = header_bar(self, tr("🗳  投票時間！"))
        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", pady=(SPACE["sm"] + 4, 0))
        self._message = tk.Label(
            row,
            font=font("heading"),
            bg=BG,
            fg=COLORS["text"],
            wraplength=440,
            justify="left",
            anchor="w",
        )
        self._message.pack(side="left", fill="x", expand=True)

        self._vote_box = tk.Frame(row, bg=BG)
        self._actions = tk.Frame(self._vote_box, bg=BG)
        self._submit_button = PillButton(
            self._actions, tr("先點一張畫作"), self._submit, size="lg", width=260
        )
        self._abstain_button = PillButton(
            self._actions, tr("棄票"), self._abstain, variant="ghost", size="lg", width=120
        )
        self._submit_button.pack(side="left", padx=(0, SPACE["sm"]))
        self._abstain_button.pack(side="left")
        self._actions.pack()

        self._gallery = tk.Frame(self, bg=BG)
        self._gallery.pack(pady=SPACE["sm"])

        # 卡片與單選共用同一個選取狀態，兩邊操作結果一致。
        self._choice = tk.StringVar(master=self, value="")
        self._choice.trace_add("write", self._on_choice_written)

    def show(self, view: Any) -> None:
        """依照新的 ``PlayerView`` 更新畫面。

        畫廊只在內容真的變了才重建（切換 ``REVEAL``／``VOTING`` 時保留同一份畫廊），
        投票區則依 Core 的 ``vote_state`` 顯示或收起。
        """
        self._view = view
        self._state.sync(view)
        model = voting_model(
            view,
            selected=self._state.selected,
            submitted=self._state.submitted,
            abstained=self._state.abstained,
        )
        self._model = model

        key = (getattr(view, "attempt_id", None), getattr(view, "phase", None))
        self._countdown.sync(key, getattr(view, "seconds_left", None))
        self._tick()

        self._sync_gallery(model)
        self._message.config(text=model.message)
        self._sync_vote_box(model)

    def destroy(self) -> None:
        self._cancel_tick()
        super().destroy()

    # ---------------------------------------------------------------- 內部

    def _sync_gallery(self, model: VotingModel) -> None:
        gallery_key = tuple((item.label, item.drawing) for item in model.items)
        if gallery_key != self._gallery_key:
            self._gallery_key = gallery_key
            for child in self._gallery.winfo_children():
                child.destroy()
            self._cards = {}
            columns, width, height = gallery_layout(len(model.items))
            for index, item in enumerate(model.items):
                card = _Card(
                    self._gallery,
                    item,
                    on_click=lambda label=item.label: self._select(label),
                    size=(width, height),
                )
                card.frame.grid(row=index // columns, column=index % columns, padx=6, pady=6)
                self._cards[item.label] = card
        else:
            for item in model.items:
                card = self._cards.get(item.label)
                if card is not None:
                    card.update(item)

    def _sync_vote_box(self, model: VotingModel) -> None:
        """投票區：Core 說能投才顯示，選項一律以 ``vote_options`` 為準。"""
        if not model.can_vote:
            self._vote_box.pack_forget()
            self._vote_box_shown = False
            return

        if not self._vote_box_shown:
            self._vote_box_shown = True
            self._vote_box.pack(side="right")

        current = model.selected or ""
        if self._choice.get() != current:
            self._choice.set(current)
        self._refresh_actions(model)

    def _refresh_actions(self, model: VotingModel) -> None:
        """送出鍵寫出要投給哪一張；沒選就提示先點畫作。"""
        chosen = next((i for i in model.items if i.label == model.selected), None)
        text = tr("🗳  投給 {label}", label=chosen.display_label) if chosen else tr("先點一張畫作")
        self._submit_button.config(state="normal" if model.can_submit else "disabled", text=text)
        self._abstain_button.config(state="normal" if model.can_abstain else "disabled")

    def _on_choice_written(self, *_args: object) -> None:
        label = self._choice.get()
        if label:
            self._select(label)

    def _select(self, label: str) -> None:
        """選一張畫：只更新外框與送出鍵，不重建畫廊。"""
        if self._view is None or self._model is None or not self._model.can_vote:
            return
        item = next((i for i in self._model.items if i.label == label), None)
        if item is None or not item.selectable or self._state.selected == label:
            return
        self._state.selected = label
        model = voting_model(
            self._view,
            selected=self._state.selected,
            submitted=self._state.submitted,
            abstained=self._state.abstained,
        )
        self._model = model
        for card_label, card in self._cards.items():
            card.set_selected(card_label == model.selected)
        self._refresh_actions(model)
        current = model.selected or ""
        if self._choice.get() != current:
            self._choice.set(current)

    def _submit(self) -> None:
        if self._model is None or not self._model.can_submit or self._state.selected is None:
            return
        label = self._state.selected
        self._state.submitted = True
        self._on_vote(label)
        if self._view is not None:
            self.show(self._view)

    def _abstain(self) -> None:
        """玩家按棄票：鎖住畫面並通知 Core（``CastVote(label=None)``）。"""
        if self._model is None or not self._model.can_abstain:
            return
        self._state.abstain()
        self._on_abstain()
        if self._view is not None:
            self.show(self._view)

    def _cancel_tick(self) -> None:
        if self._tick_id is not None:
            self.after_cancel(self._tick_id)
            self._tick_id = None

    def _tick(self) -> None:
        """更新倒數文字；歸零或沒有倒數就不再排下一次。"""
        self._cancel_tick()
        remaining = self._countdown.remaining()
        self._timer.config(text="" if remaining is None else f"⏱ {math.ceil(remaining)}")
        if remaining:
            self._tick_id = self.after(TICK_MS, self._tick)


if __name__ == "__main__":
    from pretend2paint.ui.preview_voting import main

    main()
