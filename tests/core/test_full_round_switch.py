import random

from pretend2paint.core.flow import GameServer
from pretend2paint.runtime import RuntimeOptions


def test_galleries_stay_closed_unless_the_host_opts_in() -> None:
    assert not GameServer("host", random.Random(1))._gallery_permitted()
    assert GameServer("host", random.Random(1), galleries=True)._gallery_permitted()
    assert RuntimeOptions().full_round is False
