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

import tkinter as tk
from collections.abc import Callable
from typing import Any

from pretend2paint.ui.canvas_widget import primary_button, secondary_button
from pretend2paint.ui.countdown import Countdown, format_seconds
from pretend2paint.ui.stroke_canvas import draw_drawing
from pretend2paint.ui.voting import VoteItem, VoteSelection, VotingModel, voting_model

PAD = 12
TICK_MS = 200
THUMB_W = 180
THUMB_H = 135
COLUMNS = 3

BG = "#EEF2F7"
CARD_BG = "#FFFFFF"
BORDER = "#CBD5E1"
SELECTED = "#4F46E5"
SELECTED_BG = "#E0E7FF"
MUTED = "#94A3B8"

HEADING_FONT = ("TkDefaultFont", 14, "bold")
LABEL_FONT = ("TkDefaultFont", 12, "bold")
SMALL_FONT = ("TkDefaultFont", 9)


class _Card:
    """畫廊上的一張畫：縮圖、匿名編號、狀態徽章。"""

    def __init__(self, master: tk.Misc, item: VoteItem, on_click: Callable[[], None]) -> None:
        self.frame = tk.Frame(
            master,
            bg=CARD_BG,
            padx=6,
            pady=6,
            highlightthickness=2,
            highlightbackground=BORDER,
        )
        self.canvas = tk.Canvas(
            self.frame, width=THUMB_W, height=THUMB_H, bg=CARD_BG, highlightthickness=0
        )
        self.canvas.pack()
        draw_drawing(self.canvas, item.drawing, THUMB_W, THUMB_H)

        self._caption = tk.Label(self.frame, text=item.display_label, font=LABEL_FONT, bg=CARD_BG)
        self._caption.pack()

        self._badge = tk.Label(self.frame, font=SMALL_FONT, bg=CARD_BG)
        self._badge.pack()

        # 一律綁點擊；能不能選由畫面用 Core 的 vote_options 再判斷一次。
        for widget in (self.frame, self.canvas, self._caption, self._badge):
            widget.bind("<Button-1>", lambda _event: on_click())

        self.update(item)

    def update(self, item: VoteItem) -> None:
        """更新徽章與選取外框（畫作本身只在重建畫廊時重畫）。"""
        self._badge.config(text=self._badge_text(item), fg=SELECTED if item.selectable else MUTED)
        self.frame.config(cursor="hand2" if item.selectable else "arrow")
        self.set_selected(item.is_selected)

    @staticmethod
    def _badge_text(item: VoteItem) -> str:
        if item.is_safe:
            return "一定不是間諜（不可投）"
        if not item.selectable:
            return "不可投"
        return "點一下選這張"

    def set_selected(self, selected: bool) -> None:
        """選取中的卡片：粗外框、整張變色、徽章寫「✓ 已選這張」。"""
        bg = SELECTED_BG if selected else CARD_BG
        self.frame.config(
            bg=bg,
            highlightbackground=SELECTED if selected else BORDER,
            highlightthickness=4 if selected else 2,
        )
        self._caption.config(bg=bg, fg=SELECTED if selected else "#0F172A")
        self._badge.config(bg=bg)
        if selected:
            self._badge.config(text="✓ 已選這張", fg=SELECTED, font=LABEL_FONT)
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
        super().__init__(master, padx=PAD, pady=PAD, bg=BG)
        self._on_vote = on_vote
        self._on_abstain = on_abstain
        self._view: Any = None
        self._model: VotingModel | None = None
        self._state = VoteSelection()
        self._cards: dict[str, _Card] = {}
        self._gallery_key: tuple[tuple[str, Any], ...] | None = None
        self._radios_key: tuple[Any, ...] | None = None
        self._vote_box_shown = False
        self._countdown = Countdown()
        self._tick_id: str | None = None

        self._message = tk.Label(self, font=HEADING_FONT, bg=BG, wraplength=560, justify="center")
        self._message.pack(pady=(0, 4))
        self._timer = tk.Label(self, bg=BG)
        self._timer.pack()

        self._gallery = tk.Frame(self, bg=BG)
        self._gallery.pack(pady=PAD)

        self._vote_box = tk.Frame(self, bg=BG)
        tk.Label(
            self._vote_box,
            text="投票：你認為哪一張是間諜畫的？",
            font=LABEL_FONT,
            bg=BG,
        ).pack(pady=(0, 4))
        self._radio_frame = tk.Frame(self._vote_box, bg=BG)
        self._radio_frame.pack()
        self._actions = tk.Frame(self._vote_box, bg=BG)
        self._submit_button = primary_button(self._actions, "送出投票", self._submit)
        self._abstain_button = secondary_button(self._actions, "棄票", self._abstain)
        self._submit_button.pack(side="left", padx=(0, 8))
        self._abstain_button.pack(side="left")
        self._actions.pack(pady=(PAD, 0))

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
            for index, item in enumerate(model.items):
                card = _Card(
                    self._gallery, item, on_click=lambda label=item.label: self._select(label)
                )
                card.frame.grid(row=index // COLUMNS, column=index % COLUMNS, padx=6, pady=6)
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
            self._radios_key = None
            return

        radios_key = tuple((i.label, i.display_label, i.selectable) for i in model.items)
        if radios_key != self._radios_key:
            self._radios_key = radios_key
            for child in self._radio_frame.winfo_children():
                child.destroy()
            for item in model.items:
                tk.Radiobutton(
                    self._radio_frame,
                    text=self._radio_text(item),
                    value=item.label,
                    variable=self._choice,
                    state="normal" if item.selectable else "disabled",
                    anchor="w",
                    bg=BG,
                ).pack(fill="x")
        if not self._vote_box_shown:
            self._vote_box_shown = True
            self._vote_box.pack(pady=(0, PAD))

        current = model.selected or ""
        if self._choice.get() != current:
            self._choice.set(current)
        self._submit_button.config(state="normal" if model.can_submit else "disabled")
        self._abstain_button.config(state="normal" if model.can_abstain else "disabled")

    @staticmethod
    def _radio_text(item: VoteItem) -> str:
        if item.is_safe:
            return f"畫作 {item.display_label}（已標記，不可投）"
        if not item.selectable:
            return f"畫作 {item.display_label}（不可投）"
        return f"畫作 {item.display_label}"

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
        self._submit_button.config(state="normal" if model.can_submit else "disabled")
        self._abstain_button.config(state="normal" if model.can_abstain else "disabled")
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
        self._timer.config(text=format_seconds(remaining))
        if remaining:
            self._tick_id = self.after(TICK_MS, self._tick)


if __name__ == "__main__":
    from pretend2paint.ui.preview_voting import main

    main()
