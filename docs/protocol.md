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
streaming 的程式允許 `ROOM_STATE`、`ROUND_STATE_SYNC` 與 `ROUND_RESULT` 廣播，其餘一律要明確指定對象。

| Type | 名稱 | 方向 | 傳送方式 | Payload |
| :--- | :--- | :--- | :--- | :--- |
| `0x01` | `DRAW_STROKE` | 畫圖者 → 指定對象 | 單播（見待決 #1） | `{"x", "y", "color", ...}`，欄位由 Canvas 決定，streaming 不檢查 |
| `0x02` | `SPY_SELECT_REF` | 間諜 → 房主 | → 房主 | `{"index": int}`：盲選第幾張，由房主對應到作者 |
| `0x03` | `ROUND_STATE_SYNC` | 房主 → 所有人 | 廣播 | `{"state": str}` 或下述完整同步格式 |
| `0x04` | `CANVAS_SNAPSHOT` | 畫圖者 → 房主；房主 → 所有人（`REVEAL` 時） | 單播（房主公開時逐一送給每位玩家） | `{"image": str}`；公開時房主可加 `"author": PlayerId`、`"index": int`、`"marked": bool`。`image` 為 base64 PNG（暫定，見待決 #2） |
| `0x05` | `DEAL_WORD` | 房主 → 每位玩家 | **單播，一次一人** | `{"text": str}`，可選填本人角色 `role`；一般玩家收到答案，間諜收到提示 |
| `0x06` | `SPY_REFERENCE` | 房主 → 間諜 | **單播，一次一人** | `{"image": str}`：間諜選中的參考圖，**不含作者** |
| `0x07` | `VOTE` | 玩家 → 房主 | → 房主 | `{"target": PlayerId}` |
| `0x08` | `SPY_GUESS` | 間諜 → 房主 | → 房主 | `{"guess": str}` |
| `0x09` | `ROUND_RESULT` | 房主 → 所有人 | 廣播 | 回合結算，欄位見下方 |
| `0x0A` | `JOIN_ROOM` | 玩家 → 房主 | 單播 | `{nickname: str}` |
| `0x0B` | `ROOM_STATE` | 房主 → 全房 | 廣播 | `{owner: PlayerId, accepting: bool, players: [{id: PlayerId, nickname: str}], settings: object}` |
| `0x0C` | `UPDATE_CONFIG` | 開房者 → 房主程式 | 單播 | `{settings: object}`，只含本次變更 |
| `0x0D` | `START_GAME` | 開房者 → 房主程式 | 單播 | 空物件 `{}` |

大廳封包沿用 Core #22／#23 的欄位並只傳公開設定。`UPDATE_CONFIG` 可帶 `rounds: int`、`phase_seconds: {階段名稱: 秒數}`。`ROOM_STATE.settings` 另可帶 `min_players: int`、`max_players: int`。StreamManager 會核對房間公告中的 owner 與實際傳送者。Core 仍須依選定房間的 server_id 確認來源、檢查操作權限，以及處理暱稱重複與人數規則。

`ROUND_STATE_SYNC` 支援兩種格式。舊呼叫只送 `state`。完整同步送 `phase`、`match_id: str`、`attempt_id: int`、`round_no: int`、`total_rounds: int`、`seconds_left: number | null`，並附相同的 `state` 供舊端讀取。新版接收端也接受只有完整欄位、未附 `state` 的訊息。當局與來源由 Core 比對。

單播的 `DEAL_WORD` 可選填本人的 `role`（`civilian` 或 `spy`）。省略時維持原有的 `{text}` 格式。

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
| `drawings` | `list[object]` | 每項含 `drawing_index: int`（沿用公開時的編號）、`author_name: str`、`votes: int`，可附 `marked: bool` |
| `violations` | `list[object]` | 每項含 `player_id: PlayerId`、`name: str`、`strikes: int`（累計記點）、`penalty: int`。沒有違規時為空陣列 |
| `removed_players` | `list[PlayerId]` | 本回合被移出的玩家 ID，沒有時為空陣列 |

送收兩端會檢查分數表、畫作、違規紀錄及出局 ID 的欄位型別。整數欄位不接受布林值。一般結算包含表中所有欄位。作廢時只送 `outcome`、`scores`、`violations`、`removed_players`。接收端也接受原有的 `spy`、`answer`、`scores` 三欄格式。

### 接收端會丟棄的封包

下列情況 streaming 只會記錄 log 並丟棄，**不會**交給上層，也不會中斷連線：

- Magic 不符、未知 Type、Length 超過上限
- payload 不是合法的 UTF-8 / JSON，或頂層不是 JSON 物件
- 缺少上表標示的必備欄位（`DRAW_STROKE` 沒有必備欄位）
- `ROUND_STATE_SYNC` 的 `state` 不是合法的 `common.types.Phase` 值

## 機密規則（[ADR 0005](decisions/0005-secret-information.md)）

- **結算前的答案、提示、間諜身分**：只單播給需要的玩家。`DEAL_WORD.role` 只表示該收件者自己的角色。
- **畫作**：`Phase.REVEAL` 之前只能送給房主，不能讓間諜收到其他人的畫作。`SPY_REFERENCE` 不可帶作者。
- 房主在一般回合結算時才透過 `ROUND_RESULT` 公開答案、提示、間諜身分與畫作作者。作廢結算只公開違規、出局與分數資訊。
- streaming 在程式裡強制：`DEAL_WORD` / `SPY_REFERENCE` 一次只能送一個對象；除了 `ROOM_STATE`、`ROUND_STATE_SYNC`、`ROUND_RESULT` 之外的封包無法廣播。「誰可以收」仍由 core 決定。

## 錯誤處理

- 解碼器遇到壞資料時，只丟掉壞的部分，並往後找下一個 Magic 重新對齊；不會清空整個 buffer，也不會丟例外。
- 上層 handler 丟出的例外會被記錄，不會影響其他 handler 或連線。
- peer 斷線時，上層（或 p2p）要呼叫 `StreamManager.remove_peer(peer_id)` 清掉該 peer 的接收 buffer。

## 待決問題

1. **`DRAW_STROKE` 要不要用**：畫圖階段畫作不公開，所以筆畫不能廣播。建議畫圖階段只在本機畫，畫完用 `CANVAS_SNAPSHOT` 送給房主；若採用，`DRAW_STROKE` 可能用不到。（Canvas / Core 決定）
2. **`CANVAS_SNAPSHOT` 的圖片格式**：目前暫定 base64 PNG，單個封包上限 4 MiB。需要 Canvas 確認畫布輸出格式與大小。
3. 房間發現與 server_id 由 P2P、Core 與 UI 確認。開房者本機收發可由 StreamManager 的 `local_peer_id` 啟用，組裝端應只安排一次本機傳遞。
4. 投票識別碼、下一局與操作回執，以及作廢和一般結算的公開範圍，見 #11、#14、#17。
