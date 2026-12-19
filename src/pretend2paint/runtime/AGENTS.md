# runtime — 背景執行緒：接起 p2p、streaming、core

負責人：team leader（大廳與接線）、Core A（遊戲中各訊息的對應）

> 先讀根目錄的 `AGENTS.md`。這份檔案只補充本模組的規則；兩者衝突時以根目錄為準，並告訴使用者。
> 對外 API 說明寫在同目錄的 `README.md`（使用 `module-api-doc` skill）。

## 職責
- 在背景 asyncio 執行緒建立 `ConnectionPool`、`StreamManager`、`GameServer`（只在開房者）、`PlayerEngine`。
- 執行 core 回傳的 Effect：送訊息、計時器、把 `ViewChanged` / `GameOver` 放進 ui_queue。
- 大廳：列出房間、開房、加入、離開。
- 只做「接線」，**不做遊戲規則判斷**（那是 core），也不碰畫面（那是 ui）。

## 規則
- 分層：`ui | runtime > core > streaming > p2p > common`。**runtime 與 ui 不可互相 import**，只透過 queue 溝通；
  兩邊共用的指令／事件定義在 `common/app.py`。
- 新增遊戲訊息：只改 `messages.py` 的對照表（送出、接收各一列），不要在 `game.py` 寫特例。
- 本機訊息（開房者 ↔ 自己的 GameServer）只靠 `StreamManager(local_peer_id=...)` 轉交一次，不要另外轉交（core/DESIGN.md 7.2）。
- 不可阻塞 event loop；例外要記 log，不可讓背景執行緒掛掉。
- 測試放 `tests/runtime/`，用 localhost 的真實 TCP / UDP。

## 完成前
`uv run ruff check . && uv run ruff format --check . && uv run lint-imports && uv run pytest`
