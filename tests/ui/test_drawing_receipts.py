"""Exercise the two Tk drawing callbacks with widget doubles and real PlayerViews."""

import queue
from unittest.mock import Mock

import pytest

pytest.importorskip("tkinter")  # CI 沒有 tkinter；有的電腦照常跑

from pretend2paint.core.flow import PlayerView  # noqa: E402
from pretend2paint.ui.drawing_screens import DrawingScreen, SpyDrawingScreen  # noqa: E402


@pytest.fixture(params=[DrawingScreen, SpyDrawingScreen])
def page(request):
    widget = object.__new__(request.param)
    widget._authoritative = True
    widget._net_queue = queue.Queue()
    widget._active_frame = Mock()
    widget._waiting_frame = Mock()
    widget._submit_btn = Mock()
    widget.drawing_canvas = Mock()
    widget.drawing_canvas.export_drawing_data.return_value = {"strokes": []}
    widget.show_waiting = Mock()
    widget._reset_submission(15)
    return widget


def test_draw_pending_rejected_then_accepted(page):
    page.submit_drawing()
    page.submit_drawing()
    assert page._net_queue.get_nowait()["event"] == "SUBMIT_DRAWING"
    assert page._net_queue.empty()
    assert "送出中" in page._submit_btn.configure.call_args.kwargs["text"]
    page.show_waiting.assert_not_called()
    page.drawing_canvas.set_enabled.assert_called_with(False)

    page.update_submission(PlayerView(drawing_pending=1), drawing_open=True)
    page.update_submission(
        PlayerView(my_submitted=True, drawing_result=(1, False)), drawing_open=True
    )
    assert "重試" in page._submit_btn.configure.call_args.kwargs["text"]
    page.drawing_canvas.set_enabled.assert_called_with(True)
    page.show_waiting.assert_not_called()
    page.submit_drawing()
    assert page._net_queue.get_nowait()["event"] == "SUBMIT_DRAWING"
    page.update_submission(
        PlayerView(my_submitted=True, drawing_result=(2, True)), drawing_open=True
    )
    page.show_waiting.assert_called_once()
    page.drawing_canvas.set_enabled.assert_called_with(False)
    page.submit_drawing()
    assert page._net_queue.empty()


def test_draw_deadline_auto_submits_once_and_rejection_stays_locked(page):
    page.update_submission(PlayerView(), drawing_open=False)
    page.submit_drawing()
    assert page._net_queue.empty()
    page.submit_at_deadline()
    assert page._net_queue.get_nowait()["event"] == "SUBMIT_DRAWING"
    page.update_submission(PlayerView(drawing_pending=1), drawing_open=False)
    page.update_submission(PlayerView(drawing_result=(1, False)), drawing_open=False)
    page.submit_at_deadline()
    page.submit_drawing()
    assert page._net_queue.empty()
    assert page._submit_btn.configure.call_args.kwargs["state"] == "disabled"
    assert "被拒絕" in page._submit_btn.configure.call_args.kwargs["text"]
    page.drawing_canvas.set_enabled.assert_called_with(False)
    page.show_waiting.assert_not_called()


def test_app_refreshes_receipt_without_restarting_the_drawing_screen():
    from pretend2paint.common.types import Phase
    from pretend2paint.ui.app import App
    from pretend2paint.ui.app_logic import Screen

    app = object.__new__(App)
    app._started = {}
    app._countdown = Mock()
    app._countdown.remaining.return_value = 12.2
    page = Mock()
    initial = PlayerView(phase=Phase.DRAWING, attempt_id=1, seconds_left=13)
    pending = PlayerView(phase=Phase.DRAWING, attempt_id=1, drawing_pending=1)
    for view in (initial, pending):
        app._start_drawing(Screen.DRAWING, page, view, {"hint": "cat"})
    page.start.assert_called_once_with({"hint": "cat", "time_limit": 13})
    page.update_submission.assert_called_with(pending, drawing_open=True)
