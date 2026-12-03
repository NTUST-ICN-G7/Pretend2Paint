# 12 月 3 日完整一局試玩

以 [`validation/team-playtest-ipad-20261203`](team-playtest-ipad-20261203.md) 為基礎，**開房者加 `--full-round`** 就能玩到投票、猜詞、公開、分數與下一局。其他玩家不用加。

> DESIGN §2.4 的兩種公開前畫廊（`GALLERY` 給一般玩家、`SPY_GALLERY` 給間諜）**尚待組長核准**，只在這個試玩分支由開房者手動開啟，不進 `main`。沒加 `--full-round` 時和原本一樣停在間諜交畫後。

## 取得同一版

```bash
git clone --branch validation/team-playtest-full-20261203 --single-branch https://github.com/NTUST-ICN-G7/Pretend2Paint.git Pretend2Paint-full
cd Pretend2Paint-full
uv python install 3.14
uv sync --locked --python 3.14
```

已有專案的人：`git fetch origin validation/team-playtest-full-20261203` 後切過去，再 `uv sync --locked --python 3.14`。所有人 `git rev-parse HEAD` 要相同。

## 啟動

| 誰 | 指令 |
| :--- | :--- |
| 開房者（電腦） | `uv run python -m pretend2paint --full-round` |
| 其他電腦玩家 | `uv run python -m pretend2paint` |
| 有 iPad／手機玩家時，在一台電腦另開終端機 | `uv run python -m pretend2paint.web --host <這台電腦的區網 IPv4>` |
| iPad 玩家當開房者時 | 上一行再加 `--full-round` |

macOS 若 `uv run` 找不到 `pretend2paint`，改用 `PYTHONPATH=src .venv/bin/python -m pretend2paint`。區網 IPv4：macOS `ipconfig getifaddr en0`，Windows `ipconfig`。

## 玩法

1. 全員連同一個網路（學校／訪客 Wi-Fi 常擋，改用手機熱點）。
2. 開房者建立房間；其他人輸入**四位房號**加入，清單沒出現就輸入開房者 IP。
3. 至少 4 人後開房者按開始。畫圖 → 間諜看參考圖畫 → 投票 → （被懷疑時）間諜猜詞 → 公開 → 分數。開房者按「下一局」，預設 5 回合。
4. iPad 用 Safari 開終端機印出的網址、輸入配對碼，頁面保持前景，不要鎖屏或重新整理。

## 12/3 試玩回饋後的修改

| 回饋 | 修改 | 改到誰的程式 |
| :--- | :--- | :--- |
| 送出按鈕不明顯（灰底白字） | macOS 會忽略 `tk.Button` 的底色；改用 `FlatButton`（Label 畫的按鈕），主要按鈕有底色、停用時變灰 | B（畫布、畫圖、審查）、C（投票）、D、主程式 |
| 投票不確定選到哪張 | 選到的卡片整張變色、加粗外框、寫「✓ 已選這張」 | C |
| 大家都做完還要等 | 投票原本就會提早結束；畫圖與間諜畫圖改成該交的人都交了，倒數縮短為寬限 2 秒 | Core A（server） |
| 想要水桶填滿 | 工具列加「🪣 填滿」，填滿區域以一列一筆的橫線存成筆畫；`MAX_STROKES` 500 → 2000（`MAX_POINTS` 仍 5000，10 張最大畫作仍在 4 MiB 內） | B（畫布）、Core（codec）、新檔 `ui/bucket_fill.py` |
| 分數落差太大 | 試玩分數：投中間諜 +2（間諜被抓又猜錯 +3），間諜潛伏 +5、被抓猜對 +3／猜錯 0、平票猜對 +4／猜錯 +1，不隨人數放大 | Core（`PLAYTEST_SCORES`，未改 Core B 的預設值） |

以上都是試玩用的決定，請各負責人確認後再決定是否保留。

## 已驗證

- 4 個 Tk 玩家、真實 TCP/UDP，開房者加 `--full-round`：兩回合完整走完（被抓、逃脫、最終排名）；間諜投票時拿不到畫廊，公開前沒有作者或答案。
- 沒加 `--full-round`：仍停在間諜交畫後。
- `tests/web/test_lan.py` 在 macOS 用區網 IPv4 全部通過（原測試用 `127.255.255.255` 廣播，macOS 不支援，所以本機會逾時）。
- 尚未：多台實體電腦、iPad 實機、Apple Pencil。

## 平板（網頁版）同步

網頁版（`python -m pretend2paint.web`）也加上同樣的改動：

- 畫圖工具列多了「✏️ 畫筆」「🪣 填滿」，填滿跟電腦版同一個做法（切小格、同顏色相連的區域一列一條線）。
- 投票改成「先點一張畫 → 按綠色『確定投給 Dx』」，選到的畫會變藍框並顯示「✓ 已選這張」。
- 提交、送出答案、下一局都改成綠色大按鈕。
- 等待文字改成「一般玩家正在畫圖……／其他玩家正在投票……」，拿掉舊的試玩說明。

網頁檔案是每次開頁面時從資料夾讀的，所以 `git pull` 後平板**重新整理頁面**就好（重新整理會離開房間，請在大廳時做）。
