"""水桶填滿（不碰 tkinter）。

畫作格式只有筆畫，所以把填滿的區域切成一列一列的橫線，每列一筆；
在格子上計算，格子愈大筆畫愈少。點到的格子和相連、同顏色的格子會被填滿。
"""

import math
from collections import deque
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

CELL = 6
"""格子大小（像素）。"""
BACKGROUND = "#FFFFFF"


def _paint(grid: list[list[str]], stroke: Mapping[str, Any], cell: int) -> None:
    """把一筆畫畫到格子上（後畫的蓋掉先畫的，橡皮擦就是白色）。"""
    rows, cols = len(grid), len(grid[0])
    radius = max(float(stroke["width"]) / 2, 1.0)
    reach = math.ceil(radius / cell) + 1
    points: Sequence[Sequence[float]] = stroke["points"]
    segments = list(zip(points, points[1:], strict=False)) or [(points[0], points[0])]
    color = str(stroke["color"]).upper()
    for (x0, y0), (x1, y1) in segments:
        steps = max(1, math.ceil(math.dist((x0, y0), (x1, y1)) / (cell / 2)))
        for i in range(steps + 1):
            x, y = x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps
            cx, cy = int(x // cell), int(y // cell)
            for gy in range(max(0, cy - reach), min(rows, cy + reach + 1)):
                for gx in range(max(0, cx - reach), min(cols, cx + reach + 1)):
                    # 格子只要碰到筆畫就算，線剛好在格子邊界上也不會漏
                    nx = min(max(x, gx * cell), (gx + 1) * cell)
                    ny = min(max(y, gy * cell), (gy + 1) * cell)
                    if (nx - x) ** 2 + (ny - y) ** 2 <= radius**2:
                        grid[gy][gx] = color


def flood_fill(
    strokes: Iterable[Mapping[str, Any]],
    width: int,
    height: int,
    x: float,
    y: float,
    color: str,
    *,
    cell: int = CELL,
) -> list[dict[str, Any]]:
    """回傳填滿用的筆畫（像素座標）；點到同顏色的地方回傳空清單。"""
    cols, rows = math.ceil(width / cell), math.ceil(height / cell)
    grid = [[BACKGROUND] * cols for _ in range(rows)]
    for stroke in strokes:
        if stroke.get("points"):
            _paint(grid, stroke, cell)
    sx = min(cols - 1, max(0, int(x // cell)))
    sy = min(rows - 1, max(0, int(y // cell)))
    target, color = grid[sy][sx], color.upper()
    if target == color:
        return []

    filled = [[False] * cols for _ in range(rows)]
    filled[sy][sx] = True
    queue = deque([(sx, sy)])
    while queue:
        gx, gy = queue.popleft()
        for nx, ny in ((gx + 1, gy), (gx - 1, gy), (gx, gy + 1), (gx, gy - 1)):
            inside = 0 <= nx < cols and 0 <= ny < rows
            if inside and not filled[ny][nx] and grid[ny][nx] == target:
                filled[ny][nx] = True
                queue.append((nx, ny))

    runs = []
    for gy, row in enumerate(filled):
        start = None
        for gx in range(cols + 1):
            inside = gx < cols and row[gx]
            if inside and start is None:
                start = gx
            elif not inside and start is not None:
                cy = min(height, (gy + 0.5) * cell)
                left = min(width, (start + 0.5) * cell)
                right = min(width, (gx - 0.5) * cell)
                points = [(left, cy)] if right <= left else [(left, cy), (right, cy)]
                runs.append({"color": color, "width": cell, "points": points})
                start = None
    return runs
