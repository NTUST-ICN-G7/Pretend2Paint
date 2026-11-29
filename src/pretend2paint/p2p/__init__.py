"""P2P Infra：node discovery、房間清單與 TCP connection pool。

公開 API 見同目錄的 README.md。其他模組只能 import 這裡匯出的名稱。
"""

from .messages import RoomAd
from .netinfo import local_ip_addresses
from .pool import (
    ConnectionPool,
    DataHandler,
    HandshakeError,
    P2PError,
    PeerHandler,
    PeerNotConnectedError,
)
from .rooms import RoomBrowser, RoomInfo, RoomsChangedHandler

__all__ = [
    "ConnectionPool",
    "DataHandler",
    "HandshakeError",
    "P2PError",
    "PeerHandler",
    "PeerNotConnectedError",
    "RoomAd",
    "RoomBrowser",
    "RoomInfo",
    "RoomsChangedHandler",
    "local_ip_addresses",
]
