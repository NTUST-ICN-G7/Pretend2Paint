# UI 視覺升級：架構分析與改造計畫

分支：`feature/ui-visual-refresh`（從試玩分支 `validation/team-playtest-full-20261203` 開出）。
做法：一次改一個畫面，每一步都維持遊戲可以完整玩。

## 1. 現有 UI 架構

```
__main__.py ──┬─ RuntimeThread（背景執行緒：p2p、streaming、core）
              └─ ui.app.run()（主執行緒：tkinter mainloop）
                     ▲ ui_queue：AppEvent / ViewChanged(PlayerView) / GameOver
                     ▼ net_queue：AppCommand（建房、加入、離開）或 Core UiCommand（交畫、投票…）
```

- **框架**：tkinter（ADR 0006），不能 `uv add` GUI 套件，所以**不用 CustomTkinter**；改用 `tk.Canvas` 畫圓角按鈕、卡片與背景。
- **主程式** `ui/app.py`：每 50 ms 讀 `ui_queue`，交給 `AppState.apply()`，再由 `screen_for(view)` 決定顯示哪個畫面。畫面只顯示 Core 給的 `PlayerView`，不判斷規則。
- **不碰 tkinter 的邏輯** `ui/app_logic.py`：畫面選擇、房號、畫作格式轉換（有測試）。
- **分層規則**（import-linter）：`ui` 不能 import `runtime`、`streaming`、`p2p`。

## 2. 畫面與檔案

| 畫面 | 檔案 | 負責人 | 送出的指令 |
| :--- | :--- | :--- | :--- |
| Main Menu（Landing） | `_landing_window.py`、`_landing.py` | A | `CreateRoom`、`EnterRoom`（經 `EventAdapter`） |
| Lobby | `_lobby_window.py`、`_lobby.py` | A | `StartGame` |
| 角色與題目 | `_role_prompt_window.py`、`_presentation.py` | A | — |
| 畫圖／間諜畫圖 | `drawing_screens.py`、`canvas_widget.py`、`bucket_fill.py` | B | `SubmitDrawing` |
| 審查（目前未啟用） | `review_screen.py` | B | — |
| 投票 | `tk_voting.py`、`voting.py` | C | `CastVote` |
| 間諜猜詞、結算 | `tk_screens.py`、`spy_guess.py`、`round_result.py` | D | `GuessWord`、`NextRound` |
| 等待、錯誤列、離開 | `app.py`、`waiting_screen.py` | 主程式 | `LeaveRoom` |

## 3. 可以安全修改的地方

- 各畫面的**排版、顏色、字體、按鈕外觀**：只要建構參數、`show(view)`、callback 不變。
- 新增的 `ui/theme.py`：設計系統，所有畫面共用。
- `canvas_widget.THEME`：B 的畫面都從這裡取色，之後改成指向 `theme.COLORS` 就能一次換色。

## 4. 容易弄壞的地方（不要動）

- `_landing.py`、`_lobby.py` 的事件格式，以及 `app_logic.command_from_event`：改了就建不了房。
- `DrawingCanvas.export_drawing_data()` 的座標與 `drawing_from_canvas()`：畫作會變形或超過上限。
- 畫圖畫面的 `start()`、`update_submission()`、`submit_at_deadline()`：交畫與時間到自動交畫靠這些。
- `VotingScreen.show()` 的「內容沒變就不重建畫廊」：每 50 ms 重建會閃爍、選取會被清掉。
- 所有網路與 Core 檔案（`core/`、`streaming/`、`p2p/`、`runtime/`）：視覺升級完全不改。
- macOS：`tk.Button` 不吃底色，所以新按鈕用 Canvas 自己畫（`PillButton`）。

## 5. 設計系統（`ui/theme.py`）

| 用途 | 顏色 |
| :--- | :--- |
| Primary 天空藍（主要動作、標題列） | `#2EA8F0` |
| Secondary 黃（開始遊戲、完成） | `#FFC93C` |
| Accent 珊瑚橘（強調、間諜揭曉） | `#FF7A59` |
| 背景 淡藍 | `#EEF8FF` |
| 文字 | `#16293A`，次要 `#4F6577` |
| Success／Warning／Error | `#22B07D`／`#F59E0B`／`#E5484D` |

- **字級**：display 40、title 24、heading 18、body 14、caption 12（PingFang TC／微軟正黑體／Noto Sans CJK）。
- **間距**：4／8／16／24／40。圓角 10／16／22。
- **按鈕** `PillButton`：膠囊形、下方 4 px 立體陰影；有滑過、按下、停用狀態；尺寸 lg 58／md 46／sm 34 px 高。
  - `primary`（天空藍）：最主要的一個動作。
  - `secondary`：派對感的推進動作（開始遊戲、完成）。
  - `accent`：強調。
  - `ghost`：次要。
- **卡片** `RoundedCard`：白底、圓角、底部淺色陰影。

## 6. 逐頁計畫

1. **Main Menu** ✅
   - Canvas 背景色塊與星星；調色盤 Logo 加白邊字。
   - 右側卡片：暱稱、建立房間（主）、加入房間（次）。
   - 「附近的房間」點一下帶入房號；離開遊戲。
2. **Lobby** ✅
   - 左邊房間資訊卡：房號（可複製）、人數、局數、作畫秒數、房主 IP。
   - 右邊玩家卡片格：頭像圓圈用暱稱第一個字，房主有皇冠，空位顯示「等待中…」。
   - 黃色「開始遊戲」。
3. **Drawing** ✅
   - 畫布置中放大；左側直式工具列（畫筆、填滿、橡皮擦、復原、清除）。
   - 右側題目卡與色盤；倒數膠囊；黃色「完成」。
4. **Voting** ✅
   - 畫作卡片格；選取時加天空藍框與勾勾；底部「投票」主按鈕與棄票。
5. **Result** ✅
   - 標題列放結果（例如「間諜被抓到了！」）與第幾回合。
   - 左邊「間諜是…」揭曉卡（珊瑚橘）：答案、間諜的提示、間諜猜的字與猜對／猜錯。
   - 中間畫作與得票，間諜那張標淡珊瑚色；右邊分數（加分綠、扣分紅）。
   - 遊戲結束改成最終排名，前三名 🥇🥈🥉；作廢局顯示灰色「本局不計分」。
   - 黃色「下一局」（只有房主、等待階段結束後）與「離開房間」／「回主選單」。
   - 間諜猜詞畫面同風格：珊瑚橘標題列與倒數、提示卡、大輸入框、「送出答案」。

6. **整合** ✅
   - 角色與題目畫面：回合膠囊、角色圓章（一般玩家天空藍 🎨／間諜珊瑚橘 🕵️）、題目或提示卡、一句玩法提示。
   - 等待畫面 `waiting_screen.py`：置中卡片、三色跳動圓點；「你的題目／你的提示」放在下面的淡色卡。
   - 底部「離開房間」改成 `PillButton`。
   - Lobby 超過 8 格時改成橫式小卡片（3 欄），10 人也放得下。
   - 角色、等待、間諜猜詞、畫圖送出後的卡片都改成「標題列＋撐滿視窗的卡片」，和其他畫面一樣大（`RoundedCard(center=True)`）。

7. **語言切換（中文／English）** ✅
   - Main Menu 右上角「⚙ 設定」打開設定視窗，選「中文」或「English」。
   - 切換後重建所有畫面，暱稱保留；設定存在 `~/.pretend2paint.json`，下次開遊戲沿用。
   - 只在 Main Menu 能切換，所以不會打斷進行中的遊戲。
   - 翻譯表在 `ui/i18n.py`：**鍵就是中文原文**，`tr("建立房間")`；中文介面完全不變，沒翻到的字串照常顯示中文。
   - 題目與提示也跟著各自的語言（`i18n.word()`）：題庫（PR #54）的答案是英文、中文放在別名，提示是 `Fruit（水果）` 這種類別。
     中文介面顯示「西瓜／水果」，英文介面顯示 `watermelon`／`Fruit`；同一房間每個人看自己的語言，猜中文或英文都算對（Core 的別名判斷）。
   - 不翻譯的：暱稱、Core 送來的錯誤訊息。網頁／iPad 版只有中文。
8. **網頁／iPad 版改成新樣式**（`web/style.css`、`web/index.html`、`web/app.js`）
   - 同一組顏色：天藍主色、黃色「開始／提交」、珊瑚色投票與間諜；大圓角卡片、下方立體陰影的膠囊按鈕。
   - 標題列顯示階段與倒數，間諜時變珊瑚色；題目／提示放大顯示在中間。
   - 玩家改成頭像小卡（和電腦版大廳同色）；畫圖時收起玩家列，手機上畫布才不會被擠到下面。
   - 12 色色盤（和電腦版同色）＋自選顏色；投票卡片選中時藍框；結算前三名 🥇🥈🥉；等待時三顆彈跳圓點。
   - 題目與提示顯示中文：`web/server.py` 多送一個 `words`（用 `i18n.word()` 把 `watermelon`→西瓜、`Fruit（水果）`→水果）。
   - 元素 id 與 API 都沒改。手機（375 寬）與電腦寬度都檢查過。
   - `tests/ui/test_i18n.py` 會檢查每個 `tr("…")` 都有英文，新增文字忘了翻譯時測試會失敗。

## 7. 驗收方式

- 每頁都要確認：
  - `ruff check`、`ruff format --check`、`lint-imports`、`pytest` 全過。
  - 完整玩一局，四人以上，含平板。
  - 視窗縮到最小 960×660 不跑版。
- 不新增任何套件。

## 8. 完成報告

### 改了哪些檔案

| 檔案 | 改了什麼 |
| :--- | :--- |
| `ui/theme.py`（新） | 顏色、字級、間距；`PillButton`、`RoundedCard`、`header_bar`、`styled_entry`、`label` |
| `ui/waiting_screen.py`（新） | 等待畫面 |
| `ui/i18n.py`、`ui/settings_dialog.py`（新） | 中英文翻譯表、設定視窗（語言） |
| `ui/_landing_window.py` | Main Menu：背景、Logo、建立／加入、附近的房間 |
| `ui/_lobby_window.py`、`ui/_lobby.py` | 房間資訊卡、玩家卡片格；新增 `_LobbyInfo` 等純邏輯（有測試） |
| `ui/_role_prompt_window.py` | 角色與題目畫面 |
| `ui/canvas_widget.py`、`ui/drawing_screens.py` | 畫布放大、直式工具列、色盤卡、題目卡、倒數 |
| `ui/tk_voting.py` | 畫作卡片格、選取框、投票／棄票按鈕 |
| `ui/tk_screens.py` | 間諜猜詞、回合結算、最終排名 |
| `ui/app.py`、`ui/app_logic.py` | 視窗大小、主題色、等待文字附題目、`RoomChoice` |

**沒有改**：`core/`、`streaming/`、`p2p/`、`runtime/`、`web/`、封包格式、`PlayerView`、各畫面的建構參數與 callback。沒有新增任何套件。

### 測試

- `ruff check`、`ruff format --check`、`lint-imports`、`scripts/agent_workspace.py check` 全過。
- `pytest`：766 個通過（新增 Lobby、等待文字、房間列表的測試）。
  - `tests/web/test_lan.py` 在 macOS 要把 `127.0.0.1` 換成本機區網 IP 才會過；這和視覺升級無關（沒改這次的分支時結果相同）。
- 真實網路完整一局（1 個視窗＋3 個 bot 程式，視窗縮到最小 960×660）：
  Main Menu → Lobby → 角色 → 畫圖／間諜畫圖 → 等待 → 投票 → 間諜猜詞 → 結算 → 下一局，
  也測過「間諜潛伏成功」「被抓猜錯」「人數不足提前結束（排名）」。
- 每個畫面在最小視窗下量過需要的大小，都沒有超出（Lobby 1～10 人、結算 10 人、投票 10 張）。

### 已知問題與後續

- 網頁／iPad 版（`web/`）還是舊樣式，之後可以照同一組顏色改 `web/style.css`。
- 還沒在多台真的電腦上同時玩過這個分支。
- 開 PR 前要先告訴 A（Landing、Lobby、角色）、B（畫圖）、C（投票），因為改到他們的檔案。
- 自動測試看不到畫面長相，外觀要靠人眼確認。
