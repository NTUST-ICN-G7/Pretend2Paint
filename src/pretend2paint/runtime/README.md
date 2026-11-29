# runtime — 背景執行緒：接起 p2p、streaming、core

負責人：team leader（大廳與接線）、Core A（遊戲中各訊息的對應）

## 概觀
在背景 asyncio 執行緒把 p2p、streaming、core 接起來（core/DESIGN.md 第 2 節、ADR 0004）：
大廳列出房間、開房、加入；房間內把收到的封包交給 `GameServer` / `PlayerEngine`，再執行它們回傳的 Effect。
不做遊戲規則判斷、不碰畫面。

分層：`ui | runtime > core > streaming > p2p > common`。ui 與 runtime 互不 import，只透過兩個 `queue.Queue` 溝通，
契約定義在 [`common/app.py`](../common/app.py)。

## 快速使用

```python
import queue

from pretend2paint.common.app import CreateRoom, EnterRoom, RoomsUpdated
from pretend2paint.core.flow import StartGame, ViewChanged
from pretend2paint.runtime import RuntimeThread

net_queue, ui_queue = queue.Queue(), queue.Queue()
runtime = RuntimeThread(net_queue, ui_queue)
runtime.start()  # 背景執行緒開始列出房間

net_queue.put(CreateRoom("小明的房間", "小明"))  # 開房（或 EnterRoom("阿華", room_id=...)）
net_queue.put(StartGame())  # core 的 UiCommand 直接放進來

event = ui_queue.get()  # RoomsUpdated / RoomEntered / ViewChanged / GameOver / AppError ...
runtime.stop()
```

文字介面（tkinter 主程式完成前用來實機測試）：`uv run python -m pretend2paint`，輸入 `help` 看指令。

## API

### `RuntimeThread(net_queue, ui_queue, options=None)`
在背景執行緒跑 `GameRuntime`。

| 參數 | 型別 | 說明 |
| :--- | :--- | :--- |
| `net_queue` | `queue.Queue` | UI → runtime：`AppCommand`（`common/app.py`）或 core 的 `UiCommand` |
| `ui_queue` | `queue.Queue` | runtime → UI：`AppEvent`（`common/app.py`）、core 的 `ViewChanged`、`GameOver` |
| `options` | `RuntimeOptions \| None` | 網路設定 |

#### `start() -> None`
- 用途：啟動背景執行緒，立刻返回；開始後會持續送 `RoomsUpdated`。
- 執行緒：主執行緒呼叫。
- 例外 / 錯誤：`RuntimeError`：重複啟動。

#### `stop(timeout=5.0) -> None`
- 用途：送出 `Shutdown` 並等背景執行緒結束。可重複呼叫。
- 執行緒：主執行緒呼叫。

#### `is_alive -> bool`
背景執行緒是否還在跑。

### `GameRuntime(ui_queue, options=None)`
`RuntimeThread` 裡實際做事的物件；所有方法在同一條 asyncio 執行緒呼叫。一般不用直接用，測試時可以在同一個 event loop 開多個。

| 成員 | 說明 |
| :--- | :--- |
| `async start()` / `async stop()` | 進入大廳（列房間）/ 離開房間並停止所有網路活動 |
| `async handle_command(command)` | 處理一個 `AppCommand` 或 `UiCommand`。錯誤以 `AppError` 放進 ui_queue，不丟例外 |
| `my_id` | 房間內自己的 peer_id；不在房間時為 `None` |

### `RuntimeOptions`（frozen dataclass）
`discovery_port`、`discovery_targets`、`discovery_interval`、`listen_host`、`seed`。全部預設 `None`＝用 p2p 的預設值；主要給測試與實機除錯。

### Queue 契約

**net_queue（UI → runtime）**

| 指令 | 何時送 |
| :--- | :--- |
| `CreateRoom(room_name, nickname)` | 開房。自己會跑 GameServer，並用 `nickname` 加入 |
| `EnterRoom(nickname, room_id=..., address=...)` | 加入房間：`room_id` 從房間清單選，或 `address` 手動輸入開房者 IP |
| `LeaveRoom()` | 離開房間，回到大廳 |
| `Shutdown()` | 結束（`RuntimeThread.stop()` 會送） |
| core 的 `UiCommand` | `UpdateConfig`、`StartGame`、`NextRound`、`SubmitDrawing`、`FlagDrawing`、`CastVote`、`GuessWord`，原封不動交給 PlayerEngine |

**ui_queue（runtime → UI）**

| 事件 | 意義 |
| :--- | :--- |
| `RoomsUpdated(rooms)` | 房間清單（`RoomListing`）有變動；只在大廳時送 |
| `RoomEntered(room_id, my_id, is_owner, local_ips)` | 已連上房間；之後畫面看 `PlayerView`。開房者顯示 `local_ips` 讓別人手動輸入 |
| `RoomLeft()` | 已離開房間 |
| `AppError(message)` | 要顯示給使用者的錯誤（連不上、找不到房間、操作被伺服器拒絕…） |
| core 的 `ViewChanged(view)` | 新的 `PlayerView`，畫面照它重畫 |
| core 的 `GameOver(reason)` | 遊戲結束 |

## 與其他模組的約定
- **ui**：照上面的 queue 契約做主程式，在主執行緒定時從 ui_queue 取事件（例如 tkinter 的 `after()`）。不要 import runtime。
- **core**：runtime 只呼叫 `GameServer.handle()` / `PlayerEngine.handle()` 並執行 Effect；`server_id` = 房間 ID（issue #7）。
- **streaming**：core 的 `MessageType` 與 `PacketType` 的對應在 `messages.py`。**目前只接了大廳與 `ROUND_STATE_SYNC`**；
  其他遊戲訊息要等 streaming 依 core/DESIGN.md 第 7 節補齊封包後，在 `messages.py` 各加一列。在那之前送不出去的訊息只記 error log。
- **p2p**：`ConnectionPool.host_room()`、`RoomBrowser`、`local_ip_addresses()`。

## 尚未完成
- [ ] 遊戲中訊息的對照（DEAL_WORD、CANVAS_SNAPSHOT、REVIEW_*、GALLERY、VOTE*、SPY_*、ROUND_RESULT、GAME_OVER、NEXT_ROUND），等 streaming 補齊封包
- [ ] `Rejected` 回覆給遠端玩家（等 `ACTION_RESULT` 封包，DESIGN 7.3）
- [ ] 題庫載入（`words.json` → `WordBank.from_records`）與 GameServer 的新簽名（等 Core A）
- [ ] tkinter 主程式接上 queue（UI 組）
