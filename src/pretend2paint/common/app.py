"""UI 與 runtime 之間的 queue 契約（大廳與連線層級）。

`ui` 和 `runtime` 是並列的兩層，互相不能 import（見 pyproject 的分層設定），
所以兩邊共用的指令與事件定義在這裡。

- **net_queue（UI → runtime）**：放 `AppCommand`（本檔），或 core 的 `UiCommand`
  （`UpdateConfig`、`StartGame`、`SubmitDrawing`…，由 runtime 交給 PlayerEngine）。
- **ui_queue（runtime → UI）**：放 `AppEvent`（本檔），或 core 的 `ViewChanged` / `GameOver`。

遊戲中的畫面一律看 core 的 `PlayerView`；這裡只處理「還沒進房間」與連線層級的事。
"""

from dataclasses import dataclass

from pretend2paint.common.types import PlayerId

# ---------------------------------------------------------------- UI → runtime


@dataclass(frozen=True, slots=True)
class CreateRoom:
    """開房：自己當開房者（房主程式會跑 GameServer），並用 `nickname` 加入。"""

    room_name: str
    nickname: str


@dataclass(frozen=True, slots=True)
class EnterRoom:
    """加入房間。`room_id` 與 `address` 擇一。

    - `room_id`：從 `RoomsUpdated.rooms` 選的房間。
    - `address`：手動輸入開房者 IP（可寫 `IP:port` 指定 discovery port，一般不用）。
    """

    nickname: str
    room_id: PlayerId | None = None
    address: str | None = None


@dataclass(frozen=True, slots=True)
class LeaveRoom:
    """離開目前的房間，回到大廳（重新開始列出房間）。"""


@dataclass(frozen=True, slots=True)
class Shutdown:
    """關閉 runtime（程式結束前送）。"""


type AppCommand = CreateRoom | EnterRoom | LeaveRoom | Shutdown
"""runtime 層級的指令。"""

# ---------------------------------------------------------------- runtime → UI


@dataclass(frozen=True, slots=True)
class RoomListing:
    """大廳清單上的一個房間（公開資訊）。"""

    room_id: PlayerId
    """房間 ID，等於開房者的 peer_id。"""
    name: str
    open: bool
    """是否還接受加入。"""
    players: int
    host: str
    """開房者 IP。"""


@dataclass(frozen=True, slots=True)
class RoomsUpdated:
    """大廳的房間清單有變動（依名稱排序）。只在還沒進房間時會送。"""

    rooms: tuple[RoomListing, ...]


@dataclass(frozen=True, slots=True)
class RoomEntered:
    """已連上房間（開房或加入成功），之後畫面改看 core 的 `PlayerView`。"""

    room_id: PlayerId
    my_id: PlayerId
    is_owner: bool
    """自己是不是開房者（只用來決定是否顯示 IP；權限以 PlayerView 為準）。"""
    local_ips: tuple[str, ...]
    """本機 IP，開房者顯示給別人手動輸入。"""


@dataclass(frozen=True, slots=True)
class RoomLeft:
    """已離開房間，回到大廳。"""


@dataclass(frozen=True, slots=True)
class AppError:
    """要顯示給使用者的錯誤（連不上、找不到房間、開房失敗…）。"""

    message: str


type AppEvent = RoomsUpdated | RoomEntered | RoomLeft | AppError
"""runtime 層級的事件。"""
