"""設定視窗：目前只有「語言」。

從 Main Menu 右上角的「⚙ 設定」打開。選了不同語言就關閉視窗並呼叫 ``on_language``，
由主程式存檔並重建畫面（``app.py``）。

預覽::

    uv run python -m pretend2paint.ui.settings_dialog
"""

import tkinter as tk
from collections.abc import Callable

from pretend2paint.ui.i18n import LANGUAGES, get_language, tr
from pretend2paint.ui.theme import COLORS, SPACE, PillButton, RoundedCard, label


class SettingsDialog(tk.Toplevel):
    """小型設定視窗（強制回應）；語言按鈕中，目前的語言是天空藍。

    :param on_language: 選了和目前不同的語言時呼叫，參數是語言代碼（``zh``／``en``）。
    """

    def __init__(self, master: tk.Misc, on_language: Callable[[str], None]) -> None:
        super().__init__(master, bg=COLORS["bg"], padx=SPACE["md"], pady=SPACE["md"])
        self._on_language = on_language
        self.title(tr("設定"))
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())

        card = RoundedCard(self, padding=SPACE["lg"])
        card.pack(fill="both", expand=True)
        body = card.body
        label(body, tr("⚙  設定"), "title").pack(anchor="w")
        label(body, tr("語言") + " / Language", "body_bold", fg=COLORS["text_secondary"]).pack(
            anchor="w", pady=(SPACE["md"], SPACE["sm"])
        )
        row = tk.Frame(body, bg=COLORS["surface"])
        row.pack(anchor="w")
        self.buttons: dict[str, PillButton] = {}
        for code, name in LANGUAGES.items():
            current = code == get_language()
            button = PillButton(
                row,
                ("✓ " if current else "") + name,
                lambda c=code: self._choose(c),
                variant="primary" if current else "ghost",
                width=150,
            )
            button.pack(side="left", padx=(0, SPACE["sm"]))
            self.buttons[code] = button
        PillButton(body, tr("完成"), self.destroy, variant="secondary", width=120).pack(
            anchor="e", pady=(SPACE["lg"], 0)
        )
        self.bind("<Escape>", lambda _e: self.destroy())
        self.after_idle(self._grab)

    def _grab(self) -> None:
        try:
            self.grab_set()
            self.focus_set()
        except tk.TclError:  # 視窗還沒顯示時抓不到焦點，不影響使用
            pass

    def _choose(self, code: str) -> None:
        changed = code != get_language()
        self.destroy()
        if changed:
            self._on_language(code)


def _main() -> None:
    root = tk.Tk()
    root.geometry("400x200")
    tk.Button(root, text="Open", command=lambda: SettingsDialog(root, print)).pack(pady=40)
    root.mainloop()


if __name__ == "__main__":
    _main()
