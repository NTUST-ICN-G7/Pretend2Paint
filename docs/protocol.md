# 通訊協定

> 這份文件是封包格式的**唯一來源**。新增或修改封包時，必須同一個 PR 內同步更新：
> 本文件、`streaming/protocol.py`、送出端與接收端的測試。（agent 請使用 `add-packet-type` skill）

負責模組：`streaming`（李昇原、黃佑竣）

## Framing

每個封包 = 7 bytes header + JSON payload（UTF-8，頂層必須是 JSON 物件）。整數皆為 network byte order（big-endian）。

| 欄位 | 大小 | 說明 |
| :--- | :--- | :--- |
| Magic | 2 bytes | 固定 `0x49 0x43`（`"IC"`） |
| Type | 1 byte | 封包類型，見下表 |
| Length | 4 bytes | payload 長度（bytes），上限 4 MiB（`MAX_PAYLOAD_SIZE`） |
| Payload | Length bytes | JSON 物件 |

## 封包類型

傳送方式：**廣播** = 發給房間所有人；**單播** = 只發給特定玩家；**→ 房主** = 只發給房主。
streaming 的程式允許 `ROOM_STATE`、`ROUND_STATE_SYNC`、`ROUND_RESULT`、`VOTE_RESULT` 與 `GAME_OVER` 廣播，其餘一律要明確指定對象。

**遊戲中封包**（標 † 者）都帶 `match_id: str`、`attempt_id: int`（下表省略不寫）；型別不符 streaming 會丟棄，編號是否等於目前的場次由 Core 比對。

| Type | 名稱 | 方向 | 傳送方式 | Payload |
| :--- | :--- | :--- | :--- | :--- |
| `0x01` | `DRAW_STROKE` | — | **已淘汰** | core 不再使用（ADR 0008）。編號保留，不可重新分配 |
| `0x02` | `SPY_SELECT_REF` | — | **已淘汰** | 參考圖改由房主自動抽選。編號保留，不可重新分配 |
| `0x03` | `ROUND_STATE_SYNC` | 房主 → 所有人 | 廣播 | `{"state": str}` 或下述完整同步格式 |
| `0x04` | `CANVAS_SNAPSHOT` † | 玩家 → 房主 | → 房主 | `{"drawing": object}`：自己的畫（`{strokes: [...]}`，內容由 Core 的 `drawing_codec` 檢查），可重複送 |
| `0x05` | `DEAL_WORD` † | 房主 → 每位玩家 | **單播，一次一人** | `{"role": "civilian"｜"spy", "text": str}`：一般玩家收到答案，間諜收到提示；`role` 只表示收件者自己的角色 |
| `0x06` | `SPY_REFERENCE` † | 房主 → 間諜 | **單播，一次一人** | `{"drawing": object}`：自動抽到的參考圖，**不含作者** |
| `0x07` | `VOTE` † | 玩家 → 房主 | → 房主 | `{"label": str｜null}`：匿名畫作編號，`null` = 主動棄票 |
| `0x08` | `SPY_GUESS` † | 間諜 → 房主 | → 房主 | `{"text": str}` |
| `0x09` | `ROUND_RESULT` | 房主 → 所有人 | 廣播 | 回合結算，欄位見下方 |
| `0x0A` | `JOIN_ROOM` | 玩家 → 房主 | 單播 | `{nickname: str, protocol_version: int}`，可附 `req` |
| `0x0B` | `ROOM_STATE` | 房主 → 全房 | 廣播 | `{owner: PlayerId, accepting: bool, players: [{id: PlayerId, nickname: str}], settings: object, protocol_version: int}` |
| `0x0C` | `UPDATE_CONFIG` | 開房者 → 房主程式 | 單播 | `{settings: object}`，只含本次變更；可附 `req` |
| `0x0D` | `START_GAME` | 開房者 → 房主程式 | 單播 | 空物件 `{}`；可附 `req` |
| `0x0E` | `NEXT_ROUND` † | 開房者 → 房主程式 | 單播 | 只有 `match_id`、`attempt_id`（只在 `ROUND_END` 有效，由 Core 判斷） |
| `0x0F` | `REVIEW_ITEM` † | 房主 → 審查者 | **單播，一次一人** | `{"label": str, "drawing": object, "index": int, "total": int, "flags_left": int}`：1 張畫＋匿名編號，**不含作者** |
| `0x10` | `REVIEW_FLAG` † | 玩家 → 房主 | → 房主 | `{"label": str}`：檢舉該編號的畫 |
| `0x11` | `GALLERY` † | 房主 → 一般玩家 | **單播，一次一人** | `{"items": [{"label": str, "drawing": object}], "safe_label": str｜null, "options": [str]}`，**不含作者**。`options` = 收件者可以投的匿名編號：不重複，且都是 `items` 裡的 `label`（Core 排除自己的畫與不可投的清白圖）；`items` 的 `label` 不可重複 |
| `0x12` | `VOTE_RESULT` † | 房主 → 所有人 | 廣播 | `{"status": "spy_escaped"｜"spy_caught"｜"tie"}`：只公開狀態，不含誰投給誰；沒有有效票時也送 `tie` |
| `0x13` | `SPY_GALLERY` † | 房主 → 間諜 | **單播，一次一人** | `{"items": [{"label": str, "drawing": object}]}`，**不含作者** |
| `0x14` | `GAME_OVER` | 房主 → 所有人 | 廣播 | `{"reason": "finished"｜"host_left"｜"not_enough_players", "ranking": list}`（沒有 `match_id`／`attempt_id`） |
| `0x15` | `ACTION_RESULT` | 房主 → 送出者 | **單播，一次一人** | `{req: int, action: str, accepted: bool, reason: str｜null, attempt_id: int｜null}`：操作回執（待核准，DESIGN.md 7.3）。接受時 `reason` 必為 `null`，被拒絕時是非空的 Core `RejectReason` 值；大廳的操作 `attempt_id` 為 `null`；**沒有** `match_id` |

大廳封包沿用 Core #22／#23 的欄位並只傳公開設定。`UPDATE_CONFIG` 可帶 `rounds: int`、`phase_seconds: {階段名稱: 秒數}`。`ROOM_STATE.settings` 另可帶 `min_players: int`、`max_players: int`。StreamManager 會核對房間公告中的 owner 與實際傳送者。Core 仍須依選定房間的 server_id 確認來源、檢查操作權限，以及處理暱稱重複與人數規則。

`ROUND_STATE_SYNC` 支援兩種格式。舊呼叫只送 `state`。完整同步送 `phase`、`match_id: str`、`attempt_id: int`、`round_no: int`、`total_rounds: int`、`seconds_left: number | null`，並附相同的 `state` 供舊端讀取。新版接收端也接受只有完整欄位、未附 `state` 的訊息。當局與來源由 Core 比對。

`DEAL_WORD` 的 `role` 必填（`civilian` 或 `spy`）。`SPY_REFERENCE`、`REVIEW_ITEM`、`GALLERY`、`SPY_GALLERY` 是**匿名封包**：欄位固定，多出任何欄位（例如 `author`、`role`）一律丟棄。

### 協定版本與操作編號（DESIGN.md 7.3）

- **`protocol_version`**（`int`）：`JOIN_ROOM` 與 `ROOM_STATE` 由 StreamManager 自動帶上 `STREAM_PROTOCOL_VERSION`（目前 `1`）。本期採「同版本才能組房」，**比對版本、回覆「版本不同」是 Core 的工作**，所以 streaming 只檢查型別；沒帶版本的封包仍會交給 Core。每次**不相容**地修改封包就把常數加 1。它和 p2p 的 `PROTOCOL_VERSION`（p2p 自己的訊息格式版本）是兩回事。
- **`req`**（選填，`int`，至少 1）：玩家 → 房主的操作封包（`JOIN_ROOM`、`UPDATE_CONFIG`、`START_GAME`、`NEXT_ROUND`、`CANVAS_SNAPSHOT`、`REVIEW_FLAG`、`VOTE`、`SPY_GUESS`）可以帶操作編號，型別不對（含布林）會丟棄。編號怎麼產生、去重、對應回執都是 Core 的工作。回執封包 `ACTION_RESULT` 還沒有（見待決 #3）。匿名封包與 `ROOM_STATE` 不能帶 `req`。

### `ROUND_RESULT` 結算資料

| 欄位 | 型別 | 說明 |
| :--- | :--- | :--- |
| `outcome` | `str` | `escaped`（潛伏）、`caught`（被抓）、`tie`（間諜畫作並列最高票）、`void`（作廢） |
| `spy` | `PlayerId` | 間諜的玩家 ID |
| `answer` | `str` | 正確答案 |
| `scores` | `dict[PlayerId, int]` | 房主計算的分數，沿用原格式 |
| `hint` | `str` | 間諜收到的提示 |
| `spy_guess` | `str \| null` | 間諜提交的答案，未提交時為 `null` |
| `guess_correct` | `bool \| null` | Core 判定的結果，未進入猜題時為 `null`，逾時可為 `false` |
| `drawings` | `list[object]` | 每項含 `drawing_index: int`（沿用公開時的編號）、`author_name: str`、`votes: int`、`drawing: object`、`flagged: bool`（被確認違規），可附 `marked: bool` |
| `violations` | `list[object]` | 每項含 `player_id: PlayerId`、`name: str`、`strikes: int`（累計記點）、`penalty: int`。沒有違規時為空陣列 |
| `removed_players` | `list[PlayerId]` | 本回合被移出的玩家 ID，沒有時為空陣列 |
| `match_id` | `str` | 場次編號 |
| `attempt_id` | `int` | 開局編號 |
| `void_reason` | `str \| null` | `reference` 或 `disconnect`；非作廢時必須為 `null` |
| `deltas` | `dict[PlayerId, int]` | 每位玩家**本局**加減分 |
| `completed_rounds` | `int` | 已完成回合數 |

送收兩端會檢查分數表、畫作、違規紀錄及出局 ID 的欄位型別。整數欄位不接受布林值。一般結算包含表中所有欄位。作廢時只送 `outcome`、`scores`、`violations`、`removed_players` 和 `match_id`、`attempt_id`、`void_reason`、`deltas`、`completed_rounds`。有 `outcome` 的結算缺少新欄位時，送出端拋 `ValueError`，接收端丟棄。接收端仍接受原有的 `spy`、`answer`、`scores` 三欄格式。

### 接收端會丟棄的封包

下列情況 streaming 只會記錄 log 並丟棄，**不會**交給上層，也不會中斷連線：

- Magic 不符、未知 Type、Length 超過上限
- payload 不是合法的 UTF-8 / JSON，或頂層不是 JSON 物件
- 缺少上表標示的必備欄位、欄位型別不符（含 `match_id` 不是字串、`attempt_id` 不是整數）
- 匿名封包（`SPY_REFERENCE`、`REVIEW_ITEM`、`GALLERY`、`SPY_GALLERY`）帶有多餘欄位
- `ROUND_STATE_SYNC` 的 `state` 不是合法的 `common.types.Phase` 值
- `protocol_version` 不是整數，或 `req` 不是 ≥ 1 的整數（布林不算）
- `VOTE_RESULT.status`、`GAME_OVER.reason` 不在上表列出的值內
- `GALLERY.options` 不是「不重複、且都是 `items` 裡 `label` 的字串」，或 `GALLERY`／`SPY_GALLERY` 的 `items` 有重複的 `label`

## 機密規則（[ADR 0005](decisions/0005-secret-information.md)）

- **結算前的答案、提示、間諜身分**：只單播給需要的玩家。`DEAL_WORD.role` 只表示該收件者自己的角色。
- **畫作**（ADR 0008 規則 B）：`CANVAS_SNAPSHOT` 只送房主；`SPY_REFERENCE`、`SPY_GALLERY` 只給間諜；`REVIEW_ITEM`、`GALLERY` 逐一單播給一般玩家；以上都不可帶作者。
- 房主在一般回合結算時才透過 `ROUND_RESULT` 公開答案、提示、間諜身分與畫作作者。作廢結算只公開違規、出局與分數資訊。
- streaming 在程式裡強制：`DEAL_WORD`、`SPY_REFERENCE`、`REVIEW_ITEM`、`GALLERY`、`SPY_GALLERY` 一次只能送一個對象；除了 `ROOM_STATE`、`ROUND_STATE_SYNC`、`ROUND_RESULT`、`VOTE_RESULT`、`GAME_OVER` 之外的封包無法廣播。「誰可以收」仍由 core 決定。

## 錯誤處理

- 解碼器遇到壞資料時，只丟掉壞的部分，並往後找下一個 Magic 重新對齊；不會清空整個 buffer，也不會丟例外。
- 上層 handler 丟出的例外會被記錄，不會影響其他 handler 或連線。
- peer 斷線時，上層（或 p2p）要呼叫 `StreamManager.remove_peer(peer_id)` 清掉該 peer 的接收 buffer。

## 待決問題

1. ~~`DRAW_STROKE` 要不要用~~：已淘汰（core 不使用）。
2. ~~**畫作大小**~~：已確認。`drawing` 是筆畫物件（`strokes`），在 Core 的 `drawing_codec` 上限（每張 500 筆畫、5000 點）下，10 張的 `GALLERY` 最壞約 2.9 MB（Core B 實測 2,940,569 bytes；`tests/streaming/test_core_contract.py` 用最長的浮點數表示法量到約 2.84 MB），在 4 MiB 上限內，維持單一封包。大小測試在超過上限的 75% 時會失敗，提醒重新評估拆包（例如 Core 提高畫作上限時）。
3. **`ACTION_RESULT`**：已依 DESIGN.md 7.3 實作，欄位與語意依 Core B 在 #49 的回覆定案：`req` 是每個可信 sender × 房間連線從 1 遞增的正整數（不可為 bool）；重送相同 `req` 要回同一份回執、不重做副作用；比已接受的 `req` 舊的回覆不能覆蓋它；玩家只處理目前房主、對應 pending 操作與 attempt 的回執。這些去重與語意判斷都是 Core 的工作，streaming 只驗證型別。`reason` 的值是 Core 的 `RejectReason.value`（streaming 只檢查是非空字串，因為 `RejectReason` 在 core，streaming 不能 import）。
4. **`GAME_OVER` 與投票欄位**：`VOTE_RESULT.status`、`GAME_OVER.reason`、`GALLERY.options` 已依 Core B（#37）收緊。尚未決定：(a) `GAME_OVER` 要不要帶 `match_id`／`attempt_id`（Core B 建議 Demo 沿用現有欄位，之後若要支援同一連線接續多場再統一新增）；(b) `GAME_OVER.ranking` 每一項的格式（Core 的 `ranking` 是 `(PlayerId, 分數, 名次)`，目前 streaming 只檢查是陣列）。
5. 房間發現與 server_id 由 P2P、Core 與 UI 確認。開房者本機收發可由 StreamManager 的 `local_peer_id` 啟用，組裝端應只安排一次本機傳遞。
6. 投票識別碼、下一局與操作回執，以及作廢和一般結算的公開範圍，見 #11、#14、#17。
