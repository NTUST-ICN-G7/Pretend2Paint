from pretend2paint.ui.countdown import Countdown, format_seconds


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def _start(seconds=15.0):
    clock = FakeClock()
    countdown = Countdown(clock)
    countdown.sync((1, "spy_guess"), seconds)
    return clock, countdown


def test_counts_down_and_stops_at_zero() -> None:
    clock, countdown = _start()
    assert countdown.remaining() == 15
    clock.now += 4
    assert countdown.remaining() == 11
    clock.now += 60
    assert countdown.remaining() == 0


def test_same_data_again_does_not_restart() -> None:
    clock, countdown = _start()
    clock.now += 5
    countdown.sync((1, "spy_guess"), 15.0)
    assert countdown.remaining() == 10


def test_new_attempt_restarts() -> None:
    clock, countdown = _start()
    clock.now += 5
    countdown.sync((2, "spy_guess"), 15.0)
    assert countdown.remaining() == 15


def test_new_seconds_from_server_wins() -> None:
    clock, countdown = _start()
    clock.now += 5
    countdown.sync((1, "spy_guess"), 8.0)
    assert countdown.remaining() == 8


def test_no_countdown() -> None:
    _, countdown = _start(None)
    assert countdown.remaining() is None


def test_format_shows_zero_only_when_time_is_up() -> None:
    assert format_seconds(15.0) == "剩餘時間：15s"
    assert format_seconds(0.2) == "剩餘時間：1s"
    assert format_seconds(0.0) == "剩餘時間：0s"
    assert format_seconds(None) == ""
