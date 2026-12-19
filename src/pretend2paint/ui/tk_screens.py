"""成員 D 的 tkinter 畫面：Spy Guess、Round Result。

每個畫面都是一個 ``tk.Frame``，對外只有兩件事：

- ``show(view)``：收到 Core 的新 ``PlayerView`` 時呼叫，重畫畫面。
- 建構時傳入的 callback：玩家操作時呼叫，由 UI 主程式轉成 Core 的指令放進 queue。

畫面本身不碰 queue、不碰網路，也不判斷規則（ADR 0004、ui/AGENTS.md）。
顯示內容由 ``spy_guess.py``、``round_result.py`` 決定，這裡只負責排版；
顏色、字體與元件來自 ``theme.py``。

預覽（用假資料，不需要連線）::

    uv run python -m pretend2paint.ui.tk_screens
"""

import math
import tkinter as tk
from collections.abc import Callable, Sequence
from typing import Any

from pretend2paint.ui.countdown import Countdown
from pretend2paint.ui.i18n import tr
from pretend2paint.ui.round_result import (
    RoundResultModel,
    format_delta,
    format_total,
    round_result_model,
)
from pretend2paint.ui.spy_guess import GuessState, normalize_guess, spy_guess_model
from pretend2paint.ui.text_filter import guess_error
from pretend2paint.ui.theme import (
    COLORS,
    FONT_FAMILY,
    SPACE,
    PillButton,
    RoundedCard,
    font,
    header_bar,
    label,
    styled_entry,
)

TICK_MS = 200
MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}
NAME_LIMIT = 8
NOTE_WRAP = 90
CELL_PADX = 6


def _timer_text(remaining: float | None) -> str:
    return "" if remaining is None else f"⏱ {math.ceil(remaining)}"


class SpyGuessScreen(tk.Frame):
    """Spy Guess 畫面。

    :param on_guess: 間諜按下送出時呼叫，參數是整理過的答案文字。
        UI 主程式負責轉成 Core 的 ``GuessWord(text=...)`` 放進 queue。
    """

    def __init__(self, master: tk.Misc, on_guess: Callable[[str], None]) -> None:
        super().__init__(master, bg=COLORS["bg"], padx=SPACE["md"], pady=SPACE["md"])
        self._on_guess = on_guess
        self._state = GuessState()
        self._countdown = Countdown()
        self._tick_id: str | None = None
        self._view: Any = None

        _pill, self._timer = header_bar(
            self,
            tr("🕵️  間諜的最後機會：猜答案！"),
            color=COLORS["accent"],
            pill_bg=COLORS["accent_soft"],
            pill_fg=COLORS["accent_shadow"],
        )
        card = RoundedCard(self, padding=SPACE["lg"], center=True)
        card.pack(fill="both", expand=True, pady=(SPACE["md"], 0))
        body = card.body

        self._icon = label(body, "🔍", "title")
        self._icon.pack()
        self._message = label(body, "", "heading", wraplength=460, justify="center")
        self._message.pack(pady=(SPACE["sm"], SPACE["md"]))

        # 只有要猜的間諜看得到：提示、輸入框、送出
        self._form = tk.Frame(body, bg=COLORS["surface"])
        hint_box = tk.Frame(self._form, bg=COLORS["accent_soft"], padx=SPACE["lg"], pady=10)
        hint_box.pack(fill="x")
        label(hint_box, tr("你的提示"), "caption", fg=COLORS["accent_shadow"]).pack()
        self._hint = label(hint_box, "", "title", fg=COLORS["accent_shadow"])
        self._hint.pack()

        self._entry_var = tk.StringVar()
        self._entry_var.trace_add("write", lambda *_: self._refresh_button())
        self._entry = styled_entry(self._form, self._entry_var, width=22, justify="center")
        self._entry.configure(font=font("heading"))
        self._entry.bind("<Return>", lambda _event: self._submit())
        self._entry.pack(pady=(SPACE["md"], 0), ipady=8)
        self._error = label(self._form, "", "caption", fg=COLORS["error"])
        self._error.pack(pady=(SPACE["xs"], 0))
        self._button = PillButton(
            self._form, tr("✔  送出答案"), self._submit, variant="accent", size="lg", width=260
        )
        self._button.pack(pady=(SPACE["sm"], 0))

    def show(self, view: Any) -> None:
        """依照新的 ``PlayerView`` 重畫。"""
        self._view = view
        if self._state.sync(view):
            self._entry_var.set("")
        model = spy_guess_model(view, submitted=self._state.submitted)
        self._message.config(text=model.message)
        self._hint.config(text=model.hint or "")
        key = (getattr(view, "attempt_id", None), getattr(view, "phase", None))
        self._countdown.sync(key, getattr(view, "seconds_left", None))
        self._tick()
        state = "normal" if model.can_guess else "disabled"
        self._entry.config(state=state)
        if model.hint is None:
            self._icon.config(text="🔍")
            self._form.pack_forget()
        else:
            self._icon.config(text="🕵️")
            self._form.pack(fill="x")
        self._refresh_button()

    def destroy(self) -> None:
        self._cancel_tick()
        super().destroy()

    def _cancel_tick(self) -> None:
        if self._tick_id is not None:
            self.after_cancel(self._tick_id)
            self._tick_id = None

    def _tick(self) -> None:
        """更新倒數文字；歸零或沒有倒數就不再排下一次。"""
        self._cancel_tick()
        remaining = self._countdown.remaining()
        self._timer.config(text=_timer_text(remaining))
        if remaining:
            self._tick_id = self.after(TICK_MS, self._tick)

    def _refresh_button(self) -> None:
        can_guess = (
            self._view is not None
            and spy_guess_model(self._view, submitted=self._state.submitted).can_guess
        )
        self._error.config(text=guess_error(self._entry_var.get()) or "")
        has_text = normalize_guess(self._entry_var.get()) is not None
        self._button.config(state="normal" if can_guess and has_text else "disabled")

    def _submit(self) -> None:
        guess = normalize_guess(self._entry_var.get())
        if guess is None or self._state.submitted or self._view is None:
            return
        if not spy_guess_model(self._view).can_guess:
            return
        self._state.submitted = True
        self._on_guess(guess)
        self.show(self._view)


class RoundResultScreen(tk.Frame):
    """Round Result 畫面（含作廢局與遊戲結束的排名）。

    版面：標題列（結果＋第幾回合）→ 三張卡（間諜揭曉、畫作、分數或最終排名）→ 按鈕列。

    :param on_leave: 玩家按「離開房間」時呼叫。
    :param on_next_round: 開房者按「下一局」時呼叫，由 UI 主程式轉成 Core 的 ``NextRound()``。
    """

    def __init__(
        self,
        master: tk.Misc,
        on_leave: Callable[[], None],
        on_next_round: Callable[[], None],
    ) -> None:
        super().__init__(master, bg=COLORS["bg"], padx=SPACE["md"], pady=SPACE["md"])
        self._on_leave = on_leave
        self._on_next_round = on_next_round
        self._body = tk.Frame(self, bg=COLORS["bg"])
        self._body.pack(fill="both", expand=True)

    def show(self, view: Any) -> None:
        """依照新的 ``PlayerView`` 重畫。"""
        for child in self._body.winfo_children():
            child.destroy()
        model = round_result_model(view)
        body = self._body
        color = COLORS["text_muted"] if model.is_void else COLORS["primary"]
        _pill, heading = header_bar(body, f"🏁  {model.title}", color=color)
        heading.config(text=model.heading, font=font("body_bold"))

        cards = tk.Frame(body, bg=COLORS["bg"])
        cards.pack(fill="both", expand=True, pady=(SPACE["md"], 0))
        self._reveal_card(cards, model)
        if model.is_game_over and model.ranking:
            self._ranking_card(cards, model)
        elif model.scores:
            self._scores_card(cards, model)
        if not model.is_void and model.drawings:
            self._drawings_card(cards, model)

        self._footer(body, model)

    # ---------------------------------------------------------------- 三張卡

    def _reveal_card(self, parent: tk.Frame, model: RoundResultModel) -> None:
        """左邊：間諜揭曉（珊瑚橘）；作廢局改成灰色說明卡。"""
        fill = COLORS["surface_alt"] if model.is_void else COLORS["accent"]
        fg = COLORS["text_secondary"] if model.is_void else "#FFFFFF"
        card = RoundedCard(parent, padding=SPACE["md"], fill=fill)
        card.pack(side="left", fill="y", padx=(0, SPACE["md"]))
        body = card.body
        if model.is_void:
            label(body, "⚠️", "display", fg=fg).pack()
            label(body, tr("本局不計分"), "heading", fg=fg).pack(pady=(SPACE["sm"], 0))
            label(body, tr("等一下會重新開這一局"), "body", fg=fg).pack()
            return

        label(body, tr("🕵️  間諜是…"), "body_bold", fg=fg).pack(anchor="w")
        label(
            body,
            model.spy_name or "—",
            "title",
            fg=fg,
            wraplength=210,
            justify="left",
        ).pack(anchor="w", pady=(0, SPACE["sm"]))

        facts = tk.Frame(body, bg=COLORS["surface"], padx=SPACE["md"], pady=SPACE["sm"])
        facts.pack(fill="x")
        for name, value in ((tr("答案"), model.answer), (tr("間諜的提示"), model.hint)):
            if value:
                row = tk.Frame(facts, bg=COLORS["surface"])
                row.pack(fill="x")
                label(row, name, "caption", fg=COLORS["text_secondary"]).pack(
                    side="left", anchor="n"
                )
                label(row, value, "body_bold", wraplength=130, justify="right").pack(side="right")

        if model.spy_guess is not None:
            guess = tk.Frame(body, bg=fill)
            guess.pack(fill="x", pady=(SPACE["md"], 0))
            label(
                guess,
                tr("間諜猜：{guess}", guess=model.spy_guess),
                "body_bold",
                fg=fg,
                wraplength=210,
            ).pack(anchor="w")
            if model.guess_correct is not None:
                ok = model.guess_correct
                label(
                    guess,
                    tr("✓ 猜對了") if ok else tr("✗ 猜錯了"),
                    "body_bold",
                    bg=COLORS["success_soft"] if ok else COLORS["error_soft"],
                    fg=COLORS["success"] if ok else COLORS["error"],
                    padx=10,
                    pady=2,
                ).pack(anchor="w", pady=(SPACE["xs"], 0))

    def _drawings_card(self, parent: tk.Frame, model: RoundResultModel) -> None:
        """中間：每張畫作的作者與得票；間諜那張用淡珊瑚色標出來。"""
        card = RoundedCard(parent, padding=SPACE["md"])
        card.pack(side="left", fill="both", expand=True, padx=(0, SPACE["md"]))
        label(card.body, tr("🖼  畫作與得票"), "heading").pack(anchor="w", pady=(0, SPACE["sm"]))
        rows = [
            (
                (d.label, _short(d.author), str(d.votes), d.note),
                COLORS["accent_soft"] if tr("間諜") in d.note else None,
            )
            for d in model.drawings
        ]
        _table(
            card.body,
            (tr("畫作"), tr("作者"), tr("得票"), tr("備註")),
            rows,
            stretch=3,
            wrap={3: NOTE_WRAP},
        )

    def _scores_card(self, parent: tk.Frame, model: RoundResultModel) -> None:
        """右邊：本回合加減分與總分。"""
        card = RoundedCard(parent, padding=SPACE["md"])
        card.pack(side="right", fill="y")
        label(card.body, tr("⭐  分數"), "heading").pack(anchor="w", pady=(0, SPACE["sm"]))
        rows = [
            (
                (
                    _short(s.name) + (" ⚠" if s.removed else ""),
                    format_delta(s.delta),
                    format_total(s.total),
                ),
                None,
            )
            for s in model.scores
        ]
        colors = {i: _delta_color(s.delta) for i, s in enumerate(model.scores)}
        _table(
            card.body,
            (tr("玩家"), tr("本回合"), tr("總分")),
            rows,
            stretch=0,
            cell_colors=(1, colors),
        )
        self._removed(card.body, model)

    def _ranking_card(self, parent: tk.Frame, model: RoundResultModel) -> None:
        """遊戲結束：最終排名，前三名有獎牌。"""
        card = RoundedCard(parent, padding=SPACE["md"])
        card.pack(side="right", fill="y")
        label(card.body, f"🏆  {model.ranking_title}", "heading").pack(
            anchor="w", pady=(0, SPACE["sm"])
        )
        deltas = {s.name: s.delta for s in model.scores}
        rows = []
        colors = {}
        for i, (rank, name, score) in enumerate(model.ranking):
            delta = deltas.get(name)
            rows.append(
                (
                    (
                        MEDALS.get(rank, str(rank)),
                        _short(name),
                        str(score),
                        "" if delta is None else format_delta(delta),
                    ),
                    COLORS["warning_soft"] if rank == 1 else None,
                )
            )
            colors[i] = _delta_color(delta or 0)
        _table(
            card.body,
            (tr("名次"), tr("玩家"), tr("總分"), tr("本回合")),
            rows,
            stretch=1,
            cell_colors=(3, colors),
        )
        self._removed(card.body, model)

    @staticmethod
    def _removed(parent: tk.Misc, model: RoundResultModel) -> None:
        for name in model.removed_names:
            label(
                parent,
                tr("⚠ {name} 已被移出本場遊戲", name=name),
                "caption",
                bg=COLORS["error_soft"],
                fg=COLORS["error"],
                padx=8,
                wraplength=220,
                justify="left",
                pady=2,
            ).pack(anchor="w", fill="x", pady=(SPACE["sm"], 0))

    # ---------------------------------------------------------------- 按鈕列

    def _footer(self, parent: tk.Frame, model: RoundResultModel) -> None:
        footer = tk.Frame(parent, bg=COLORS["bg"])
        footer.pack(fill="x", pady=(SPACE["sm"], 0))
        if model.is_game_over:
            leave_text = tr("🏠  回主選單")
            status = tr("遊戲結束，謝謝遊玩！")
        else:
            leave_text = tr("離開房間")
            status = "" if model.can_next_round else tr("等待房主開始下一局……")
        if not model.is_game_over and model.can_next_round:
            PillButton(
                footer,
                tr("▶  下一局"),
                self._on_next_round,
                variant="secondary",
                size="lg",
                width=220,
            ).pack(side="right")
        PillButton(footer, leave_text, self._on_leave, variant="ghost", size="lg", width=170).pack(
            side="right", padx=(0, SPACE["sm"])
        )
        label(footer, status, "body_bold", fg=COLORS["text_secondary"]).pack(side="left")


def _short(name: str, limit: int = NAME_LIMIT) -> str:
    """表格裡的名字太長就截斷，避免把三張卡撐出視窗。"""
    return name if len(name) <= limit else name[: limit - 1] + "…"


def _delta_color(delta: int) -> str:
    if delta > 0:
        return COLORS["success"]
    if delta < 0:
        return COLORS["error"]
    return COLORS["text_muted"]


def _table(
    master: tk.Misc,
    header: tuple[str, ...],
    rows: Sequence[tuple[tuple[str, ...], str | None]],
    *,
    stretch: int,
    cell_colors: tuple[int, dict[int, str]] | None = None,
    wrap: dict[int, int] | None = None,
) -> None:
    """簡單表格：淡色表頭，隔行底色。

    :param rows: 每列是 ``(各欄文字, 整列底色或 None)``。
    :param stretch: 哪一欄要撐開吃掉多出來的寬度。
    :param cell_colors: ``(欄號, {列號: 文字顏色})``，例如加減分用綠／紅。
    :param wrap: ``{欄號: 換行寬度}``，太長的欄位自動換行。
    """
    grid = tk.Frame(master, bg=COLORS["surface"])
    grid.pack(fill="x")
    grid.grid_columnconfigure(stretch, weight=1)
    for col, text in enumerate(header):
        tk.Label(
            grid,
            text=text,
            font=font("caption"),
            bg=COLORS["primary_soft"],
            fg=COLORS["primary_text"],
            anchor="w",
            padx=CELL_PADX,
            pady=1,
        ).grid(row=0, column=col, sticky="nsew")
    color_col, colors = cell_colors or (-1, {})
    size = 13 if len(rows) <= 6 else 12
    for index, (cells, row_bg) in enumerate(rows):
        bg = row_bg or (COLORS["surface_alt"] if index % 2 else COLORS["surface"])
        for col, text in enumerate(cells):
            fg = colors.get(index, COLORS["text"]) if col == color_col else COLORS["text"]
            tk.Label(
                grid,
                text=text,
                font=(FONT_FAMILY, size, "bold" if col == color_col else "normal"),
                bg=bg,
                fg=fg,
                anchor="w",
                justify="left",
                wraplength=(wrap or {}).get(col, 0),
                padx=CELL_PADX,
            ).grid(row=index + 1, column=col, sticky="nsew")


if __name__ == "__main__":
    from pretend2paint.ui.preview import main

    main()
