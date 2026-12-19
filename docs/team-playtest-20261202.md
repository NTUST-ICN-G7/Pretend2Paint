# 12 月 2 日團隊試玩

四人以上可測開房、加入、私密發題、畫作回執、間諜參考圖和斷線流程。**正常回合目前停在間諜交畫截止後。** 公開前匿名畫廊尚待組長核准，因此預設停在進入投票前。組員請使用同一個試玩 commit。 [保密規格](../src/pretend2paint/core/DESIGN.md)

## Windows PowerShell 從零啟動

需要 Git 與 Windows 的 `winget`。已有 Git、uv 時，跳過各自的安裝指令。安裝後開一個新的 PowerShell，讓 PATH 生效。

```powershell
winget install --exact --id Git.Git --source winget
winget install --exact --id astral-sh.uv --source winget
```

```powershell
git clone --branch validation/team-playtest-20261202 --single-branch https://github.com/NTUST-ICN-G7/Pretend2Paint.git Pretend2Paint-playtest
Set-Location Pretend2Paint-playtest
git rev-parse HEAD
uv python install 3.14
uv sync --locked --python 3.14
uv run python -m pretend2paint
```

`git rev-parse HEAD` 應與 [Issue #47 的試玩通知](https://github.com/NTUST-ICN-G7/Pretend2Paint/issues/47)所列 SHA 一致。GitHub 分支頁也可選 **Code → Download ZIP**，解壓縮後從 `uv python install 3.14` 開始。Windows 若有多套 Python，以 `uv run python -c "import sys; print(sys.version); print(sys.executable)"` 確認目前用 3.14。

## 已有 Git 專案

用相鄰的獨立 worktree 保留原工作目錄和分支。從現有 repo 執行：

```powershell
git fetch origin refs/heads/validation/team-playtest-20261202
git worktree add --detach ../Pretend2Paint-playtest FETCH_HEAD
Set-Location ../Pretend2Paint-playtest
git rev-parse HEAD
uv python install 3.14
uv sync --locked --python 3.14
uv run python -m pretend2paint
```

## 開房與加入

1. 所有人連到同一個可互通的區網。房主在 Tk 畫面建立房間。
2. 其他人從房間清單查四位房間碼，在「加入房間」表單輸入。清單找不到時，輸入房主大廳顯示的區網 IPv4，例如 `192.168.1.25`，也可在房主 PowerShell 跑 `ipconfig` 查看。手動查詢的預設 UDP 埠為 `50505`。`IP:port` 中的 port 是 discovery 埠。
3. Windows Defender 防火牆如跳出提示，在受信任的私人網路允許本次由 uv 執行的 `python.exe`。區網探索與手動 IP 查詢使用 UDP 50505，遊戲資料使用系統分配的 TCP 監聽埠。玩家彼此也需要能建立 TCP 連線。若訪客 Wi-Fi 或校園網路隔離裝置，改用可互通的區網。
4. 看到至少四人都在名單上後，由房主按開始。確認每人看到自己的題目或提示。一般玩家交畫後等待房主回執，間諜稍後只收到一張參考圖，再提交自己的畫作。
5. 如要驗證斷線，用四人房讓一位非房主在正常結算前離開。剩下三人應看到本局作廢，無分數變動，遊戲結束。

## 完整一局尚待核准的事項

請組長按 DESIGN §2.4 確認兩種公開前封包的例外。投票時把匿名 `GALLERY` 逐一單播給仍在場的一般玩家。需要猜詞時，把匿名 `SPY_GALLERY` 只單播給本局間諜。作者對應、身分、答案及即時票數仍依保密規格處理。未確認前，這份分支的真人多人試玩範圍到間諜提交、回執與斷線流程。
