# p2p — 區網節點發現與 TCP full-mesh 連線池

負責人：葉柏辰

## 概觀

- **做什麼**：用 UDP broadcast 在區網找到房間與節點，和同房間的每個節點維持一條 TCP 連線（full-mesh），
  送收 **raw bytes**，並通知上層節點加入 / 離開。
- **不做什麼**：不管封包格式（framing、JSON）、不管遊戲規則，也不決定「該送給誰」。
- **分層位置**：最底層（只依賴 `common`）。`streaming` 呼叫 p2p 送資料；p2p 收到資料時呼叫
  `streaming` 註冊的 callback（p2p **不會** import 任何上層模組）。
- **執行緒**：所有 API 都在背景 asyncio 執行緒呼叫（[ADR 0004](../../../docs/decisions/0004-threading-model.md)）。

> 目前狀態：**Prototype 已實作**（本 README 描述的 API 都可用，並有 `tests/p2p/` 測試）。

## 快速使用

```python
import asyncio

from pretend2paint.p2p import ConnectionPool


async def main() -> None:
    pool = ConnectionPool()  # peer_id 自動產生；預設開啟 UDP discovery

    pool.add_data_handler(lambda peer_id, data: print(peer_id, data))
    pool.add_peer_joined_handler(lambda peer_id: print("joined", peer_id))
    pool.add_peer_left_handler(lambda peer_id: print("left", peer_id))

    await pool.start()  # 開 TCP server + 開始廣播，之後同區網的節點會自動連上
    # await pool.connect("192.168.0.12", 50123)  # discovery 被擋時可手動連

    pool.send("some-peer-id", b"only for you")  # 單播
    pool.broadcast(b"hello everyone")  # 廣播（不可用於機密資訊）

    await asyncio.sleep(60)
    await pool.stop()


asyncio.run(main())
```

### 房間：開房、列出、加入（issue #7）

**房間 ID 就是開房者的 peer_id**，所以選定房間就等於知道房主：core 的 `server_id = room_id`。

```python
from pretend2paint.p2p import ConnectionPool, RoomBrowser, local_ip_addresses

# 開房者
pool = ConnectionPool.host_room("小明的房間")  # room == pool.peer_id
await pool.start()
print("別人可以輸入的 IP：", local_ip_addresses())
pool.set_room_info("小明的房間", players=3)  # 名單變動時更新
pool.set_room_info("小明的房間", open=False, players=3)  # 開始遊戲後

# 其他玩家：大廳
browser = RoomBrowser()
browser.add_rooms_changed_handler(lambda rooms: print(rooms))  # 由 __main__ 轉給 UI
await browser.start()
# info = browser.rooms[i]                      # 從清單選
# info = await browser.query("192.168.0.12")   # 或手動輸入開房者 IP
await browser.stop()

# 加入
pool = ConnectionPool(room=info.room_id)
await pool.start()
await pool.connect(info.host, info.port)  # 直接連房主；其他成員靠 discovery 自動連上
# core：PlayerEngine(pool.peer_id, server_id=info.room_id)
```

### 和 `streaming` 接起來（在 `__main__.py`）

```python
pool = ConnectionPool()
manager = StreamManager(pool)  # streaming 透過 pool.send / pool.broadcast 送
pool.add_data_handler(manager.handle_incoming_data)  # 收到 bytes 交給 streaming
pool.add_peer_left_handler(manager.remove_peer)  # 斷線時清掉 streaming 的接收 buffer
await pool.start()
```

## API

### `ConnectionPool(peer_id=None, *, room="default", host="0.0.0.0", port=0, discovery=True, discovery_port=50505, discovery_targets=None, discovery_interval=1.0, max_write_buffer=32 MiB, heartbeat_interval=2.0, heartbeat_timeout=10.0)`

一個 P2P 節點：UDP discovery + TCP 連線池。每個程式建立**一個**。

| 參數 | 型別 | 說明 |
| :--- | :--- | :--- |
| `peer_id` | `PlayerId \| None` | 自己的 id；省略時自動產生 uuid4 hex。**這個 id 就是全遊戲用的 `PlayerId`** |
| `room` | `str` | 房間 ID，只會和同 `room` 的節點互連。開房者的 `room` 是自己的 `peer_id`（用 `host_room()`），加入者用 `RoomInfo.room_id` |
| `host` | `str` | TCP 監聽位址 |
| `port` | `int` | TCP 監聽 port；`0` = 由系統挑，實際 port 由 discovery 公告 |
| `discovery` | `bool` | 是否啟用 UDP broadcast discovery |
| `discovery_port` | `int` | UDP discovery port（所有節點要一樣） |
| `discovery_targets` | `Sequence[tuple[str, int]] \| None` | announcement 送往的位址；預設 `255.255.255.255:discovery_port`。主要給測試用 |
| `discovery_interval` | `float` | 廣播間隔（秒） |
| `max_write_buffer` | `int` | 每條連線尚未送出的資料上限（bytes）。超過代表對方太久沒讀，會**主動斷線**並觸發 `peer_left` |
| `heartbeat_interval` | `float` | 心跳間隔（秒） |
| `heartbeat_timeout` | `float` | 連續幾秒沒收到對方任何資料（含心跳）就判定斷線。必須大於 `heartbeat_interval`，否則 `ValueError` |

#### 屬性

| 屬性 | 型別 | 說明 |
| :--- | :--- | :--- |
| `peer_id` | `PlayerId` | 自己的 id |
| `room` | `str` | 所在 room |
| `listen_port` | `int` | 實際監聽的 TCP port（`start()` 前為 0） |
| `peers` | `frozenset[PlayerId]` | 目前已連線（handshake 完成）的 peer，不含自己 |
| `is_running` | `bool` | 是否已 `start()` 且尚未 `stop()` |
| `is_room_owner` | `bool` | 自己是不是開房者（`room == peer_id`） |
| `room_info` | `RoomAd \| None` | 目前公告的房間資訊；不是開房者或還沒設定時為 `None` |
| `discovery_port` | `int \| None` | UDP discovery port；沒有啟用 discovery 時為 `None` |

#### `classmethod host_room(name: str, *, peer_id: PlayerId | None = None, **kwargs) -> ConnectionPool`
- 用途：建立開房者的連線池：`room` 設成自己的 `peer_id`，並公告房間名稱。其餘參數同建構子（不可傳 `room`）。
- 例外 / 錯誤：`ValueError`：房間名稱不是 1～32 字，或傳了 `room`。

#### `set_room_info(name: str, *, open: bool = True, players: int = 0) -> None`
- 用途：開房者更新 discovery 公告裡的房間資訊，會立刻廣播一次。**只放公開資訊**。
- 何時呼叫：名單變動時更新 `players`；開始遊戲後設 `open=False`。
- 例外 / 錯誤：`ValueError`：不是開房者，或參數不合法。

#### `async start() -> None`
- 用途：開 TCP server，並開始 UDP discovery（廣播自己、收到別人的公告就自動連線）。
- 何時呼叫：註冊完 callback 之後、遊戲開始之前。
- 執行緒：asyncio 執行緒，`await`。
- 例外 / 錯誤：`RuntimeError`：重複 start；`OSError`：port 被占用等。

#### `async stop() -> None`
- 用途：關閉所有連線、server 與 discovery。
- 何時呼叫：程式結束時。可重複呼叫。
- 執行緒：asyncio 執行緒，`await`。
- 注意：自己 `stop()` **不會**觸發 `peer_left` callback。

#### `async connect(host: str, port: int) -> PlayerId`
- 用途：手動連到某個節點（例如學校 Wi-Fi 擋 UDP broadcast 時輸入對方 IP:port）。
- 回傳：對方的 `peer_id`；已連線過則回傳既有 id，不會產生第二條連線。
- 執行緒：asyncio 執行緒，`await`。
- 例外 / 錯誤：`RuntimeError`：尚未 `start()`；`OSError` / `TimeoutError`：連不上；
  `HandshakeError`：對方不是本程式、`room` 不同、或連到自己。

#### `send(peer_id: PlayerId, data: bytes) -> None`
- 用途：**單播**，只送給一個 peer。答案、提示、間諜身分、`REVEAL` 前的畫作都必須用這個
  （[ADR 0005](../../../docs/decisions/0005-secret-information.md)）。
- 執行緒：asyncio 執行緒，同步呼叫、不會阻塞（放進寫入緩衝區後立即返回，不等對方收到）。
- 例外 / 錯誤：`TypeError`：`data` 不是 bytes-like；`PeerNotConnectedError`：該 peer 不在線。
- 注意：緩衝區超過 `max_write_buffer` 時會斷開該連線（之後收到 `peer_left`），不會丟例外。

#### `send_many(peer_ids: Iterable[PlayerId], data: bytes) -> None`
- 用途：送給多個指定 peer（重複的 id 只送一次）。
- 執行緒：同 `send`。
- 例外 / 錯誤：`ValueError`：`peer_ids` 為空（**空清單不等於全部**，避免機密誤廣播）；
  `TypeError`：`peer_ids` 是字串；`PeerNotConnectedError`：任一 peer 不在線，此時**整批都不送**。

#### `broadcast(data: bytes) -> None`
- 用途：送給所有已連線的 peer（不含自己）。**不可用於機密資訊。**
- 執行緒：同 `send`。
- 例外 / 錯誤：`TypeError`：`data` 不是 bytes-like。沒有任何 peer 時不做事。

#### `async drain(peer_id: PlayerId | None = None) -> None`
- 用途：等待寫入緩衝消化（資料交給作業系統送出）。`peer_id=None` 表示等所有 peer。
- 何時呼叫：連續送大量資料（例如畫作快照）之後 `await pool.drain()`，避免緩衝區一直成長。小訊息不用呼叫。
- 執行緒：asyncio 執行緒，`await`。
- 例外 / 錯誤：`PeerNotConnectedError`：指定的 peer 不在線。等待中連線斷掉不會丟例外（會另外收到 `peer_left`）。

### `RoomBrowser(*, discovery_port=50505, ttl=3.5)`
大廳用：只監聽 discovery，不加入任何房間，收到開房者的公告就加進清單。房間成員的公告不會出現在清單。
加入房間後請 `stop()`。所有方法都在背景 asyncio 執行緒呼叫。

| 參數 | 型別 | 說明 |
| :--- | :--- | :--- |
| `discovery_port` | `int` | 要和 `ConnectionPool` 的 `discovery_port` 相同 |
| `ttl` | `float` | 超過幾秒沒再看到某房間的公告，就從清單移除 |

| 成員 | 說明 |
| :--- | :--- |
| `async start()` / `async stop()` | 開始 / 停止監聽。`start()` 重複呼叫丟 `RuntimeError`；`stop()` 可重複呼叫並清空清單 |
| `rooms -> list[RoomInfo]` | 目前看得到的房間，依名稱排序 |
| `add_rooms_changed_handler(handler)` | `RoomsChangedHandler = Callable[[list[RoomInfo]], None]`，房間新增、更新、消失時呼叫 |
| `async query(host, *, port=None, timeout=2.0) -> RoomInfo` | 手動輸入開房者 IP：直接詢問那台，區網擋廣播時也能用。`TimeoutError`：對方沒有回覆（不是開房者、被防火牆擋、IP 打錯）；`RuntimeError`：尚未 `start()` |

### `RoomInfo`（frozen dataclass）
| 欄位 | 型別 | 說明 |
| :--- | :--- | :--- |
| `room_id` | `PlayerId` | 房間 ID，**等於開房者的 peer_id，也就是 core 的 `server_id`** |
| `name` | `str` | 房間名稱 |
| `open` | `bool` | 是否還接受加入 |
| `players` | `int` | 目前人數（開房者回報） |
| `host` / `port` | `str` / `int` | 開房者的 IP 與 TCP port，加入時 `await pool.connect(host, port)` |

### `RoomAd(name: str, open: bool = True, players: int = 0)`
`ConnectionPool.room_info` 的型別（frozen dataclass）。

### `local_ip_addresses() -> list[str]`
本機的區網 IPv4 位址（不含 127.x）。給開房者顯示，讓別人手動輸入；找不到時回傳空 list。

### 已知限制：身分沒有加密驗證
p2p 的 peer_id 是各節點自己宣告的，改過程式的人可以冒用別人的 peer_id（包括房主）。
這與 ADR 0007「開房者可以作弊」是同一個等級，課堂專案接受。

### 例外

| 例外 | 說明 |
| :--- | :--- |
| `P2PError` | p2p 所有例外的基底類別 |
| `PeerNotConnectedError(P2PError, LookupError)` | 指定的 peer 沒有連線 |
| `HandshakeError(P2PError)` | 連線後 handshake 失敗 |

### Callback / 事件

用 `add_*_handler()` 註冊，可註冊多個，依註冊順序呼叫。全部在 asyncio 執行緒被呼叫，
**不可阻塞**；callback 丟出的例外會被記錄（`logging`）後忽略，不會讓連線或 event loop 掛掉。

| 註冊方法 | Callback 簽名 | 什麼時候被呼叫 |
| :--- | :--- | :--- |
| `add_data_handler(handler)` | `DataHandler = Callable[[PlayerId, bytes], None]` | 收到某個 peer 的資料。**bytes 是 TCP 串流的任意片段**，可能半包或黏包，由 streaming 負責 framing |
| `add_peer_joined_handler(handler)` | `PeerHandler = Callable[[PlayerId], None]` | 與某 peer 的 TCP 連線建立且 handshake 完成 |
| `add_peer_left_handler(handler)` | `PeerHandler = Callable[[PlayerId], None]` | 與某 peer 的連線斷開，見下方「斷線偵測」 |

保證：

- 同一個 peer 的 `data` 依送出順序抵達（TCP）。
- 同一個 peer 在 `joined` 之後才會有 `data`，`left` 之後不再有 `data`。
- 兩個節點之間只會有一條連線：雙方同時互連時，會保留由 `peer_id` 較小一方發起的那條，
  且不會重複觸發 `joined` / `left`。被淘汰的那條會先半關閉、把對方已送出的資料讀完再關，
  **不會丟資料**。discovery 看到對方後也會先等 2 個公告間隔才撥號，讓對方的手動 `connect()` 先完成，
  盡量不產生重複連線。
- 同一個 peer 的 `joined` 與 `left` 一定**交替出現**，不會連續收到兩次 `left`；自己 `stop()` 不觸發 `left`。

### 斷線偵測

| 情況 | 多久收到 `peer_left` |
| :--- | :--- |
| 對方程式正常結束、當掉、被強制結束 | 立刻（作業系統會關閉連線） |
| 對方電腦斷電、Wi-Fi 中斷、休眠、程式卡死 | 最多約 `heartbeat_timeout`（預設 10 秒） |
| 對方太久沒讀資料、未送出資料超過 `max_write_buffer` | 立刻 |
| 網路短暫中斷，不到 `heartbeat_timeout` | **不會**觸發；TCP 自動重送，資料只是晚到 |

- `peer_left` 是**每條連線各自判斷**的。斷線的那台也會對所有人收到 `peer_left`。
- 被判定斷線後，如果對方網路恢復，discovery 會**自動重新連上並再發一次 `joined`**。
  所以同一個 peer_id 可能出現「`left` → `joined` → `left`」。遊戲中不支援重連，
  由 core 拒絕重新加入的人並忽略它之後的 `left`（見 #8）。

## 運作方式（給好奇的人）

1. **Discovery**：每隔 `discovery_interval` 秒對 `255.255.255.255:discovery_port` 廣播
   `{"app", "v", "kind": "announce", "peer_id", "room", "port"}`（JSON），開房者另外帶
   `"host": {"name", "open", "players"}`（且必須 `room == peer_id`）。收到同 `room` 的公告後，
   由 `peer_id` 較小的一方主動用 TCP 連線。`RoomBrowser.query()` 從臨時 port 送
   `{"app", "v", "kind": "query"}` 到開房者的 discovery port，開房者直接把自己的公告單播回去。
2. **Handshake**：TCP 連上後雙方互送 `b"P2PH" + 2-byte 長度 + JSON {"peer_id", "room", "port"}`，
   驗證通過才算 `joined`。
3. **之後**連線上傳 p2p frame：`1-byte type + 4-byte length + payload`。`DATA`（0x01）的 payload
   是上層給的 raw bytes（大資料會切成每塊最多 64 KiB），`PING`（0x02）是心跳、payload 為空。
   心跳每 `heartbeat_interval` 秒送一次；收到任何 frame 都算「對方還活著」。
   上層只會拿到 `DATA` 的內容，看不到 frame 與心跳。

以上格式只在 p2p 內部使用，與 [protocol.md](../../../docs/protocol.md) 的 streaming 封包無關。

## 實機測試工具

在多台電腦（同一個區網 / Wi-Fi）各開一個：

```bash
uv run python -m pretend2paint.p2p --create "小明的房間"   # 開房
uv run python -m pretend2paint.p2p --rooms                 # 列出區網上的房間
uv run python -m pretend2paint.p2p --join <room_id 開頭>    # 從清單加入
uv run python -m pretend2paint.p2p --join <開房者 IP>      # 手動輸入 IP 加入
uv run python -m pretend2paint.p2p                         # 不分房間，所有節點互連
uv run python -m pretend2paint.p2p --help                  # 所有參數
```

| 輸入 | 動作 |
| :--- | :--- |
| `文字` | 廣播給所有 peer |
| `/to <peer_id 開頭> <文字>` | 只送給一個 peer |
| `/connect <IP> <port>` | 手動連線（discovery 被擋時） |
| `/peers` | 列出已連線的 peer |
| `/big <MiB>` | 送一筆大資料給所有人並量測速度 |
| `/quit` | 離開 |

測試清單：

1. 一台 `--create`，其他台 `--rooms` 看得到房間；用 `--join` 加入後，所有人彼此出現 `* joined`。
   `--rooms` 看不到 → 改用 `--join <開房者 IP>`（開房者畫面上有印 IP）。
2. 沒有出現：用畫面上印的 IP 與 port 打 `/connect`。可以連上 → 網路擋了 UDP broadcast；連不上 → 防火牆或 AP 隔離（client isolation）。
3. `/to` 只有指定的那台收到；一般文字所有人都收到。
4. `/big 20` 對方收到 `<20,971,520 bytes>`。
5. 一台 `/quit` 或直接關掉視窗，其他台出現 `* left`。

> Windows 第一次執行會跳出防火牆詢問，請允許 Python 使用**私人網路**；學校 Wi-Fi 如果被認定成公用網路，也要允許公用網路。
> 這個工具的訊息以換行分隔，只用來測 p2p，與 streaming 的封包格式無關。

## 與其他模組的約定

**提供給 `streaming`**：

- 符合 streaming 的 `ConnectionPool` Protocol：`send(peer_id, data)`、`broadcast(data)`；另外多提供
  `send_many(peer_ids, data)`。
- 收到資料呼叫 `handle_incoming_data(peer_id, raw_bytes)`、斷線呼叫 `remove_peer(peer_id)`
  ——由 `__main__.py` 用 `add_data_handler` / `add_peer_left_handler` 接上。

**提供給 `core` / `ui`**（透過 `__main__.py` 轉接、經 `queue.Queue` 給 UI）：

- `peer_id` 就是 `PlayerId`；`peers` 是目前在線名單。
- **`server_id` = 選定房間的 `RoomInfo.room_id`**；開房者自己的 `server_id` 就是自己的 `peer_id`（#7）。
- UI 的大廳：房間清單來自 `RoomBrowser`；手動加入輸入開房者 IP（`query()`）；開房者的等待畫面顯示
  `local_ip_addresses()`。
- `peer_joined` / `peer_left` 可用於大廳名單與斷線處理。**房主斷線**時 p2p 只通知
  `peer_left(host_id)`；依 #8，遊戲直接結束。

**需要別人提供**：無。

## 尚未完成

- [x] 寫入的背壓：`drain()` 與 `max_write_buffer`
- [ ] 斷線自動重連（目前靠 discovery 再次公告後重新連上，會得到新的 `joined`）
- [x] Heartbeat：2 秒一次、10 秒沒回應判定斷線（#8 核准）
- [x] 房間清單：`host_room()`、`RoomBrowser`、手動輸入 IP（#7 核准）
- [ ] 實機多台電腦、跨作業系統（Windows / macOS）的區網測試：用上面的實機測試工具
