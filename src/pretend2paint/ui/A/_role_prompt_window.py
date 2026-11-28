"""Tkinter Role & Prompt screen prototype."""

import tkinter as tk
from tkinter import ttk

from pretend2paint.common.types import Role
from pretend2paint.ui.A._presentation import _build_role_prompt_view


class _RolePromptScreen(ttk.Frame):
    """Display only the role-specific prompt for the current player."""

    def __init__(
        self,
        parent: tk.Misc,
        round_number: int,
        role: Role,
        *,
        answer: str | None = None,
        hint: str | None = None,
    ) -> None:
        super().__init__(parent, padding=24)
        view = _build_role_prompt_view(role, answer=answer, hint=hint)

        ttk.Label(self, text="Pretend2Paint", font=("TkDefaultFont", 18, "bold")).pack(pady=(0, 12))
        ttk.Label(self, text=f"第 {round_number} 回合").pack(pady=(0, 8))
        ttk.Label(self, text=view.role_label, font=("TkDefaultFont", 14, "bold")).pack(pady=(0, 16))
        ttk.Label(self, text=view.prompt_label).pack()
        ttk.Label(
            self,
            text=view.prompt_text,
            font=("TkDefaultFont", 20, "bold"),
            wraplength=360,
        ).pack(pady=(4, 20))
        ttk.Label(self, text="等待 Core 通知進入畫圖階段。").pack()


def _main() -> None:
    """Open the standalone Role & Prompt screen prototype."""
    root = tk.Tk()
    root.title("Pretend2Paint - Role & Prompt Prototype")
    root.resizable(False, False)

    _RolePromptScreen(
        root,
        round_number=1,
        role=Role.CIVILIAN,
        answer="西瓜",
    ).pack()
    root.mainloop()


if __name__ == "__main__":
    _main()
