# 12 月 3 日 iPad 區網試玩

全員使用同一個試玩 commit。iPad 和其他裝置連到同一個可互通的手機熱點，由一台筆電執行 Web Adapter。iPad 只需 Safari。Adapter 中每個配對工作階段都是一個真正的玩家，使用自己的 Runtime、網路身分與操作佇列。

## 下載並啟動

從 [12/3 試玩分支](https://github.com/NTUST-ICN-G7/Pretend2Paint/tree/validation/team-playtest-ipad-20261203)下載，commit 見 [#47 的 12/3 通知](https://github.com/NTUST-ICN-G7/Pretend2Paint/issues/47)。已有專案時，可用後面的獨立 worktree 步驟。

### Windows PowerShell

如果尚未安裝 Git 或 uv，先安裝，再重開 PowerShell。

```powershell
winget install --exact --id Git.Git --source winget
winget install --exact --id astral-sh.uv --source winget
```

```powershell
git clone --branch validation/team-playtest-ipad-20261203 --single-branch https://github.com/NTUST-ICN-G7/Pretend2Paint.git Pretend2Paint-iPad
Set-Location Pretend2Paint-iPad
git rev-parse HEAD
uv python install 3.14
uv sync --locked --python 3.14
ipconfig
```

從 `ipconfig` 找到連手機熱點的 Wi-Fi IPv4。把下方範例換成實際 IPv4，然後讓終端機保持開啟。

```powershell
uv run python -m pretend2paint.web --host 192.168.43.25
```

### Windows 出現 Python os error 4551

如果 Windows 封鎖 uv 下載的 Python，改從 [python.org 的 Windows 下載頁](https://www.python.org/downloads/windows/)或學校核准的軟體管道安裝官方 Python 3.14。用 `py -0p` 或安裝程式顯示的路徑找到官方 `python.exe`。以下是傳統使用者安裝位置的範例，如位置不同，請改成實際路徑。

```powershell
$python = "$env:LOCALAPPDATA\Programs\Python\Python314\python.exe"
& $python -c "import sys, tkinter; print(sys.executable); print(sys.version)"
$env:UV_PYTHON_PREFERENCE = "only-system"
uv sync --locked --python $python
uv run --python $python python -m pretend2paint.web --host 192.168.43.25
```

另一個 PowerShell 也需設定同樣的官方 Python 路徑與 `UV_PYTHON_PREFERENCE`，再以 `uv run --python $python python -m pretend2paint` 開 Tk。若官方 Python 也被封鎖，請使用符合該裝置政策的安裝途徑。

### macOS Terminal

已有 Git、Homebrew 時可按下列指令執行。Homebrew 安裝方式見 [brew.sh](https://brew.sh/)。

```bash
brew install uv
git clone --branch validation/team-playtest-ipad-20261203 --single-branch https://github.com/NTUST-ICN-G7/Pretend2Paint.git Pretend2Paint-iPad
cd Pretend2Paint-iPad
git rev-parse HEAD
uv python install 3.14
uv sync --locked --python 3.14
```

在「系統設定 → Wi-Fi → 熱點詳細資訊 → TCP/IP」找 IPv4。用實際 IPv4 取代範例。

```bash
uv run python -m pretend2paint.web --host 192.168.43.25
```

### 已有 repo 或下載 ZIP

在現有 repo 中執行，保留原工作樹。核對 SHA，再依所用系統安裝 Python 及執行 `uv sync --locked`。ZIP 版本可直接在解壓縮後的資料夾執行。

```text
git fetch origin refs/heads/validation/team-playtest-ipad-20261203
git worktree add --detach ../Pretend2Paint-iPad FETCH_HEAD
cd ../Pretend2Paint-iPad
git rev-parse HEAD
```

## iPad Safari 與同機 Tk

1. 所有人連到同一個手機熱點。啟動 Adapter 的筆電把終端機顯示的 `http://IPv4:8765/` 與配對碼私下交給 iPad 玩家。Safari 要保留 `http://`。
2. 在 Safari 輸入配對碼、暱稱。開房時填房名。加入時從清單點房間，或輸入房間碼／房主 IPv4。如果是網頁玩家開房，手動加入填其大廳顯示的 `IPv4:UDP埠`。桌面開房者預設使用 UDP 50505。
3. 同一台筆電可在第二個終端機執行 `uv run python -m pretend2paint`，或使用上述官方 Python 指令。每個 Safari 頁面需要自己的配對，預設最多四位網頁玩家。共用房間探索 UDP 50505，每個網頁玩家使用自己的 UDP 50520 起始埠，遊戲 TCP 埠由系統分配。可用 Adapter 的 `--players` 設 1～10 席，`--peer-port` 改起始 UDP 埠。避免在同一台筆電以同一埠範圍再開一個 Adapter。
4. 四人到齊後，由房主開始。從網頁畫布使用手指或 Pencil，等到接受回執再確認是否已送出。旋轉螢幕會依同一組比例座標重繪。等待期間如果逾時，仍以房主結果為準。
5. 遊玩中保持頁面前景。關閉、重新整理或失去 HTTP 連線約 25 秒後，原網頁玩家離線。重新配對會建立新玩家，進行中的遊戲無法重連。

## 隱私與熱點排查

- Adapter 預設只監聽本機。以 `--host` 指定筆電的區網 IPv4 後才對該介面提供服務。HTTP 和現有遊戲區網通訊未加密，請使用受信任的私人熱點，並私下交換配對碼。配對碼在每次重啟時更新。遊戲資料和工作階段只保存在執行期間的記憶體。
- 開不了 Safari 網頁時，先在主機瀏覽器開終端機列出的同一個 IPv4 網址，再確認 iPad 和主機連相同熱點、URL 有 `http://`、IPv4 未因重連而更換。允許受信任私人網路中的 Python TCP 8765。若熱點禁止裝置互通，換成允許互通的手機熱點或私人區網。
- 網頁可開但房間不出現時，用明確的房主 IPv4 或 `IPv4:UDP埠` 查房。同機開多個玩家時，優先用清單或房間碼。確認 Python 可接收 UDP 50505 和已配置的網頁玩家 UDP 埠，也能建立遊戲所需的 TCP 連線。無需路由器轉發，也無需關閉防火牆。

## 正常回合的範圍

真人入口可開房、加入、發題、作畫、收參考圖與提交回執，並處理斷線作廢。現行保密規格下，正常回合暫停在間諜交畫截止後。投票與猜詞介面已接既有 Runtime。完整流程只以限定合成畫作隔離測試。要進行真人完整回合，請玩法、Core／Runtime、Streaming 及資訊保密的相關負責人共同確認 DESIGN §2.4 的兩項限定收件例外。投票畫廊只逐一單播給本局有資格的一般玩家，猜詞畫廊只單播給本局需要猜詞的間諜。正式啟動入口沒有開啟畫廊的測試參數。
