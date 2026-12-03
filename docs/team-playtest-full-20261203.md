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

## 已驗證

- 4 個 Tk 玩家、真實 TCP/UDP，開房者加 `--full-round`：兩回合完整走完（被抓、逃脫、最終排名）；間諜投票時拿不到畫廊，公開前沒有作者或答案。
- 沒加 `--full-round`：仍停在間諜交畫後。
- `tests/web/test_lan.py` 在 macOS 用區網 IPv4 全部通過（原測試用 `127.255.255.255` 廣播，macOS 不支援，所以本機會逾時）。
- 尚未：多台實體電腦、iPad 實機、Apple Pencil。
