"""角色與題目畫面：告訴玩家這一局的身分，以及自己看得到的題目或提示。

顯示內容由 ``_presentation.py`` 決定（一般玩家只拿到答案、間諜只拿到提示）；
畫面樣式來自 ``theme.py``。

預覽::

    uv run python -m pretend2paint.ui._role_prompt_window
"""

import tkinter as tk

from pretend2paint.common.types import Role
from pretend2paint.ui._presentation import _build_role_prompt_view
from pretend2paint.ui.i18n import tr
from pretend2paint.ui.theme import COLORS, FONT_FAMILY, SPACE, RoundedCard, header_bar, label

_ROLE_STYLE = {
    # 角色 → (圖示, 主色, 淡色, 深色文字, 說明)
    Role.CIVILIAN: (
        "🎨",
        COLORS["primary"],
        COLORS["primary_soft"],
        COLORS["primary_text"],
        "把題目畫出來，但別畫得太明顯——小心間諜在偷看！",
    ),
    Role.SPY: (
        "🕵️",
        COLORS["accent"],
        COLORS["accent_soft"],
        COLORS["accent_shadow"],
        "你不知道答案。看提示和別人的畫，畫一張混得進去的圖！",
    ),
}


class _RolePromptScreen(tk.Frame):
    """只顯示這位玩家自己可以看的角色與題目。"""

    def __init__(
        self,
        parent: tk.Misc,
        round_number: int,
        role: Role,
        *,
        answer: str | None = None,
        hint: str | None = None,
    ) -> None:
        super().__init__(parent, bg=COLORS["bg"], padx=SPACE["md"], pady=SPACE["md"])
        view = _build_role_prompt_view(role, answer=answer, hint=hint)
        icon, color, soft, dark, tip = _ROLE_STYLE[role]

        _pill, pill_text = header_bar(
            self, tr("{icon}  你的身分", icon=icon), color=color, pill_bg=soft, pill_fg=dark
        )
        pill_text.config(text=tr("第 {n} 回合", n=round_number))
        card = RoundedCard(self, padding=SPACE["lg"], center=True)
        card.pack(fill="both", expand=True, pady=(SPACE["md"], 0))
        body = card.body

        badge = tk.Canvas(body, width=110, height=110, bg=COLORS["surface"], highlightthickness=0)
        badge.create_oval(6, 6, 104, 104, fill=color, outline=soft, width=6)
        badge.create_text(55, 55, text=icon, font=(FONT_FAMILY, 42))
        badge.pack(pady=(0, SPACE["sm"]))

        label(body, tr("你這一局是"), "body", fg=COLORS["text_secondary"]).pack()
        label(body, view.role_label, "title", fg=dark).pack()

        prompt = tk.Frame(body, bg=soft, padx=SPACE["xl"], pady=SPACE["sm"])
        prompt.pack(fill="x", pady=(SPACE["md"], SPACE["md"]))
        title = tr("你的題目") if role is Role.CIVILIAN else tr("你的提示")
        label(prompt, title, "caption", fg=dark).pack()
        label(
            prompt,
            view.prompt_text,
            "title",
            fg=COLORS["text"],
            wraplength=380,
            justify="center",
        ).pack()

        label(body, tr(tip), "body", fg=COLORS["text_secondary"], wraplength=400).pack()
        label(body, tr("馬上開始畫圖……"), "caption", fg=COLORS["text_muted"]).pack(
            pady=(SPACE["sm"], 0)
        )


def _main() -> None:
    """單獨打開角色畫面預覽（假資料）。"""
    root = tk.Tk()
    root.title("Pretend2Paint - 角色與題目")
    root.geometry("960x611")
    root.configure(bg=COLORS["bg"])
    row = tk.Frame(root, bg=COLORS["bg"])
    row.pack(fill="both", expand=True)
    _RolePromptScreen(row, 1, Role.CIVILIAN, answer="西瓜").pack(
        side="left", fill="both", expand=True
    )
    _RolePromptScreen(row, 1, Role.SPY, hint="兩個字的夏天水果").pack(
        side="left", fill="both", expand=True
    )
    root.mainloop()


if __name__ == "__main__":
    _main()
