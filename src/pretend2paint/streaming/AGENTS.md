# streaming — 通訊協定

負責人：李昇原、黃佑竣

> 先讀根目錄的 `AGENTS.md`。這份檔案只補充本模組的規則；兩者衝突時以根目錄為準，並告訴使用者。
> 對外 API 說明寫在同目錄的 `README.md`（使用 `module-api-doc` skill）。

## 職責
- 封包格式、framing（處理黏包 / 半包）、編解碼。
- 依封包類型分發給上層（core）註冊的 handler。
- 呼叫 p2p 的介面把 bytes 送出去。

## 規則
- **`docs/protocol.md` 是封包格式的唯一來源。** 新增 / 修改封包時使用 `add-packet-type` skill，同一個 PR 內更新文件、`protocol.py`、兩端測試。
- 已發布的 Type 編號**不可重新分配**給別的用途。
- 分發給上層用 callback / handler 註冊，**不可 import `core` 或 `ui`**。
- 不做遊戲規則判斷（例如「誰可以收這個封包」由 core 決定，streaming 只負責照指定的對象送出）。
- 但要遵守機密規則：答案、提示、間諜身分永遠不能用廣播送出。
- 解碼時要能承受壞資料：不可因為一個壞封包讓整條連線或程式掛掉。
- 測試：`tests/streaming/`

## 已知待處理（見 `docs/protocol.md` 待決問題）
- `ACTION_RESULT`：Core 提案，待 Streaming 同意與組長確認（#11 Q-12），尚未實作。`protocol_version` 與選填的 `req` 已實作。
- `GAME_OVER` 是否帶 `match_id`／`attempt_id`、`ranking` 每一項的格式（Core 確認）。
- `GALLERY` 單包大小：10 張最壞約 2.9 MB，在 4 MiB 內；大小測試超過 75% 會失敗，Core 提高畫作上限時要重新評估拆包。
- 房主自己也是玩家：送給自己 / 廣播的本機直送由 `local_peer_id` 處理，組裝端只能安排一次本機傳遞。
- `DRAW_STROKE`、`SPY_SELECT_REF` 已淘汰：編號保留，不可重新分配。

## 完成前
`uv run ruff check . && uv run ruff format --check . && uv run lint-imports && uv run pytest`
