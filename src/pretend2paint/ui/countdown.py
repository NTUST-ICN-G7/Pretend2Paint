"""共用的倒數（不碰 tkinter）。

Core 只在換階段時送一次 ``seconds_left``，之後由 UI 自己往下數。
這裡只用來顯示；時間到了沒有，以伺服器為準。
"""

import math
import time
from collections.abc import Callable, Hashable

from pretend2paint.ui.i18n import tr


class Countdown:
    """記住「何時歸零」，隨時可以問還剩幾秒。"""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._source: tuple[Hashable, float | None] | None = None
        self._deadline: float | None = None

    def sync(self, key: Hashable, seconds: float | None) -> None:
        """收到新的畫面狀態時呼叫。

        :param key: 這次倒數的身分，例如 ``(attempt_id, phase)``。
        :param seconds: Core 給的剩餘秒數；None＝沒有倒數。

        key 和 seconds 都沒變，代表是同一份資料重送，繼續數、不重新開始。
        """
        if self._source == (key, seconds):
            return
        self._source = (key, seconds)
        self._deadline = None if seconds is None else self._clock() + seconds

    def remaining(self) -> float | None:
        """剩餘秒數，最小 0；沒有倒數時為 None。"""
        if self._deadline is None:
            return None
        return max(0.0, self._deadline - self._clock())


def format_seconds(seconds: float | None) -> str:
    """顯示用文字。無條件進位，真的歸零才會顯示 0。"""
    return "" if seconds is None else tr("剩餘時間：{n}s", n=math.ceil(seconds))
