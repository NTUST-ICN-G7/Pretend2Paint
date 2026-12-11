"""等待畫面：等別人畫完、等 Core 進下一個階段時顯示。

文字由 ``app_logic.waiting_text()`` 決定；第一段是狀態，
空一行後如果有「你的題目：…」或「你的提示：…」，就放在下面的淡色卡片裡。

預覽::

    uv run python -m pretend2paint.ui.waiting_screen
"""

import tkinter as tk

from pretend2paint.ui.i18n import tr
from pretend2paint.ui.theme import COLORS, SPACE, RoundedCard, header_bar, label

DOT_MS = 350
DOT_COLORS = (COLORS["primary"], COLORS["secondary"], COLORS["accent"])


def split_waiting_text(text: str) -> tuple[str, str | None, str | None]:
    """把等待文字拆成 ``(狀態, 題目標籤, 題目)``；沒有題目時後兩個是 None。"""
    message, _, extra = text.partition("\n\n")
    name, sep, value = extra.partition("：")
    if not sep:
        name, sep, value = extra.partition(": ")
    if not sep or not value:
        return text, None, None
    return message, name, value


class WaitingScreen(tk.Frame):
    """標題列加上撐滿視窗的等待卡片，三顆彩色圓點輪流跳動。"""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, bg=COLORS["bg"], padx=SPACE["md"], pady=SPACE["md"])
        _pill, pill_text = header_bar(self, tr("⏳  請稍候"))
        pill_text.config(text="🎨 Pretend2Paint")
        card = RoundedCard(self, padding=SPACE["xl"], center=True)
        card.pack(fill="both", expand=True, pady=(SPACE["md"], 0))
        body = card.body
        self._dots = tk.Canvas(body, width=120, height=40, bg=COLORS["surface"],
                               highlightthickness=0)  # fmt: skip
        self._dots.pack()
        self._step = 0
        self._after_id: str | None = None
        self._message = label(body, "", "heading", wraplength=460, justify="center")
        self._message.pack(pady=(SPACE["md"], 0))
        self._prompt = tk.Frame(body, bg=COLORS["primary_soft"], padx=SPACE["xl"],
                                pady=SPACE["sm"])  # fmt: skip
        self._prompt_name = label(self._prompt, "", "caption", fg=COLORS["primary_text"])
        self._prompt_name.pack()
        self._prompt_value = label(self._prompt, "", "title", wraplength=420)
        self._prompt_value.pack()
        self.bind("<Map>", lambda _e: self._start())
        self.bind("<Unmap>", lambda _e: self._stop())

    def set_text(self, text: str) -> None:
        message, name, value = split_waiting_text(text)
        self._message.config(text=message)
        if name is None:
            self._prompt.pack_forget()
            return
        spy = name == tr("你的提示")
        bg = COLORS["accent_soft"] if spy else COLORS["primary_soft"]
        fg = COLORS["accent_shadow"] if spy else COLORS["primary_text"]
        for widget in (self._prompt, self._prompt_name, self._prompt_value):
            widget.config(bg=bg)
        self._prompt_name.config(text=name, fg=fg)
        self._prompt_value.config(text=value)
        self._prompt.pack(pady=(SPACE["md"], 0))

    # ---------------------------------------------------------------- 跳動圓點

    def _draw(self) -> None:
        self._dots.delete("all")
        for i, color in enumerate(DOT_COLORS):
            lift = 10 if i == self._step % 3 else 0
            x = 24 + i * 36
            self._dots.create_oval(x - 10, 18 - lift, x + 10, 38 - lift, fill=color, outline="")

    def _start(self) -> None:
        if self._after_id is None:
            self._tick()

    def _tick(self) -> None:
        self._draw()
        self._step += 1
        self._after_id = self.after(DOT_MS, self._tick)

    def _stop(self) -> None:
        if self._after_id is not None:
            self.after_cancel(self._after_id)
            self._after_id = None

    def destroy(self) -> None:
        self._stop()
        super().destroy()


def _main() -> None:
    root = tk.Tk()
    root.geometry("960x611")
    screen = WaitingScreen(root)
    screen.pack(fill="both", expand=True)
    screen.set_text("已交出畫作，等待其他玩家……\n\n你的題目：長頸鹿")
    root.mainloop()


if __name__ == "__main__":
    _main()
