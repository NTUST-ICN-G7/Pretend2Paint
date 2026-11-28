"""pytest 共用工具。

測試用的假網路：把 GameServer 和多個 PlayerEngine 接起來，不用真的 socket。

Unicast / Broadcast 會變成對方的 MessageReceived，並依訊息方向交給伺服器或玩家，
跟 runtime 之後要做的事一樣。開房者自己的訊息也走這裡（本機轉交）。
"""

import random
from collections import deque
from collections.abc import Callable

import pytest

from pretend2paint.common.types import PlayerId
from pretend2paint.core.flow import (
    Broadcast,
    Direction,
    GameServer,
    MessageReceived,
    PlayerEngine,
    Rejected,
    Unicast,
)
from pretend2paint.core.flow.effects import Effect
from pretend2paint.core.flow.events import Event


class FakeNetwork:
    def __init__(self, owner: PlayerId, seed: int = 1) -> None:
        self.owner = owner
        self.server = GameServer(owner, random.Random(seed))
        self.players: dict[PlayerId, PlayerEngine] = {}
        self.rejections: list[Rejected] = []
        self.sent: list[tuple[PlayerId, Unicast | Broadcast]] = []
        """(送出的人, 訊息)，讓測試檢查有沒有洩漏秘密。"""
        self.add_player(owner)

    def add_player(self, pid: PlayerId) -> PlayerEngine:
        self.players[pid] = PlayerEngine(pid, server_id=self.owner)
        return self.players[pid]

    def ui(self, pid: PlayerId, command: Event) -> None:
        """模擬玩家 pid 在 UI 上的操作，並把所有連鎖訊息送完。"""
        self._run([(pid, False, command)])

    def _run(self, queue_init: list[tuple[PlayerId, bool, Event]]) -> None:
        # (誰處理, 是否交給伺服器, 事件)
        queue = deque(queue_init)
        while queue:
            who, to_server, event = queue.popleft()
            engine = self.server if to_server else self.players[who]
            effects: list[Effect] = engine.handle(event)
            sender = self.owner if to_server else who
            for effect in effects:
                match effect:
                    case Unicast(to=to, message_type=kind, payload=payload):
                        self.sent.append((sender, effect))
                        msg = MessageReceived(sender, kind, payload)
                        queue.append((to, kind.direction is Direction.TO_SERVER, msg))
                    case Broadcast(message_type=kind, payload=payload):
                        self.sent.append((sender, effect))
                        for pid in list(self.players):
                            queue.append((pid, False, MessageReceived(sender, kind, payload)))
                    case Rejected():
                        self.rejections.append(effect)
                    case _:
                        pass


@pytest.fixture
def make_net() -> Callable[..., FakeNetwork]:
    """建立假網路：make_net(owner="p0")。"""
    return FakeNetwork
