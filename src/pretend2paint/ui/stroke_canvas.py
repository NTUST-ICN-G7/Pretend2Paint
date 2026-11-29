"""把 ``common.types.Drawing``（筆畫）畫到畫布上（成員 C）。

刻意**不 import tkinter**：這裡只用 duck typing 呼叫 ``delete`` / ``create_line`` /
``create_text`` / ``create_oval``，所以可以在沒有螢幕的環境用假畫布測試。
``tk_voting.py`` 傳入真正的 ``tk.Canvas`` 即可。

座標與粗細都是 0～1 的比例，同一張畫在任何尺寸都長得一樣。
"""

from typing import Any, Protocol

from pretend2paint.common.types import Drawing

MUTED = "#94A3B8"
"""沒有筆畫時佔位文字的顏色。"""

DEFAULT_COLOR = "#1E293B"
"""筆畫沒給顏色時的預設值。"""

PLACEHOLDER_FONT = ("TkDefaultFont", 9)


class CanvasLike(Protocol):
    """``draw_drawing`` 需要的畫布介面；``tk.Canvas`` 剛好符合。"""

    def delete(self, *args: Any) -> None: ...

    def create_line(self, *args: Any, **kwargs: Any) -> Any: ...

    def create_text(self, *args: Any, **kwargs: Any) -> Any: ...

    def create_oval(self, *args: Any, **kwargs: Any) -> Any: ...


def draw_drawing(
    canvas: CanvasLike,
    drawing: Drawing | None,
    width: int,
    height: int,
    *,
    placeholder: str = "（空白）",
) -> None:
    """把一張畫作畫在 ``canvas`` 上，先清空畫布。

    :param canvas: 任何符合 ``CanvasLike`` 的畫布。
    :param drawing: 要畫的畫作；``None`` 或沒有筆畫時顯示佔位文字。
    :param width: 畫布寬度（像素），用來把 0～1 的 x 座標換算過去。
    :param height: 畫布高度（像素），用來把 0～1 的 y 座標換算過去。
    :param placeholder: 沒有筆畫時顯示的文字。
    """
    canvas.delete("all")
    strokes = tuple(getattr(drawing, "strokes", None) or ())
    if not strokes:
        canvas.create_text(
            width / 2,
            height / 2,
            text=placeholder,
            fill=MUTED,
            font=PLACEHOLDER_FONT,
        )
        return

    for stroke in strokes:
        points = tuple(getattr(stroke, "points", None) or ())
        color = getattr(stroke, "color", DEFAULT_COLOR)
        line_width = max(1, int(getattr(stroke, "width", 0.01) * width))
        coords = [value for x, y in points for value in (x * width, y * height)]

        if len(coords) >= 4:
            canvas.create_line(
                *coords,
                fill=color,
                width=line_width,
                capstyle="round",
                joinstyle="round",
            )
        elif len(coords) == 2:
            # 只有一個點：畫成小圓點，否則 tkinter 的 create_line 不會顯示任何東西。
            x, y = coords
            radius = line_width / 2
            canvas.create_oval(
                x - radius,
                y - radius,
                x + radius,
                y + radius,
                fill=color,
                outline=color,
            )
