from pretend2paint.common.types import Drawing
from pretend2paint.core.flow.drawing_codec import drawing_from_payload, drawing_to_payload
from pretend2paint.ui.app_logic import drawing_from_canvas
from pretend2paint.ui.bucket_fill import CELL, flood_fill

W, H = 480, 360
BOX = {
    "color": "#111827",
    "width": 4,
    "points": [(100, 100), (300, 100), (300, 250), (100, 250), (100, 100)],
}


def _covered(runs, x, y):
    for run in runs:
        (x0, ry), *rest = run["points"]
        x1 = rest[0][0] if rest else x0
        if abs(ry - y) <= CELL / 2 and x0 - CELL / 2 <= x <= x1 + CELL / 2:
            return True
    return False


def test_fill_inside_a_closed_shape_stays_inside() -> None:
    runs = flood_fill([BOX], W, H, 200, 170, "#EF4444")
    assert runs and all(r["color"] == "#EF4444" for r in runs)
    assert _covered(runs, 200, 170)
    assert not _covered(runs, 50, 50)  # 外面沒被塗到
    assert not _covered(runs, 400, 300)
    assert len(runs) < 40  # 一列一筆，不會爆量


def test_fill_outside_skips_the_shape() -> None:
    runs = flood_fill([BOX], W, H, 20, 20, "#3B82F6")
    assert _covered(runs, 20, 20) and _covered(runs, 450, 330)
    assert not _covered(runs, 200, 170)


def test_same_color_does_nothing() -> None:
    assert flood_fill([], W, H, 10, 10, "#ffffff") == []
    filled = flood_fill([BOX], W, H, 200, 170, "#EF4444")
    assert flood_fill([BOX, *filled], W, H, 200, 170, "#ef4444") == []


def test_eraser_line_does_not_block_white_fill_background() -> None:
    eraser = {"color": "#FFFFFF", "width": 24, "points": [(0, 180), (480, 180)]}
    runs = flood_fill([eraser], W, H, 10, 10, "#10B981")
    assert _covered(runs, 10, 340)  # 白色的橡皮擦痕跡和背景同色，一起被填


def test_whole_canvas_fill_fits_core_limits() -> None:
    runs = flood_fill([BOX], W, H, 20, 20, "#3B82F6")
    data = {"width": W, "height": H, "strokes": [BOX, *runs, *runs, *runs]}
    drawing = drawing_from_canvas(data)
    assert drawing_from_payload(drawing_to_payload(drawing)) == drawing
    assert len(drawing.strokes) == 1 + 3 * len(runs)
    assert drawing != Drawing()
