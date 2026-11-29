from types import SimpleNamespace

from pretend2paint.common.types import BLANK_DRAWING, Drawing, Stroke
from pretend2paint.ui.stroke_canvas import DEFAULT_COLOR, MUTED, draw_drawing

WIDTH = 200
HEIGHT = 100


class FakeCanvas:
    """記錄呼叫的假畫布：不需要 tkinter，也不需要螢幕。"""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[float, ...], dict[str, object]]] = []

    def delete(self, *args: object) -> None:
        self.calls.append(("delete", tuple(args), {}))  # type: ignore[arg-type]

    def create_line(self, *coords: float, **kwargs: object) -> None:
        self.calls.append(("line", coords, kwargs))

    def create_text(self, *coords: float, **kwargs: object) -> None:
        self.calls.append(("text", coords, kwargs))

    def create_oval(self, *coords: float, **kwargs: object) -> None:
        self.calls.append(("oval", coords, kwargs))

    def kinds(self) -> list[str]:
        return [kind for kind, _coords, _kwargs in self.calls]


def test_blank_drawing_shows_a_placeholder_at_the_centre() -> None:
    canvas = FakeCanvas()

    draw_drawing(canvas, BLANK_DRAWING, WIDTH, HEIGHT)

    assert canvas.kinds() == ["delete", "text"]
    _kind, coords, kwargs = canvas.calls[1]
    assert coords == (WIDTH / 2, HEIGHT / 2)
    assert kwargs["fill"] == MUTED


def test_missing_drawing_is_treated_as_blank() -> None:
    canvas = FakeCanvas()

    draw_drawing(canvas, None, WIDTH, HEIGHT)

    assert canvas.kinds() == ["delete", "text"]


def test_stroke_is_scaled_from_relative_coordinates() -> None:
    canvas = FakeCanvas()
    drawing = Drawing(
        strokes=(Stroke(color="#E11D48", width=0.05, points=((0.0, 0.0), (0.5, 0.5), (1.0, 1.0))),)
    )

    draw_drawing(canvas, drawing, WIDTH, HEIGHT)

    assert canvas.kinds() == ["delete", "line"]
    _kind, coords, kwargs = canvas.calls[1]
    assert coords == (0.0, 0.0, 100.0, 50.0, 200.0, 100.0)
    assert kwargs["fill"] == "#E11D48"
    assert kwargs["width"] == 10  # 0.05 * 200
    assert kwargs["capstyle"] == "round"


def test_line_width_is_at_least_one_pixel() -> None:
    canvas = FakeCanvas()
    drawing = Drawing(
        strokes=(Stroke(color="#000000", width=0.0, points=((0.1, 0.1), (0.9, 0.9))),)
    )

    draw_drawing(canvas, drawing, WIDTH, HEIGHT)

    assert canvas.calls[1][2]["width"] == 1


def test_single_point_becomes_a_dot() -> None:
    canvas = FakeCanvas()
    drawing = Drawing(strokes=(Stroke(color="#059669", width=0.02, points=((0.5, 0.5),)),))

    draw_drawing(canvas, drawing, WIDTH, HEIGHT)

    assert canvas.kinds() == ["delete", "oval"]
    _kind, coords, kwargs = canvas.calls[1]
    radius = 0.02 * WIDTH / 2
    assert coords == (100.0 - radius, 50.0 - radius, 100.0 + radius, 50.0 + radius)
    assert kwargs["fill"] == "#059669"


def test_stroke_without_attributes_falls_back_to_defaults() -> None:
    canvas = FakeCanvas()
    fake_stroke = SimpleNamespace(points=((0.1, 0.1), (0.9, 0.9)))
    drawing = SimpleNamespace(strokes=(fake_stroke,))

    draw_drawing(canvas, drawing, WIDTH, HEIGHT)  # type: ignore[arg-type]

    _kind, _coords, kwargs = canvas.calls[1]
    assert kwargs["fill"] == DEFAULT_COLOR
    assert kwargs["width"] == 2  # 預設 0.01 * 200
