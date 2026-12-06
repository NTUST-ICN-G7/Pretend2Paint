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
| 等待、錯誤列、離開 | `app.py` | 主程式 | `LeaveRoom` |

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

## 7. 驗收方式

- 每頁都要確認：
  - `ruff check`、`ruff format --check`、`lint-imports`、`pytest` 全過。
  - 完整玩一局，四人以上，含平板。
  - 視窗縮到最小 960×660 不跑版。
- 不新增任何套件。
