"""Shared tkinter drawing canvas, read-only preview, and pure-Python PNG export."""

from __future__ import annotations

import base64
import math
import struct
import tkinter as tk
import zlib
from dataclasses import asdict, dataclass
from typing import Any, Literal

DEFAULT_CANVAS_WIDTH = 480
DEFAULT_CANVAS_HEIGHT = 360
DEFAULT_BG_COLOR = "#FFFFFF"

PALETTE_COLORS: tuple[tuple[str, str], ...] = (
    ("黑", "#111111"),
    ("紅", "#E53935"),
    ("橘", "#FB8C00"),
    ("黃", "#FDD835"),
    ("綠", "#43A047"),
    ("藍", "#1E88E5"),
    ("紫", "#8E24AA"),
    ("棕", "#6D4C41"),
)

BRUSH_SIZES: tuple[tuple[str, int], ...] = (
    ("細", 3),
    ("中", 7),
    ("粗", 14),
    ("特粗", 22),
)

ToolType = Literal["pen", "eraser"]


@dataclass(frozen=True, slots=True)
class StrokeSegment:
    """Single line segment drawn on the canvas."""

    x0: int
    y0: int
    x1: int
    y1: int
    color: str
    size: int


def _parse_hex_color(hex_color: str) -> bytes:
    """Convert '#RRGGBB' or '#RGB' hex string to 3 RGB bytes."""
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) == 3:
        cleaned = "".join(ch * 2 for ch in cleaned)
    if len(cleaned) != 6:
        return b"\x00\x00\x00"
    try:
        return bytes(
            (
                int(cleaned[0:2], 16),
                int(cleaned[2:4], 16),
                int(cleaned[4:6], 16),
            )
        )
    except ValueError:
        return b"\x00\x00\x00"


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    """Build a single PNG chunk with length prefix and CRC32 checksum."""
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def strokes_to_png_base64(
    strokes: list[StrokeSegment],
    width: int = DEFAULT_CANVAS_WIDTH,
    height: int = DEFAULT_CANVAS_HEIGHT,
    bg_color: str = DEFAULT_BG_COLOR,
) -> str:
    """Rasterize stroke segments into a standard base64-encoded RGB PNG (stdlib only)."""
    stride = 1 + width * 3
    bg_rgb = _parse_hex_color(bg_color)
    single_row = b"\x00" + (bg_rgb * width)
    buf = bytearray(single_row * height)

    circle_spans_cache: dict[int, list[tuple[int, int]]] = {}

    def get_circle_spans(radius: int) -> list[tuple[int, int]]:
        if radius not in circle_spans_cache:
            r2 = radius * radius
            circle_spans_cache[radius] = [
                (dy, math.isqrt(r2 - dy * dy)) for dy in range(-radius, radius + 1)
            ]
        return circle_spans_cache[radius]

    for seg in strokes:
        rgb = _parse_hex_color(seg.color)
        radius = max(1, seg.size // 2)
        spans = get_circle_spans(radius)

        dx_total = seg.x1 - seg.x0
        dy_total = seg.y1 - seg.y0
        dist = math.hypot(dx_total, dy_total)
        step_size = max(1.0, radius * 0.4)
        steps = max(1, int(math.ceil(dist / step_size)))

        for i in range(steps + 1):
            t = i / steps
            cx = round(seg.x0 + dx_total * t)
            cy = round(seg.y0 + dy_total * t)
            for dy, half_w in spans:
                py = cy + dy
                if 0 <= py < height:
                    lx = max(0, cx - half_w)
                    rx = min(width - 1, cx + half_w)
                    if lx <= rx:
                        count = rx - lx + 1
                        start = py * stride + 1 + lx * 3
                        buf[start : start + count * 3] = rgb * count

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(buf), level=6)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )
    return base64.b64encode(png_bytes).decode("ascii")


class DrawingCanvas(tk.Frame):
    """Reusable drawing canvas with toolbar (color, brush size, pen/eraser, clear)."""

    def __init__(
        self,
        master: tk.Misc,
        *,
        width: int = DEFAULT_CANVAS_WIDTH,
        height: int = DEFAULT_CANVAS_HEIGHT,
        bg_color: str = DEFAULT_BG_COLOR,
    ) -> None:
        super().__init__(master)
        self.canvas_width = width
        self.canvas_height = height
        self.bg_color = bg_color

        self._color: str = "#111111"
        self._brush_size: int = 7
        self._tool: ToolType = "pen"
        self._locked: bool = False
        self._last_pos: tuple[int, int] | None = None
        self._strokes: list[StrokeSegment] = []

        self._color_buttons: dict[str, tk.Button] = {}
        self._size_buttons: dict[int, tk.Button] = {}
        self._tool_buttons: dict[ToolType, tk.Button] = {}
        self._clear_button: tk.Button

        self._build_ui()
        self._refresh_toolbar_styles()

    def _build_ui(self) -> None:
        self.canvas = tk.Canvas(
            self,
            width=self.canvas_width,
            height=self.canvas_height,
            bg=self.bg_color,
            highlightthickness=2,
            highlightbackground="#BDBDBD",
            cursor="pencil",
        )
        self.canvas.pack(padx=4, pady=(0, 8))

        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)

        toolbar = tk.Frame(self)
        toolbar.pack(fill="x", padx=4)

        # Colors
        color_frame = tk.Frame(toolbar)
        color_frame.pack(side="left", padx=(0, 10))
        tk.Label(color_frame, text="顏色:").pack(side="left", padx=(0, 4))
        for _name, hex_code in PALETTE_COLORS:
            btn = tk.Button(
                color_frame,
                bg=hex_code,
                activebackground=hex_code,
                width=2,
                height=1,
                relief="raised",
                command=lambda c=hex_code: self.set_color(c),
            )
            btn.pack(side="left", padx=1)
            self._color_buttons[hex_code] = btn

        # Brush sizes
        size_frame = tk.Frame(toolbar)
        size_frame.pack(side="left", padx=(0, 10))
        tk.Label(size_frame, text="粗細:").pack(side="left", padx=(0, 4))
        for label, size in BRUSH_SIZES:
            btn = tk.Button(
                size_frame,
                text=label,
                padx=6,
                command=lambda s=size: self.set_brush_size(s),
            )
            btn.pack(side="left", padx=1)
            self._size_buttons[size] = btn

        # Tools & Clear
        tool_frame = tk.Frame(toolbar)
        tool_frame.pack(side="left")
        pen_btn = tk.Button(
            tool_frame,
            text="畫筆",
            padx=8,
            command=lambda: self.set_tool("pen"),
        )
        pen_btn.pack(side="left", padx=2)
        self._tool_buttons["pen"] = pen_btn

        eraser_btn = tk.Button(
            tool_frame,
            text="橡皮擦",
            padx=8,
            command=lambda: self.set_tool("eraser"),
        )
        eraser_btn.pack(side="left", padx=2)
        self._tool_buttons["eraser"] = eraser_btn

        self._clear_button = tk.Button(
            tool_frame,
            text="清空",
            padx=8,
            command=self.clear_canvas,
        )
        self._clear_button.pack(side="left", padx=(8, 0))

    def _active_draw_color(self) -> str:
        return self.bg_color if self._tool == "eraser" else self._color

    def _refresh_toolbar_styles(self) -> None:
        for hex_code, btn in self._color_buttons.items():
            selected = self._tool == "pen" and hex_code == self._color
            btn.configure(relief="sunken" if selected else "raised", bd=3 if selected else 1)

        for size, btn in self._size_buttons.items():
            btn.configure(relief="sunken" if size == self._brush_size else "raised")

        for tool, btn in self._tool_buttons.items():
            btn.configure(relief="sunken" if tool == self._tool else "raised")

    def set_color(self, color: str) -> None:
        """Select brush color and switch back to pen mode."""
        if self._locked:
            return
        self._color = color
        self._tool = "pen"
        self.canvas.configure(cursor="pencil")
        self._refresh_toolbar_styles()

    def set_brush_size(self, size: int) -> None:
        """Set stroke diameter in pixels."""
        if self._locked:
            return
        self._brush_size = max(1, int(size))
        self._refresh_toolbar_styles()

    def set_tool(self, tool: ToolType) -> None:
        """Switch between 'pen' and 'eraser'."""
        if self._locked or tool not in ("pen", "eraser"):
            return
        self._tool = tool
        self.canvas.configure(cursor="circle" if tool == "eraser" else "pencil")
        self._refresh_toolbar_styles()

    def clear_canvas(self) -> None:
        """Clear all drawn content on the canvas."""
        if self._locked:
            return
        self.canvas.delete("all")
        self._strokes.clear()
        self._last_pos = None

    def lock(self) -> None:
        """Disable drawing and all toolbar controls (called after submit)."""
        self._locked = True
        self._last_pos = None
        self.canvas.configure(cursor="arrow")
        self._set_controls_state("disabled")

    def unlock(self) -> None:
        """Re-enable drawing and all toolbar controls."""
        self._locked = False
        self.canvas.configure(cursor="circle" if self._tool == "eraser" else "pencil")
        self._set_controls_state("normal")
        self._refresh_toolbar_styles()

    def reset(self) -> None:
        """Unlock and clear canvas for a fresh round."""
        self._locked = False
        self.clear_canvas()
        self.unlock()

    def _set_controls_state(self, state: Literal["normal", "disabled"]) -> None:
        for btn in self._color_buttons.values():
            btn.configure(state=state)
        for btn in self._size_buttons.values():
            btn.configure(state=state)
        for btn in self._tool_buttons.values():
            btn.configure(state=state)
        self._clear_button.configure(state=state)

    def _clamp(self, x: int, y: int) -> tuple[int, int]:
        cx = max(0, min(self.canvas_width - 1, int(x)))
        cy = max(0, min(self.canvas_height - 1, int(y)))
        return cx, cy

    def _on_press(self, event: tk.Event[tk.Canvas]) -> None:
        if self._locked:
            return
        x, y = self._clamp(event.x, event.y)
        self._last_pos = (x, y)
        color = self._active_draw_color()
        r = max(1, self._brush_size // 2)
        self.canvas.create_oval(x - r, y - r, x + r, y + r, fill=color, outline=color)
        self._strokes.append(StrokeSegment(x, y, x, y, color, self._brush_size))

    def _on_drag(self, event: tk.Event[tk.Canvas]) -> None:
        if self._locked:
            return
        x, y = self._clamp(event.x, event.y)
        if self._last_pos is None:
            self._last_pos = (x, y)
            return
        x0, y0 = self._last_pos
        color = self._active_draw_color()
        self.canvas.create_line(
            x0,
            y0,
            x,
            y,
            fill=color,
            width=self._brush_size,
            capstyle=tk.ROUND,
            smooth=True,
        )
        self._strokes.append(StrokeSegment(x0, y0, x, y, color, self._brush_size))
        self._last_pos = (x, y)

    def _on_release(self, _event: tk.Event[tk.Canvas]) -> None:
        self._last_pos = None

    def export_drawing(self) -> dict[str, Any]:
        """Export drawing as base64 PNG plus vector strokes metadata."""
        return {
            "image": strokes_to_png_base64(
                self._strokes,
                width=self.canvas_width,
                height=self.canvas_height,
                bg_color=self.bg_color,
            ),
            "width": self.canvas_width,
            "height": self.canvas_height,
            "strokes": [asdict(seg) for seg in self._strokes],
        }


class DrawingPreview(tk.Frame):
    """Read-only viewer for reference drawings and review drawings.

    Accepts:
    - base64 PNG string directly
    - dict containing 'image' (base64 PNG)
    - dict containing 'strokes' (list of StrokeSegment dicts)
    """

    def __init__(
        self,
        master: tk.Misc,
        *,
        width: int = DEFAULT_CANVAS_WIDTH,
        height: int = DEFAULT_CANVAS_HEIGHT,
        title: str = "",
        bg_color: str = DEFAULT_BG_COLOR,
    ) -> None:
        super().__init__(master)
        self.preview_width = width
        self.preview_height = height
        self.bg_color = bg_color
        self._photo_ref: tk.PhotoImage | None = None

        self._title_label = tk.Label(self, text=title, font=("TkDefaultFont", 11, "bold"))
        if title:
            self._title_label.pack(pady=(0, 4))

        self.canvas = tk.Canvas(
            self,
            width=width,
            height=height,
            bg=bg_color,
            highlightthickness=2,
            highlightbackground="#9E9E9E",
        )
        self.canvas.pack()

    def set_title(self, title: str) -> None:
        self._title_label.configure(text=title)
        if title and not self._title_label.winfo_ismapped():
            self._title_label.pack(before=self.canvas, pady=(0, 4))

    def clear(self, placeholder: str = "尚無畫作") -> None:
        self.canvas.delete("all")
        self._photo_ref = None
        self.canvas.create_text(
            self.preview_width // 2,
            self.preview_height // 2,
            text=placeholder,
            fill="#757575",
            font=("TkDefaultFont", 12),
        )

    def set_drawing(self, drawing_data: str | dict[str, Any] | None) -> None:
        """Render a read-only drawing payload without displaying any author info."""
        self.canvas.delete("all")
        self._photo_ref = None

        if not drawing_data:
            self.clear("無法顯示畫作")
            return

        image_b64: str | None = None
        strokes: list[dict[str, Any]] | None = None
        src_w = self.preview_width
        src_h = self.preview_height

        if isinstance(drawing_data, str):
            image_b64 = drawing_data
        elif isinstance(drawing_data, dict):
            raw_img = drawing_data.get("image")
            if isinstance(raw_img, str) and raw_img:
                image_b64 = raw_img
            raw_strokes = drawing_data.get("strokes")
            if isinstance(raw_strokes, list):
                strokes = raw_strokes
            src_w = int(drawing_data.get("width", self.preview_width))
            src_h = int(drawing_data.get("height", self.preview_height))

        if image_b64:
            try:
                photo = tk.PhotoImage(data=image_b64)
                self._photo_ref = photo
                self.canvas.create_image(
                    self.preview_width // 2,
                    self.preview_height // 2,
                    image=photo,
                    anchor="center",
                )
                return
            except tk.TclError:
                pass

        if strokes:
            scale_x = self.preview_width / max(1, src_w)
            scale_y = self.preview_height / max(1, src_h)
            scale_stroke = min(scale_x, scale_y)
            for seg in strokes:
                x0 = seg["x0"] * scale_x
                y0 = seg["y0"] * scale_y
                x1 = seg["x1"] * scale_x
                y1 = seg["y1"] * scale_y
                color = seg.get("color", "#111111")
                size = max(1, round(seg.get("size", 5) * scale_stroke))
                if x0 == x1 and y0 == y1:
                    r = max(1, size // 2)
                    self.canvas.create_oval(
                        x0 - r, y0 - r, x0 + r, y0 + r, fill=color, outline=color
                    )
                else:
                    self.canvas.create_line(
                        x0, y0, x1, y1, fill=color, width=size, capstyle=tk.ROUND
                    )
            return

        self.clear("畫作格式不支援")
