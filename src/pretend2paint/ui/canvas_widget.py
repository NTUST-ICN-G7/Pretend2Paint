"""Styled zero-dependency Tkinter drawing canvas, preview, and UI theme helpers."""

from __future__ import annotations

import base64
import struct
import tkinter as tk
import zlib
from typing import Any

from pretend2paint.ui.bucket_fill import CELL, flood_fill
from pretend2paint.ui.i18n import tr
from pretend2paint.ui.theme import COLORS, FONT_FAMILY

# 舊的顏色名稱保留給既有畫面使用，數值改指向 theme.py 的設計系統。
THEME: dict[str, str] = {
    "bg": COLORS["bg"],
    "surface": COLORS["surface"],
    "surface_alt": COLORS["surface_alt"],
    "border": COLORS["border"],
    "border_light": "#E4F0F8",
    "primary": COLORS["primary"],
    "primary_hover": COLORS["primary_hover"],
    "primary_soft": COLORS["primary_soft"],
    "primary_text": COLORS["primary_text"],
    "spy": COLORS["accent"],
    "spy_hover": COLORS["accent_hover"],
    "spy_soft": COLORS["accent_soft"],
    "spy_text": "#B23A1E",
    "danger": COLORS["error"],
    "danger_hover": "#C93A3F",
    "danger_soft": COLORS["error_soft"],
    "danger_text": "#A3262B",
    "success": COLORS["success"],
    "success_soft": COLORS["success_soft"],
    "success_text": "#13734F",
    "warning": COLORS["warning"],
    "warning_soft": COLORS["warning_soft"],
    "warning_text": "#92400E",
    "text": COLORS["text"],
    "text_secondary": COLORS["text_secondary"],
    "text_muted": COLORS["text_muted"],
    "disabled_bg": COLORS["disabled"],
    "disabled_fg": COLORS["disabled_text"],
    "dark_bar": COLORS["text"],
    "dark_btn": "#243B50",
    "dark_btn_hover": "#33506A",
}

DEFAULT_CANVAS_WIDTH = 480
DEFAULT_CANVAS_HEIGHT = 360

PALETTE_COLORS: tuple[str, ...] = (
    "#111827",  # Ink black
    "#64748B",  # Slate grey
    "#EF4444",  # Coral red
    "#F97316",  # Tangerine
    "#FACC15",  # Sun yellow
    "#22C55E",  # Emerald
    "#14B8A6",  # Teal
    "#3B82F6",  # Sky blue
    "#6366F1",  # Indigo
    "#A855F7",  # Violet
    "#EC4899",  # Pink
    "#92400E",  # Warm brown
)

SWATCH = 30
"""色盤與筆刷按鈕的大小（像素）。"""

BRUSH_SIZES: tuple[tuple[str, int], ...] = (
    ("細", 3),
    ("中", 6),
    ("粗", 11),
    ("極粗", 18),
)


UI_FONT_FAMILY = FONT_FAMILY


def ui_font(size: int, weight: str = "normal") -> tuple[str, int, str]:
    """Return a clean cross-platform font tuple."""
    return (UI_FONT_FAMILY, size, weight)


def make_card(master: tk.Misc, *, padx: int = 16, pady: int = 14) -> tk.Frame:
    """Create a white elevated card frame with subtle border."""
    return tk.Frame(
        master,
        bg=THEME["surface"],
        highlightbackground=THEME["border"],
        highlightthickness=1,
        padx=padx,
        pady=pady,
    )


class FlatButton(tk.Label):
    """在 macOS 也看得到底色的按鈕。

    macOS 的 ``tk.Button`` 會忽略 ``bg``，自訂底色加白字會變成灰底白字；
    這裡用 Label 畫按鈕，參數與 ``tk.Button`` 相同，另外支援 ``command`` 與 ``invoke()``。
    """

    def __init__(
        self,
        master: tk.Misc,
        *,
        command: Any = None,
        disabled_bg: str | None = None,
        **kwargs: Any,
    ) -> None:
        kwargs.setdefault("cursor", "hand2")
        kwargs.setdefault("disabledforeground", THEME["disabled_fg"])
        super().__init__(master, **kwargs)
        self._command = command
        self._disabled_bg = disabled_bg
        self._enabled_bg = str(self.cget("bg"))
        self.bind("<ButtonRelease-1>", self._on_click, add="+")

    def configure(self, cnf: Any = None, **kwargs: Any) -> Any:
        if "command" in kwargs:
            self._command = kwargs.pop("command")
        state = kwargs.get("state")
        if state is not None:
            disabled = state == "disabled"
            kwargs.setdefault("cursor", "arrow" if disabled else "hand2")
            if self._disabled_bg is not None:
                kwargs.setdefault("bg", self._disabled_bg if disabled else self._enabled_bg)
        elif "bg" in kwargs and str(self.cget("state")) != "disabled":
            self._enabled_bg = kwargs["bg"]
        return super().configure(cnf, **kwargs)

    config = configure

    def invoke(self) -> Any:
        """和 ``tk.Button.invoke()`` 一樣；停用時不做事。"""
        if str(self.cget("state")) == "disabled" or self._command is None:
            return None
        return self._command()

    def _on_click(self, event: tk.Event[Any]) -> None:
        inside = 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()
        if inside:
            self.invoke()


def primary_button(
    master: tk.Misc,
    text: str,
    command: Any,
    *,
    color: str = THEME["primary"],
    hover: str = THEME["primary_hover"],
) -> FlatButton:
    """主要動作（送出、下一局）：有底色、白字，停用時變灰。"""
    button = FlatButton(
        master,
        text=text,
        command=command,
        bg=color,
        fg="#FFFFFF",
        font=ui_font(12, "bold"),
        padx=18,
        pady=8,
        disabled_bg=THEME["disabled_bg"],
    )
    bind_hover(button, color, hover)
    return button


def secondary_button(master: tk.Misc, text: str, command: Any) -> FlatButton:
    """次要動作（棄票、離開）：白底、深色字、細外框。"""
    button = FlatButton(
        master,
        text=text,
        command=command,
        bg=THEME["surface"],
        fg=THEME["text"],
        font=ui_font(11),
        padx=14,
        pady=7,
        highlightthickness=1,
        highlightbackground=THEME["border"],
        disabled_bg=THEME["surface_alt"],
    )
    bind_hover(button, THEME["surface"], THEME["surface_alt"])
    return button


def bind_hover(widget: tk.Widget, normal_bg: str, hover_bg: str) -> None:
    """Attach hover background transition that respects disabled state."""

    def _on_enter(_event: tk.Event[Any]) -> None:
        if str(widget.cget("state")) != "disabled":
            widget.configure(bg=hover_bg)

    def _on_leave(_event: tk.Event[Any]) -> None:
        if str(widget.cget("state")) != "disabled":
            widget.configure(bg=normal_bg)

    widget.bind("<Enter>", _on_enter, add="+")
    widget.bind("<Leave>", _on_leave, add="+")


def _hex_to_rgb(hex_color: str) -> bytes:
    cleaned = hex_color.lstrip("#")
    if len(cleaned) != 6:
        return b"\x00\x00\x00"
    try:
        return bytes((int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)))
    except ValueError:
        return b"\x00\x00\x00"


def _draw_disk(
    buf: bytearray,
    width: int,
    height: int,
    cx: int,
    cy: int,
    radius: int,
    rgb: bytes,
) -> None:
    r2 = radius * radius
    y_start = max(0, cy - radius)
    y_end = min(height - 1, cy + radius)
    for y in range(y_start, y_end + 1):
        dy = y - cy
        dx = int((r2 - dy * dy) ** 0.5)
        x_start = max(0, cx - dx)
        x_end = min(width - 1, cx + dx)
        span = x_end - x_start + 1
        if span > 0:
            row_off = (y * width + x_start) * 3
            buf[row_off : row_off + span * 3] = rgb * span


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack("!I", len(data)) + chunk_type + data + struct.pack("!I", crc)


def render_strokes_to_png_base64(
    strokes: list[dict[str, Any]],
    width: int = DEFAULT_CANVAS_WIDTH,
    height: int = DEFAULT_CANVAS_HEIGHT,
    bg_hex: str = "#FFFFFF",
) -> str:
    """Rasterize stroke data into a base64-encoded PNG using stdlib only."""
    bg_rgb = _hex_to_rgb(bg_hex)
    buf = bytearray(bg_rgb * (width * height))

    for stroke in strokes:
        points = stroke.get("points", [])
        if not points:
            continue
        rgb = _hex_to_rgb(str(stroke.get("color", "#111827")))
        stroke_width = max(1, int(stroke.get("width", 4)))
        radius = max(1, stroke_width // 2)

        if len(points) == 1:
            px, py = int(points[0][0]), int(points[0][1])
            _draw_disk(buf, width, height, px, py, radius, rgb)
            continue

        step_inc = max(1, radius // 2)
        for idx in range(len(points) - 1):
            x0, y0 = int(points[idx][0]), int(points[idx][1])
            x1, y1 = int(points[idx + 1][0]), int(points[idx + 1][1])
            steps = max(abs(x1 - x0), abs(y1 - y0))
            if steps == 0:
                _draw_disk(buf, width, height, x0, y0, radius, rgb)
                continue
            for step in range(0, steps + 1, step_inc):
                t = step / steps
                px = round(x0 + (x1 - x0) * t)
                py = round(y0 + (y1 - y0) * t)
                _draw_disk(buf, width, height, px, py, radius, rgb)
            _draw_disk(buf, width, height, x1, y1, radius, rgb)

    row_stride = width * 3
    raw_rows = bytearray()
    for y in range(height):
        raw_rows.append(0)  # Filter type 0 (None)
        start = y * row_stride
        raw_rows.extend(buf[start : start + row_stride])

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), level=6)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )
    return base64.b64encode(png_bytes).decode("ascii")


class CountdownBar(tk.Canvas):
    """Sleek horizontal countdown progress bar with dynamic color transitions."""

    def __init__(
        self,
        master: tk.Misc,
        *,
        accent_color: str = THEME["primary"],
        height: int = 8,
    ) -> None:
        super().__init__(
            master,
            height=height,
            bg=THEME["border_light"],
            highlightthickness=0,
            bd=0,
        )
        self._accent_color = accent_color
        self._ratio = 1.0
        self._remaining = 1
        self._fill_rect = self.create_rectangle(0, 0, 0, height, fill=accent_color, outline="")
        self.bind("<Configure>", self._redraw)

    def set_progress(self, remaining: int, total: int) -> None:
        self._remaining = max(0, remaining)
        safe_total = max(1, total)
        self._ratio = max(0.0, min(1.0, self._remaining / safe_total))
        self._redraw()

    def _current_color(self) -> str:
        if self._remaining <= 5 or self._ratio <= 0.2:
            return THEME["danger"]
        if self._remaining <= 15 or self._ratio <= 0.35:
            return THEME["warning"]
        return self._accent_color

    def _redraw(self, _event: tk.Event[Any] | None = None) -> None:
        width = max(1, self.winfo_width())
        height = max(1, self.winfo_height())
        fill_width = int(width * self._ratio)
        self.coords(self._fill_rect, 0, 0, fill_width, height)
        self.itemconfigure(self._fill_rect, fill=self._current_color())


class DrawingCanvas(tk.Frame):
    """Interactive studio-style Tkinter drawing canvas with PNG export."""

    def __init__(
        self,
        master: tk.Misc,
        *,
        width: int = DEFAULT_CANVAS_WIDTH,
        height: int = DEFAULT_CANVAS_HEIGHT,
        accent_color: str = THEME["primary"],
        on_change: Any = None,
    ) -> None:
        super().__init__(master, bg=THEME["bg"])
        self._width = width
        self._height = height
        self._accent_color = accent_color
        self._on_change = on_change

        self._current_color: str = PALETTE_COLORS[0]
        self._brush_width: int = BRUSH_SIZES[1][1]
        self._tool: str = "pen"
        self._enabled: bool = True

        self._strokes: list[dict[str, Any]] = []
        self._stroke_canvas_ids: list[list[int]] = []
        self._active_stroke: dict[str, Any] | None = None
        self._active_ids: list[int] = []
        self._last_point: tuple[int, int] | None = None

        self._swatch_canvases: dict[str, tk.Canvas] = {}
        self._size_canvases: dict[int, tk.Canvas] = {}

        self._build_toolbar()
        self._build_canvas()
        self._refresh_toolbar_state()

    def _build_toolbar(self) -> None:
        """左邊直式工具列；右邊 ``self.side`` 放色盤。

        畫面可以把題目卡、參考圖放進 ``self.side_top``（色盤上方），
        把狀態文字與送出鈕放進 ``self.side``（色盤下方）。
        """
        tools = tk.Frame(
            self,
            bg=THEME["surface"],
            highlightthickness=1,
            highlightbackground=THEME["border"],
            padx=6,
            pady=6,
        )
        tools.pack(side="left", fill="y", padx=(0, 12))

        def tool_button(text: str, command: Any, fg: str = THEME["text_secondary"]) -> FlatButton:
            button = FlatButton(
                tools,
                text=text,
                command=command,
                font=ui_font(10, "bold"),
                width=5,
                pady=6,
                bg=THEME["surface"],
                fg=fg,
                highlightthickness=2,
                highlightbackground=THEME["surface"],
                disabled_bg=THEME["surface"],
            )
            button.pack(pady=3, fill="x")
            return button

        self._pen_btn = tool_button(tr("✏️\n畫筆"), lambda: self.set_tool("pen"))
        self._fill_btn = tool_button(tr("🪣\n填滿"), lambda: self.set_tool("fill"))
        self._eraser_btn = tool_button(tr("🧽\n橡皮擦"), lambda: self.set_tool("eraser"))
        tk.Frame(tools, height=1, bg=THEME["border"]).pack(fill="x", pady=6)
        self._undo_btn = tool_button(tr("↩️\n復原"), self.undo)
        bind_hover(self._undo_btn, THEME["surface"], THEME["surface_alt"])
        self._clear_btn = tool_button(tr("🗑\n清空"), self.clear, fg=THEME["danger_text"])
        bind_hover(self._clear_btn, THEME["surface"], THEME["danger_soft"])

        self.side = tk.Frame(self, bg=THEME["bg"])
        self.side.pack(side="right", fill="y", padx=(16, 0))
        self.side_top = tk.Frame(self.side, bg=THEME["bg"])
        self.side_top.pack(fill="x")

        palette = make_card(self.side, padx=12, pady=12)
        palette.pack(fill="x", pady=(12, 0))
        swatches = tk.Frame(palette, bg=THEME["surface"])
        swatches.pack(anchor="w")
        for index, color in enumerate(PALETTE_COLORS):
            swatch = tk.Canvas(
                swatches,
                width=SWATCH,
                height=SWATCH,
                bg=THEME["surface"],
                highlightthickness=0,
                bd=0,
                cursor="hand2",
            )
            swatch.grid(row=index // 6, column=index % 6, padx=2, pady=2)
            swatch.bind("<Button-1>", lambda _e, c=color: self.set_color(c))
            self._swatch_canvases[color] = swatch

        tk.Frame(palette, height=1, bg=THEME["border"]).pack(fill="x", pady=8)
        sizes = tk.Frame(palette, bg=THEME["surface"])
        sizes.pack(anchor="w")
        for _label, size in BRUSH_SIZES:
            dot_btn = tk.Canvas(
                sizes,
                width=SWATCH,
                height=SWATCH,
                bg=THEME["surface"],
                highlightthickness=0,
                bd=0,
                cursor="hand2",
            )
            dot_btn.pack(side="left", padx=2)
            dot_btn.bind("<Button-1>", lambda _e, s=size: self.set_brush_width(s))
            self._size_canvases[size] = dot_btn

    def _build_canvas(self) -> None:
        board_wrapper = tk.Frame(self, bg=THEME["border"], padx=2, pady=2)
        board_wrapper.pack(side="left", anchor="n")

        self.canvas = tk.Canvas(
            board_wrapper,
            width=self._width,
            height=self._height,
            bg="#FFFFFF",
            highlightthickness=0,
            bd=0,
            cursor="crosshair",
        )
        self.canvas.pack()

        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)

    def _refresh_toolbar_state(self) -> None:
        edge = SWATCH - 2
        for color, swatch in self._swatch_canvases.items():
            swatch.delete("all")
            if self._tool in ("pen", "fill") and self._current_color == color:
                swatch.create_oval(2, 2, edge, edge, outline=self._accent_color, width=3)
            swatch.create_oval(7, 7, SWATCH - 7, SWATCH - 7, fill=color, outline=THEME["border"])

        mid = SWATCH / 2
        for size, dot_btn in self._size_canvases.items():
            dot_btn.delete("all")
            selected = self._brush_width == size
            dot_btn.create_oval(
                2,
                2,
                edge,
                edge,
                fill=THEME["primary_soft"] if selected else THEME["surface"],
                outline=self._accent_color if selected else THEME["border"],
                width=2 if selected else 1,
            )
            r = min(10, max(2, size // 2 + 1))
            dot_color = self._accent_color if selected else THEME["text"]
            dot_btn.create_oval(mid - r, mid - r, mid + r, mid + r, fill=dot_color, outline="")

        for tool, button in (
            ("pen", self._pen_btn),
            ("eraser", self._eraser_btn),
            ("fill", self._fill_btn),
        ):
            if self._tool == tool:
                button.configure(
                    bg=THEME["primary_soft"],
                    fg=THEME["primary_text"],
                    highlightbackground=self._accent_color,
                )
            else:
                button.configure(
                    bg=THEME["surface"],
                    fg=THEME["text_secondary"],
                    highlightbackground=THEME["surface"],
                )

    def _active_draw_color(self) -> str:
        return "#FFFFFF" if self._tool == "eraser" else self._current_color

    def _active_draw_width(self) -> int:
        if self._tool == "eraser":
            return max(12, self._brush_width * 2)
        return self._brush_width

    def _clamp_point(self, x: int, y: int) -> tuple[int, int]:
        cx = max(0, min(self._width - 1, x))
        cy = max(0, min(self._height - 1, y))
        return (cx, cy)

    def _on_press(self, event: tk.Event[Any]) -> None:
        if not self._enabled:
            return
        pt = self._clamp_point(int(event.x), int(event.y))
        if self._tool == "fill":
            self._fill_at(pt)
            return
        color = self._active_draw_color()
        width = self._active_draw_width()
        radius = max(1, width // 2)

        dot_id = self.canvas.create_oval(
            pt[0] - radius,
            pt[1] - radius,
            pt[0] + radius,
            pt[1] + radius,
            fill=color,
            outline=color,
        )
        self._active_stroke = {
            "color": color,
            "width": width,
            "points": [pt],
        }
        self._active_ids = [dot_id]
        self._last_point = pt

    def _fill_at(self, pt: tuple[int, int]) -> None:
        """水桶：一次填滿算一筆，復原時整塊一起拿掉。"""
        runs = flood_fill(self._flat_strokes(), self._width, self._height, *pt, self._current_color)
        if not runs:
            return
        half = CELL / 2
        ids = []
        for run in runs:
            (x0, y), *rest = run["points"]
            x1 = rest[0][0] if rest else x0
            ids.append(
                self.canvas.create_rectangle(
                    x0 - half, y - half, x1 + half, y + half, fill=run["color"], outline=""
                )
            )
        self._strokes.append({"color": run["color"], "width": CELL, "points": [], "runs": runs})
        self._stroke_canvas_ids.append(ids)
        self._notify_change()

    def _flat_strokes(self) -> list[dict[str, Any]]:
        """把水桶展開成一般筆畫（輸出與計算用）。"""
        flat: list[dict[str, Any]] = []
        for stroke in self._strokes:
            flat.extend(stroke.get("runs") or [stroke])
        return flat

    def _on_drag(self, event: tk.Event[Any]) -> None:
        if not self._enabled or self._active_stroke is None or self._last_point is None:
            return
        pt = self._clamp_point(int(event.x), int(event.y))
        if pt == self._last_point:
            return
        line_id = self.canvas.create_line(
            self._last_point[0],
            self._last_point[1],
            pt[0],
            pt[1],
            fill=self._active_stroke["color"],
            width=self._active_stroke["width"],
            capstyle=tk.ROUND,
            joinstyle=tk.ROUND,
            smooth=True,
        )
        self._active_ids.append(line_id)
        self._active_stroke["points"].append(pt)
        self._last_point = pt

    def _on_release(self, _event: tk.Event[Any]) -> None:
        if self._active_stroke is None:
            return
        self._strokes.append(self._active_stroke)
        self._stroke_canvas_ids.append(self._active_ids)
        self._active_stroke = None
        self._active_ids = []
        self._last_point = None
        self._notify_change()

    def _notify_change(self) -> None:
        if callable(self._on_change):
            self._on_change(len(self._strokes))

    def set_color(self, color: str) -> None:
        if not self._enabled:
            return
        self._current_color = color
        if self._tool != "fill":  # 選顏色時保留水桶，方便換色填
            self._tool = "pen"
        self._refresh_toolbar_state()

    def set_brush_width(self, width: int) -> None:
        if not self._enabled:
            return
        self._brush_width = max(1, int(width))
        self._refresh_toolbar_state()

    def set_tool(self, tool: str) -> None:
        if not self._enabled or tool not in {"pen", "eraser", "fill"}:
            return
        self._tool = tool
        self._refresh_toolbar_state()

    def undo(self) -> None:
        if not self._enabled or not self._strokes:
            return
        self._strokes.pop()
        ids = self._stroke_canvas_ids.pop()
        for item_id in ids:
            self.canvas.delete(item_id)
        self._notify_change()

    def clear(self) -> None:
        if not self._enabled:
            return
        self._strokes.clear()
        self._stroke_canvas_ids.clear()
        self._active_stroke = None
        self._active_ids = []
        self._last_point = None
        self.canvas.delete("all")
        self._notify_change()

    def reset_for_new_round(self) -> None:
        """Enable and wipe canvas cleanly for a new round."""
        self.set_enabled(True)
        self.clear()
        self._current_color = PALETTE_COLORS[0]
        self._brush_width = BRUSH_SIZES[1][1]
        self._tool = "pen"
        self._refresh_toolbar_state()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        state = "normal" if enabled else "disabled"
        self._pen_btn.configure(state=state)
        self._eraser_btn.configure(state=state)
        self._fill_btn.configure(state=state)
        self._undo_btn.configure(state=state)
        self._clear_btn.configure(state=state)
        self.canvas.configure(cursor="crosshair" if enabled else "arrow")

    def has_strokes(self) -> bool:
        return len(self._strokes) > 0

    def stroke_count(self) -> int:
        return len(self._strokes)

    def export_png_base64(self) -> str:
        return render_strokes_to_png_base64(
            self._flat_strokes(), width=self._width, height=self._height
        )

    def export_drawing_data(self) -> dict[str, Any]:
        return {
            "image": self.export_png_base64(),
            "width": self._width,
            "height": self._height,
            "strokes": [
                {
                    "color": s["color"],
                    "width": s["width"],
                    "points": [list(pt) for pt in s["points"]],
                }
                for s in self._flat_strokes()
            ],
        }


class DrawingPreview(tk.Frame):
    """Read-only framed gallery canvas for displaying base64 PNG or stroke drawings."""

    def __init__(
        self,
        master: tk.Misc,
        *,
        width: int = DEFAULT_CANVAS_WIDTH,
        height: int = DEFAULT_CANVAS_HEIGHT,
    ) -> None:
        super().__init__(
            master,
            bg=THEME["border"],
            padx=1,
            pady=1,
        )
        self._width = width
        self._height = height
        self._photo_image: tk.PhotoImage | None = None

        self.canvas = tk.Canvas(
            self,
            width=width,
            height=height,
            bg="#FFFFFF",
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack()
        self.clear()

    def clear(self, placeholder: str = "尚無畫作內容") -> None:
        self._photo_image = None
        self.canvas.delete("all")
        self.canvas.create_text(
            self._width // 2,
            self._height // 2,
            text=tr(placeholder),
            font=ui_font(11),
            fill=THEME["text_muted"],
        )

    def set_drawing(self, drawing_data: dict[str, Any] | str | None) -> None:
        """Render a drawing from base64 PNG string, DrawingPayload dict, or strokes."""
        self.canvas.delete("all")
        self._photo_image = None

        if not drawing_data:
            self.clear()
            return

        b64_image: str | None = None
        strokes: list[dict[str, Any]] | None = None
        src_w = self._width
        src_h = self._height

        if isinstance(drawing_data, str):
            b64_image = drawing_data
        elif isinstance(drawing_data, dict):
            raw_img = drawing_data.get("image")
            if isinstance(raw_img, str) and raw_img:
                b64_image = raw_img
            raw_strokes = drawing_data.get("strokes")
            if isinstance(raw_strokes, list):
                strokes = raw_strokes
            src_w = max(1, int(drawing_data.get("width", self._width)))
            src_h = max(1, int(drawing_data.get("height", self._height)))

        # Prefer vector strokes if canvas dimensions differ from source for crisp scaling
        if strokes and (src_w != self._width or src_h != self._height):
            self._render_strokes(strokes, src_w, src_h)
            return

        if b64_image:
            try:
                photo = tk.PhotoImage(data=b64_image)
                self._photo_image = photo
                self.canvas.create_image(
                    self._width // 2,
                    self._height // 2,
                    image=photo,
                    anchor="center",
                )
                return
            except tk.TclError:
                pass

        if strokes:
            self._render_strokes(strokes, src_w, src_h)
        else:
            self.clear(tr("無法顯示此畫作"))

    def _render_strokes(self, strokes: list[dict[str, Any]], src_w: int, src_h: int) -> None:
        sx = self._width / src_w
        sy = self._height / src_h
        scale = min(sx, sy)
        for stroke in strokes:
            points = stroke.get("points", [])
            if not points:
                continue
            color = str(stroke.get("color", "#111827"))
            width = max(1, round(int(stroke.get("width", 4)) * scale))
            if len(points) == 1:
                x = points[0][0] * sx
                y = points[0][1] * sy
                r = max(1, width // 2)
                self.canvas.create_oval(x - r, y - r, x + r, y + r, fill=color, outline=color)
            else:
                flat_coords: list[float] = []
                for pt in points:
                    flat_coords.extend((pt[0] * sx, pt[1] * sy))
                self.canvas.create_line(
                    *flat_coords,
                    fill=color,
                    width=width,
                    capstyle=tk.ROUND,
                    joinstyle=tk.ROUND,
                    smooth=True,
                )
