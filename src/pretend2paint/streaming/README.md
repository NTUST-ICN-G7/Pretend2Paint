# streaming — 通訊協定、framing、封包分發

負責人：李昇原、黃佑竣

## 概觀

streaming 負責封包格式（7-byte header + JSON）、處理 TCP 黏包／半包、把收到的封包依類型分發給上層註冊的 handler，並提供各封包的送出方法。
它**不**做遊戲規則判斷（誰該收這個封包由 core 決定），也不管連線怎麼建立。

在分層中的位置：`core` 呼叫 streaming（送、註冊 handler）；streaming 呼叫 `p2p`（送 bytes）；`p2p` 收到 bytes 後呼叫 streaming。
封包格式的唯一來源是 [`docs/protocol.md`](../../../docs/protocol.md)。

## 快速使用

```python
from pretend2paint.common.types import Phase
from pretend2paint.streaming import PacketType, StreamManager

manager = StreamManager(pool)  # pool 由 p2p 提供（ConnectionPool）

# 接線（由 __main__.py 負責）：
pool.add_data_handler(manager.handle_incoming_data)
pool.add_peer_left_handler(manager.remove_peer)


# core：註冊收到封包時的處理（在 StreamManager 建好之後、開始收資料之前）
def on_vote(peer_id: str, payload: dict) -> None:
    print(peer_id, "投給", payload["label"])


manager.register_handler(PacketType.VOTE, on_vote)  # payload: {match_id, attempt_id, label}

# p2p：收到某個 peer 的 bytes 時
manager.handle_incoming_data("peer_001", raw_bytes)

# p2p：peer 斷線時
manager.remove_peer("peer_001")

# core（房主）：發題、廣播階段（遊戲中封包都要帶 match_id、attempt_id）
manager.send_deal_word(["peer_002"], "西瓜", role="civilian", match_id="m1", attempt_id=1)
manager.broadcast_round_state(Phase.DRAWING)

# core（玩家）：投給匿名編號 D3 的畫（None = 棄票）
manager.send_vote([host_id], "D3", match_id="m1", attempt_id=1)
```

## API

### `StreamManager(pool: ConnectionPool, *, local_peer_id: PlayerId | None = None)`

| 參數 | 型別 | 說明 |
| :--- | :--- | :--- |
| `pool` | `ConnectionPool` | p2p 提供的連線池，見下方「與其他模組的約定」 |
| `local_peer_id` | `PlayerId \| None` | 選填。設為 `pool.peer_id` 即啟用本機收發。省略時只使用 P2P。 |

本機單播與廣播會在當前 asyncio 迴圈下一次排程時進入同一個收包入口。組裝端啟用後，每個訊息僅交給 StreamManager 一次，避免 runtime 重複轉交。混合本機與遠端目標時，遠端送出失敗會先拋出 P2P 例外，本機不會排程。

**執行緒**：所有方法都不是 async，也不會阻塞；只能在 asyncio 背景執行緒呼叫（[ADR 0004](../../../docs/decisions/0004-threading-model.md)）。handler 也在這條執行緒被呼叫，**不可在 handler 裡做耗時或阻塞的事**。

#### 接收

##### `handle_incoming_data(peer_id: PlayerId, raw_data: bytes) -> None`
- 用途：p2p 收到某個 peer 的 bytes 時呼叫的**唯一入口**。內部會處理黏包、半包，再分發給 handler。
- 何時呼叫：每次 TCP 讀到資料（不需要自己切封包）。
- 例外 / 錯誤：不會丟例外。壞資料會被記錄並丟棄，之後的好封包照常處理。

##### `register_handler(packet_type: int, handler: Handler) -> None`
- 用途：註冊某類封包的 handler，`Handler = Callable[[PlayerId, dict], None]`，呼叫方式 `handler(peer_id, payload)`。同一類型可註冊多個，依註冊順序呼叫。
- 何時呼叫：啟動時。沒有 handler 的封包會被忽略。
- 例外 / 錯誤：`ValueError`：未知的封包類型。handler 本身丟出的例外會被記錄，不會影響其他 handler。
- 保證：交給 handler 的 `payload` 一定是 dict，且包含該封包的必備欄位（見 `docs/protocol.md`）。

##### `remove_peer(peer_id: PlayerId) -> None`
- 用途：清掉該 peer 的接收 buffer。peer 斷線時呼叫，避免重連後殘留半個封包。
- 例外 / 錯誤：peer 不存在時不做事。

#### 送出：單播

所有單播方法的 `target_peers` 都必須是**明確、非空**的 peer id 清單，不存在「空清單 = 全部」。

- 例外 / 錯誤：`ValueError`：`target_peers` 為空，或 `payload` 過大；`TypeError`：`target_peers` 是字串（避免把 `"host"` 當成 4 個 peer），或 payload 無法轉成 JSON。遠端對象離線時會傳回 P2P 的 `PeerNotConnectedError`。

遊戲中封包（下表標 †）都要加 keyword 參數 `match_id: str`、`attempt_id: int`，型別不對會在送出前拋 `ValueError`；編號是否符合目前場次由 core 判斷。`drawing` 是 `{strokes: [...]}` 物件，streaming 只檢查它是物件，內容由 core 的 `drawing_codec` 檢查。

玩家 → 房主的操作（下表標 ‡）另有選填的 keyword 參數 `req: int | None = None`（操作編號，至少 1；不給就不帶，型別不對送出前拋 `ValueError`）。編號怎麼產生、去重與對應回執是 core 的工作。`send_join_room` 會自動帶上 `protocol_version=STREAM_PROTOCOL_VERSION`，Core 收到後自己比對版本。

| 方法 | 方向 | 說明 |
| :--- | :--- | :--- |
| `send_join_room(target_peers, nickname, *, req=None, protocol_version=STREAM_PROTOCOL_VERSION)` ‡ | 玩家 → 房主 | 單一收件者；自動帶協定版本；Core 負責版本比對、加入與暱稱規則 |
| `send_update_config(target_peers, settings, *, req=None)` ‡ | 開房者 → 房主程式 | 單一收件者；傳入有變更的公開設定 |
| `send_start_game(target_peers, *, req=None)` ‡ | 開房者 → 房主程式 | 單一收件者；Core 決定是否可開始 |
| `send_next_round(target_peers, *, match_id, attempt_id, req=None)` †‡ | 開房者 → 房主程式 | 單一收件者；分數畫面按「下一局」 |
| `send_canvas_snapshot(target_peers, drawing, *, match_id, attempt_id, req=None)` †‡ | 玩家 → 房主 | 交出自己的畫，可重複送 |
| `send_deal_word(target_peers, text, *, role, match_id, attempt_id)` † | 房主 → 單一玩家 | `role` 必填（`civilian`／`spy`）。一般玩家的 `text` 是答案，間諜是提示。**只能一個對象**，否則 `ValueError` |
| `send_spy_reference(target_peers, drawing, *, match_id, attempt_id)` † | 房主 → 間諜 | 自動抽到的參考圖，不含作者。**只能一個對象** |
| `send_review_item(target_peers, *, match_id, attempt_id, label, drawing, index, total, flags_left)` † | 房主 → 審查者 | 審查階段的一張畫，匿名編號。**只能一個對象** |
| `send_review_flag(target_peers, label, *, match_id, attempt_id, req=None)` †‡ | 玩家 → 房主 | 檢舉該編號的畫 |
| `send_gallery(target_peers, items, *, safe_label, options, match_id, attempt_id)` † | 房主 → 一般玩家 | 投票用的全部畫作，`items` 每項只能有 `label`、`drawing`，`label` 不可重複；`options` 是可投的匿名編號（不重複，且都在 `items` 裡）。**只能一個對象** |
| `send_spy_gallery(target_peers, items, *, match_id, attempt_id)` † | 房主 → 間諜 | 未違規的畫作，`items` 同上。**只能一個對象** |
| `send_vote(target_peers, label, *, match_id, attempt_id, req=None)` †‡ | 玩家 → 房主 | 投給匿名編號 `label`；`None` = 棄票 |
| `send_spy_guess(target_peers, text, *, match_id, attempt_id, req=None)` †‡ | 間諜 → 房主 | 猜答案 |
| `send_action_result(target_peers, *, req, action, accepted, reason=None, attempt_id=None)` | 房主 → 送出者 | 操作回執（DESIGN.md 7.3，#49 Q-12 定案）。**只能一個對象**；`accepted=True` 時 `reason` 必須是 `None`，被拒絕時是非空字串（Core 的 `RejectReason.value`）；大廳操作的 `attempt_id` 固定 `None`。`req` 的去重、對應 pending 操作由 Core 負責 |
| ~~`send_draw_stroke(target_peers, stroke_data)`~~ | — | **已淘汰**（core 不再使用），仍可送出 |
| ~~`send_spy_selection(target_peers, index)`~~ | — | **已淘汰**（參考圖改由房主自動抽選），仍可送出 |

匿名封包（`SPY_REFERENCE`、`REVIEW_ITEM`、`GALLERY`、`SPY_GALLERY`）帶有 `author`、`role` 等多餘欄位時，送出端拋 `ValueError`，接收端直接丟棄。

#### 送出：廣播

可廣播的封包與參數如下（[ADR 0005](../../../docs/decisions/0005-secret-information.md)）。

| 方法 | 說明 |
| :--- | :--- |
| `broadcast_room_state(owner, accepting, players, settings, *, protocol_version=STREAM_PROTOCOL_VERSION)` | 公告房主與公開名單，自動帶房主的協定版本；Core 必須比對 handler 的 peer_id 與所加入房間的 server_id，並比對版本 |
| `broadcast_round_progress(*, phase, match_id, attempt_id, round_no, total_rounds, seconds_left)` | 完整階段同步，供 Core #22／#23；錯誤欄位送出前拋出 ValueError |
| `broadcast_round_state(state: Phase \| str)` | 房主 → 所有人：同步回合階段。`state` 不是合法的 `Phase` 時丟 `ValueError` |
| `broadcast_round_result(spy, answer, scores, *, outcome=None, hint=None, spy_guess=None, guess_correct=None, drawings=None, violations=None, removed_players=None, match_id=None, attempt_id=None, void_reason=None, deltas=None, completed_rounds=None)` | 房主 → 所有人：在回合結算時公布結果 |
| `broadcast_vote_result(*, match_id, attempt_id, status)` | 房主 → 所有人：投票結果狀態（不含誰投給誰）。`status` 只能是 `spy_escaped`、`spy_caught`、`tie`（沒有有效票時也送 `tie`），否則 `ValueError` |
| `broadcast_game_over(*, reason, ranking)` | 房主 → 所有人：遊戲結束與最終排名。`reason` 只能是 `finished`、`host_left`、`not_enough_players`，否則 `ValueError` |

Core 傳入 `outcome`（`escaped`、`caught`、`tie`、`void`）時，`match_id`、`attempt_id`、`deltas`、`completed_rounds` 也必須提供；`void_reason` 作廢時為 `reference`／`disconnect`，其餘為 `None`。一般結算還需傳入 `hint` 和 `drawings`（每項要有 `drawing`、`flagged`），猜題欄位可為 `None`。作廢時傳入 `spy=None`、`answer=None` 及分數、違規和出局資訊。未提供 `violations` 或 `removed_players` 時會送空陣列。既有的三參數呼叫仍會送出原格式。欄位形狀與限制請見 [通訊協定](../../../docs/protocol.md)。

### `PacketType`
封包類型（`IntEnum`，log 與除錯時看得到名稱），給 `register_handler` 使用。數值與 payload 欄位見 `docs/protocol.md`。

### `STREAM_PROTOCOL_VERSION`
遊戲協定版本（目前 `1`），給 core 比對 `JOIN_ROOM`／`ROOM_STATE` 的 `protocol_version`，**不要自己寫死**。不是 p2p 的 `PROTOCOL_VERSION`。每次不相容地修改封包就加 1。

### `StreamPacket` / `StreamPacketDecoder`
底層編解碼，一般情況下**不需要直接使用**，用 `StreamManager` 即可。

- `StreamPacket.encode(packet_type: int, payload_dict: dict) -> bytes`
- `StreamPacketDecoder.feed_data(data: bytes)`、`.parse_packets() -> list[tuple[PacketType, dict]]`

## 與其他模組的約定

**需要 p2p 提供**（p2p 連線池的介面見 [`p2p/README.md`](../p2p/README.md)，streaming 只用到其中兩個）：

```python
class ConnectionPool(Protocol):
    def send_many(
        self, peer_ids: Iterable[PlayerId], data: bytes
    ) -> None: ...  # 空清單丟 ValueError
    def broadcast(self, data: bytes) -> None: ...  # 送給房間所有 peer
```

- 單播方法內部使用 `send_many`；廣播使用 `broadcast`。
- 接線由 `__main__.py` 負責：`pool.add_data_handler(manager.handle_incoming_data)`、`pool.add_peer_left_handler(manager.remove_peer)`。

**提供給 core / canvas：**
- core 註冊 handler 接收封包，用送出方法發封包，並負責決定「誰可以收」。
- 單一封包上限為 4 MiB。在 core 的畫作上限（每張 500 筆畫、5000 點）下，10 張畫的 `GALLERY` 最壞約 2.9 MB，仍放得進單一封包。

## 尚未完成
- [ ] `ACTION_RESULT` 已實作（DESIGN.md 7.3，依 #49 Q-12 定案）；`req` 的產生、去重與 `RejectReason` 由 Core 負責。Core A 要把 `req` 接上送出方法、處理 pending 狀態與版本比對（見 #49）。
- [ ] `GAME_OVER` 是否也要帶 `match_id`／`attempt_id`，以及 `ranking` 每一項的格式，待 Core 確認（目前只檢查 `ranking` 是陣列）。
- [ ] Core／啟動層確認房主本機收發由哪一層接線，P2P／UI 確認房間發現方式。
