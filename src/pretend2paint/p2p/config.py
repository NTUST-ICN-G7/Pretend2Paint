"""P2P 的設定常數，集中在這裡，不要散落在各檔案。"""

from typing import Final

APP_ID: Final = "pretend2paint"
"""Discovery 與 handshake 用的應用程式識別字，用來忽略其他程式的封包。"""

PROTOCOL_VERSION: Final = 3
"""p2p 自己的版本號（handshake / discovery 格式），與 streaming 的封包格式無關。"""

DEFAULT_ROOM: Final = "default"
"""預設的房間（網路分區）名稱。同一區網內不同 room 的節點不會互連。"""

# ---------------------------------------------------------------- TCP
DEFAULT_LISTEN_HOST: Final = "0.0.0.0"
DEFAULT_TCP_PORT: Final = 0
"""0 = 由作業系統挑一個空的 port，實際 port 會透過 discovery 公告。"""

CONNECT_TIMEOUT: Final = 3.0
"""主動連線的逾時秒數。"""

HANDSHAKE_TIMEOUT: Final = 3.0
"""等待對方 handshake 的逾時秒數。"""

RETIRED_DRAIN_TIMEOUT: Final = 3.0
"""重複連線被淘汰後，最多等幾秒把對方已送出的資料讀完，之後強制關閉。"""

DIAL_DELAY_INTERVALS: Final = 2
"""discovery 看到對方後，要持續看到幾個公告間隔、仍沒連上，才主動撥號。

對方通常會先手動 `connect()`（例如加入房間），這樣可以避免兩邊同時連造成重複連線。
"""

MAX_FRAME_SIZE: Final = 64 * 1024
"""handshake 之後每個 p2p frame 的 payload 上限（bytes）；較大的資料會切成多個 frame。"""

HEARTBEAT_INTERVAL: Final = 2.0
"""每隔幾秒對每條連線送一次心跳。"""

HEARTBEAT_TIMEOUT: Final = 10.0
"""連續幾秒沒收到對方任何資料（含心跳）就判定斷線，觸發 `peer_left`。見 issue #8。"""

MAX_WRITE_BUFFER: Final = 32 * 1024 * 1024
"""每條連線尚未送出的資料上限（bytes）。超過代表對方太久沒讀，直接斷線保護記憶體。"""

# ---------------------------------------------------------------- Handshake
HANDSHAKE_MAGIC: Final = b"P2PH"
"""Handshake frame 的開頭，用來辨識不是本程式的連線。"""

HANDSHAKE_MAX_SIZE: Final = 4 * 1024
"""Handshake JSON 的長度上限（bytes）。"""

# ---------------------------------------------------------------- UDP discovery
DEFAULT_DISCOVERY_PORT: Final = 50_505
"""UDP discovery 使用的 port（所有節點相同）。"""

DISCOVERY_BROADCAST_ADDR: Final = "255.255.255.255"

DISCOVERY_INTERVAL: Final = 1.0
"""每隔幾秒廣播一次自己的存在。"""

DISCOVERY_MAX_SIZE: Final = 1024
"""Discovery datagram 的長度上限（bytes）。"""

ROOM_NAME_MAX_LEN: Final = 32
"""房間名稱的最大字元數。"""

ROOM_TTL: Final = 3.5
"""RoomBrowser：超過幾秒沒再看到房間公告就從清單移除。"""

QUERY_TIMEOUT: Final = 2.0
"""RoomBrowser.query()：等開房者回覆的秒數。"""
