"""Pretend2Paint 的視覺設計系統：顏色、字體、間距與共用元件。

所有畫面都從這裡取色與元件，風格才會一致（docs/ui-redesign.md）。
只用 tkinter 內建功能，不新增套件（ADR 0006）。

預覽::

    uv run python -m pretend2paint.ui.theme
"""

from __future__ import annotations

import sys
import tkinter as tk
from tkinter import font as tkfont
from typing import Any

# ---------------------------------------------------------------- 顏色

COLORS: dict[str, str] = {
    # 品牌色
    "primary": "#2EA8F0",  # 天空藍：主要動作、標題列
    "primary_hover": "#1A93DB",
    "primary_shadow": "#1474B0",
    "primary_soft": "#E3F4FF",
    "primary_text": "#0F6AA8",
    "secondary": "#FFC93C",  # 黃：開始遊戲、完成等「派對感」動作
    "secondary_hover": "#FFBB12",
    "secondary_shadow": "#D99A00",
    "secondary_text": "#3D2A00",
    "accent": "#FF7A59",  # 珊瑚橘：強調、間諜揭曉
    "accent_hover": "#F2603D",
    "accent_shadow": "#C9472A",
    "accent_soft": "#FFE9E2",
    # 背景與表面
    "bg": "#EEF8FF",  # 柔和的淡藍背景
    "bg_blob_1": "#D6EFFF",
    "bg_blob_2": "#FFF1C9",
    "bg_blob_3": "#FFE1D8",
    "surface": "#FFFFFF",
    "surface_alt": "#F5FAFE",
    "border": "#CFE6F5",
    # 文字
    "text": "#16293A",
    "text_secondary": "#4F6577",
    "text_muted": "#93A6B5",
    "text_on_primary": "#FFFFFF",
    # 狀態
    "success": "#22B07D",
    "success_soft": "#DDF6EC",
    "warning": "#F59E0B",
    "warning_soft": "#FEF3C7",
    "error": "#E5484D",
    "error_soft": "#FDE4E4",
    # 停用
    "disabled": "#D5DEE6",
    "disabled_shadow": "#B8C5D0",
    "disabled_text": "#8496A6",
}

# ---------------------------------------------------------------- 字體與間距


def _font_family() -> str:
    if sys.platform == "win32":
        return "Microsoft JhengHei UI"
    if sys.platform == "darwin":
        return "PingFang TC"
    return "Noto Sans CJK TC"


FONT_FAMILY = _font_family()

TYPE_SCALE: dict[str, tuple[int, str]] = {
    "display": (40, "bold"),  # Logo
    "title": (24, "bold"),  # 畫面標題
    "heading": (18, "bold"),  # 卡片標題
    "button_lg": (17, "bold"),
    "button": (14, "bold"),
    "body": (14, "normal"),
    "body_bold": (14, "bold"),
    "caption": (12, "normal"),
}

SPACE = {"xs": 4, "sm": 8, "md": 16, "lg": 24, "xl": 40}
RADIUS = {"sm": 10, "md": 16, "lg": 22}


def font(style: str) -> tuple[str, int, str]:
    """依字級名稱回傳 tkinter 字體，例如 ``font("heading")``。"""
    size, weight = TYPE_SCALE[style]
    return (FONT_FAMILY, size, weight)


# ---------------------------------------------------------------- 圓角


def rounded_rect(
    canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float, r: float, **kwargs: Any
) -> int:
    """在 Canvas 上畫圓角矩形，回傳 item id。"""
    r = max(0.0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    points = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]  # fmt: skip
    return canvas.create_polygon(points, smooth=True, splinesteps=12, **kwargs)


# ---------------------------------------------------------------- 按鈕

BUTTON_VARIANTS: dict[str, dict[str, str]] = {
    "primary": {
        "bg": COLORS["primary"],
        "hover": COLORS["primary_hover"],
        "shadow": COLORS["primary_shadow"],
        "fg": COLORS["text_on_primary"],
    },
    "secondary": {
        "bg": COLORS["secondary"],
        "hover": COLORS["secondary_hover"],
        "shadow": COLORS["secondary_shadow"],
        "fg": COLORS["secondary_text"],
    },
    "accent": {
        "bg": COLORS["accent"],
        "hover": COLORS["accent_hover"],
        "shadow": COLORS["accent_shadow"],
        "fg": COLORS["text_on_primary"],
    },
    "ghost": {
        "bg": COLORS["surface"],
        "hover": COLORS["primary_soft"],
        "shadow": COLORS["border"],
        "fg": COLORS["primary_text"],
    },
}

BUTTON_SIZES: dict[str, tuple[str, int, int]] = {
    # 字級、左右內距、高度
    "lg": ("button_lg", 32, 58),
    "md": ("button", 22, 46),
    "sm": ("caption", 14, 34),
}

SHADOW = 4
"""按鈕下方立體陰影的厚度；按下時按鈕往下沉。"""


def parent_bg(master: tk.Misc) -> str:
    """取得父元件底色，讓圓角外的空白和背景一致。"""
    try:
        return str(master.cget("bg"))
    except tk.TclError:  # ttk 元件沒有 bg
        return COLORS["bg"]


class PillButton(tk.Canvas):
    """圓角、有立體陰影的遊戲風按鈕。

    參數與 ``FlatButton`` 類似：``command``、``invoke()``、``configure(state=, text=)``。

    :param variant: ``primary``（天空藍）、``secondary``（黃）、``accent``（珊瑚橘）、``ghost``（白底）。
    :param size: ``lg``、``md``、``sm``。
    :param width: 固定寬度（像素）；不給就依文字長度。
    """

    def __init__(
        self,
        master: tk.Misc,
        text: str,
        command: Any = None,
        *,
        variant: str = "primary",
        size: str = "md",
        width: int | None = None,
        bg: str | None = None,
    ) -> None:
        style, padx, height = BUTTON_SIZES[size]
        self._font = tkfont.Font(root=master, font=font(style))
        self._text = text
        self._padx = padx
        self._fixed_width = width
        self._colors = BUTTON_VARIANTS[variant]
        self._command = command
        self._state = "normal"
        self._hover = False
        self._pressed = False
        super().__init__(
            master,
            width=self._width(),
            height=height + SHADOW,
            bg=bg or parent_bg(master),
            highlightthickness=0,
            bd=0,
            cursor="hand2",
            takefocus=1,
        )
        self.bind("<Enter>", lambda _e: self._set(hover=True))
        self.bind("<Leave>", lambda _e: self._set(hover=False, pressed=False))
        self.bind("<ButtonPress-1>", lambda _e: self._set(pressed=True))
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Return>", lambda _e: self.invoke())
        self.bind("<space>", lambda _e: self.invoke())
        self._draw()

    def _width(self) -> int:
        return self._fixed_width or self._font.measure(self._text) + 2 * self._padx

    def _set(self, **changes: bool) -> None:
        self._hover = changes.get("hover", self._hover)
        self._pressed = changes.get("pressed", self._pressed)
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        w = int(self.winfo_width()) if self.winfo_ismapped() else int(self.cget("width"))
        h = int(self.cget("height"))
        disabled = self._state == "disabled"
        colors = self._colors
        face = COLORS["disabled"] if disabled else colors["hover"] if self._hover else colors["bg"]
        shadow = COLORS["disabled_shadow"] if disabled else colors["shadow"]
        fg = COLORS["disabled_text"] if disabled else colors["fg"]
        sink = SHADOW if self._pressed and not disabled else 0
        radius = (h - SHADOW) / 2
        rounded_rect(self, 1, SHADOW, w - 1, h - 1, radius, fill=shadow, outline="")
        rounded_rect(self, 1, sink, w - 1, h - 1 - SHADOW + sink, radius, fill=face, outline="")
        self.create_text(w / 2, (h - SHADOW) / 2 + sink, text=self._text, fill=fg, font=self._font)

    def _on_release(self, event: tk.Event[Any]) -> None:
        was_pressed = self._pressed
        self._set(pressed=False)
        inside = 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()
        if was_pressed and inside:
            self.invoke()

    def invoke(self) -> Any:
        """和 ``tk.Button.invoke()`` 一樣；停用時不做事。"""
        if self._state == "disabled" or self._command is None:
            return None
        return self._command()

    def configure(self, cnf: Any = None, **kwargs: Any) -> Any:
        redraw = False
        if "state" in kwargs:
            self._state = str(kwargs.pop("state"))
            kwargs["cursor"] = "arrow" if self._state == "disabled" else "hand2"
            redraw = True
        if "text" in kwargs:
            self._text = str(kwargs.pop("text"))
            kwargs["width"] = self._width()
            redraw = True
        if "command" in kwargs:
            self._command = kwargs.pop("command")
        result = super().configure(cnf, **kwargs) if cnf or kwargs else None
        if redraw:
            self._draw()
        return result

    config = configure

    def cget(self, key: str) -> Any:
        if key == "state":
            return self._state
        if key == "text":
            return self._text
        return super().cget(key)


# ---------------------------------------------------------------- 標題列

HEADER_H = 60


def header_bar(
    parent: tk.Misc,
    title: str,
    *,
    color: str = COLORS["primary"],
    pill_bg: str = COLORS["primary_soft"],
    pill_fg: str = COLORS["primary_text"],
) -> tuple[tk.Frame, tk.Label]:
    """圓角色塊標題列：左邊標題，右邊一個膠囊（通常放倒數）。

    回傳 ``(膠囊外框, 膠囊文字)``，畫面可以再改它們的文字與顏色。
    """
    bar = tk.Canvas(parent, height=HEADER_H, bg=parent_bg(parent), highlightthickness=0, bd=0)
    bar.pack(fill="x")
    title_label = tk.Label(bar, text=title, font=(FONT_FAMILY, 19, "bold"), bg=color, fg="#FFFFFF")
    pill = tk.Frame(bar, bg=pill_bg, padx=14, pady=4)
    pill_text = tk.Label(pill, text="", font=(FONT_FAMILY, 16, "bold"), bg=pill_bg, fg=pill_fg)
    pill_text.pack()
    title_item = bar.create_window(22, HEADER_H / 2, window=title_label, anchor="w")
    pill_item = bar.create_window(0, HEADER_H / 2, window=pill, anchor="e")

    def draw(_event: object = None) -> None:
        bar.delete("shape")
        w = bar.winfo_width()
        rounded_rect(bar, 0, 0, w, HEADER_H, 20, fill=color, outline="", tags="shape")
        bar.tag_lower("shape")
        bar.coords(title_item, 22, HEADER_H / 2)
        bar.coords(pill_item, w - 16, HEADER_H / 2)

    bar.bind("<Configure>", draw)
    return pill, pill_text


# ---------------------------------------------------------------- 卡片與輸入框


class RoundedCard(tk.Canvas):
    """白色圓角卡片。把內容放在 ``card.body`` 裡。

    :param center: True＝卡片撐滿分到的空間時，內容放在正中間（不拉寬）；
        搭配 ``pack(fill="both", expand=True)``，讓小內容的畫面也和其他畫面一樣大。
    """

    def __init__(
        self,
        master: tk.Misc,
        *,
        padding: int = SPACE["lg"],
        radius: int = RADIUS["lg"],
        fill: str = COLORS["surface"],
        bg: str | None = None,
        center: bool = False,
    ) -> None:
        super().__init__(master, bg=bg or parent_bg(master), highlightthickness=0, bd=0)
        self._center = center
        self._padding = padding
        self._radius = radius
        self._fill = fill
        self.body = tk.Frame(self, bg=fill)
        self._window = self.create_window(padding, padding, window=self.body, anchor="nw")
        self.body.bind("<Configure>", self._fit_to_body)
        self.bind("<Configure>", self._redraw)

    def _fit_to_body(self, _event: Any = None) -> None:
        p = self._padding
        self.configure(
            width=self.body.winfo_reqwidth() + 2 * p, height=self.body.winfo_reqheight() + 2 * p
        )

    def _redraw(self, _event: Any = None) -> None:
        self.delete("card")
        w, h = self.winfo_width(), self.winfo_height()
        rounded_rect(self, 2, 6, w - 2, h - 1, self._radius, fill=COLORS["border"], tags="card")
        rounded_rect(self, 2, 2, w - 2, h - 5, self._radius, fill=self._fill, tags="card")
        self.tag_lower("card")
        if self._center:
            self.itemconfigure(self._window, anchor="center")
            self.coords(self._window, w / 2, h / 2)
        else:
            self.itemconfigure(self._window, width=max(1, w - 2 * self._padding))


def styled_entry(master: tk.Misc, textvariable: tk.StringVar, **kwargs: Any) -> tk.Entry:
    """大字、淡色外框、聚焦時變主色的輸入框。"""
    entry = tk.Entry(
        master,
        textvariable=textvariable,
        font=font("body"),
        relief="flat",
        bg=COLORS["surface_alt"],
        fg=COLORS["text"],
        insertbackground=COLORS["primary"],
        highlightthickness=2,
        highlightbackground=COLORS["border"],
        highlightcolor=COLORS["primary"],
        **kwargs,
    )
    return entry


def label(master: tk.Misc, text: str = "", style: str = "body", **kwargs: Any) -> tk.Label:
    """用設計系統字級建立 Label；底色預設跟父元件一樣。"""
    kwargs.setdefault("bg", parent_bg(master))
    kwargs.setdefault("fg", COLORS["text"])
    return tk.Label(master, text=text, font=font(style), **kwargs)


def _preview() -> None:
    root = tk.Tk()
    root.title("Pretend2Paint 設計系統")
    root.configure(bg=COLORS["bg"], padx=30, pady=30)
    label(root, "Pretend2Paint 設計系統", "title").pack(anchor="w")
    row = tk.Frame(root, bg=COLORS["bg"])
    row.pack(anchor="w", pady=16)
    for variant in BUTTON_VARIANTS:
        PillButton(row, variant, lambda: None, variant=variant).pack(side="left", padx=6)
    off = PillButton(row, "停用", lambda: None)
    off.configure(state="disabled")
    off.pack(side="left", padx=6)
    card = RoundedCard(root)
    card.pack(anchor="w", fill="x")
    label(card.body, "卡片標題", "heading").pack(anchor="w")
    label(card.body, "內文字級 14，次要文字用 text_secondary。", fg=COLORS["text_secondary"]).pack(
        anchor="w"
    )
    root.mainloop()


if __name__ == "__main__":
    _preview()
