# core — 遊戲核心邏輯 / Game Core

負責人：張瀚元、鄒聿銘。

## 概觀 / Overview

Core A can import the authorized referee primitives from `pretend2paint.core.rules`. ADR 0007 places the referee inside the room owner's process. Core A owns its event ordering, timers, state assignment and publication.
Core A 可從 `pretend2paint.core.rules` 匯入裁判函式。依 ADR 0007，裁判在房主的程序執行，事件順序、計時、狀態提交及派送由 Core A 負責。

## Core A integration / 整合入口

```python
from random import Random
from pretend2paint.core import rules

rng = Random(12)  # reproducible example; inject the server RNG in a game
players = ("host", "b", "c", "d")
bank = rules.WordBank.from_records([{"answer": "pear", "hint": "a fruit"}])
used = set()
progress = rules.RoundProgress(target_rounds=2).begin_attempt()
card = bank.draw(rng, used, last_answer=None)
spy = rules.choose_spy(players, rng)
private = rules.deal_words(players, spy, card)
assert private[spy].text == card.hint
settled = rules.settle_void_disconnect(
    progress=progress,
    attempt_id=1,
    players=players,
    spy_history={},
    ledger=rules.ModerationLedger(),
)
assert settled.progress.completed_rounds == 0
assert settled.progress.begin_attempt().current_attempt_id == 2
```

| API | 呼叫時機及資料責任 |
| --- | --- |
| `WordBank.from_records / draw` | Runtime 讀取題庫後注入；A 保存每場 used 與上一個已發出的答案。作廢也保留用題紀錄。 |
| `choose_spy / deal_words` | 此入口採均勻抽取。A 只單播該收件者的 role、text，帶目前 match_id、attempt_id。整份對照僅供房主保管。 |
| `complete_drawings / shuffle_gallery / resolve_blind_pick` | A 提供合格作者與最後已接受的 common.Drawing。缺件補 common.BLANK_DRAWING；傳給間諜的參考圖不帶作者。 |
| `is_correct_guess / apply_scores / rank_with_ties / winners` | 正規化比對、套用已驗證增量、傳入合格玩家分數表後排序；排名回傳 (player_id, score, rank)。 |
| `RoundProgress / settle_void_disconnect` | #8 核准的提交前斷線。用移除前的名單與先前已提交的 ledger/history，得到唯讀增量與新進度。輸入錯誤、已關閉或過期 attempt 拋出 RuleError。 |

Process a disconnect only on the authoritative server for a currently active player. Check match and attempt, consume the current snapshot, install the result once before any await or publish, then apply roster changes. Calling a pure function twice on the same old snapshot cannot serialize events. Freeze the board with the other committed fields. Current Streaming expects outcome=void, void_reason=disconnect, scores, deltas, completed_rounds, match_id, attempt_id, violations and removed_players. Keep unpublished data private.
僅由房主處理仍在場玩家的離線事件。先核對場次與局次，讀取目前快照，在任何 await 或公開之前一次寫入新結果與分數，再異動名單。使用同一份舊快照重複呼叫純函式無法替事件排序。斷線結果只發送上述協定欄位。

## Existing policy models / 既有規則模型

`pretend2paint.core.part_b` 保留舊版 API（含候選數值與玩法）。GameServer 目前使用 flow.LobbySettings；v1.2 的 GameConfig 有不同的 Phase、秒數及人數上限。#29 的 v5.3 與 #38 的精簡玩法需各自審查。完整多人遊戲仍須 Core A 與 Runtime 接線。

## 快速檢查 / Quick checks

```bash
uv run python -m pretend2paint.core.part_b.examples.rules_demo
uv run pytest tests/core/test_part_b_*.py
```

### v6 正常回合的隔離 API（待組長核准）

`from pretend2paint.core.rules import demo`。逐一呼叫 `pick_reference`、
`build_anonymity_map`、`vote_options`、`resolve_ballots`、`guess_required`。
房主依目前局次保存作者對應；每局只建立一次。用 `rules.is_correct_guess`
判定答案，逾時傳 None。已驗證的本局票與猜詞結果交給 `demo.settle_round`。
房主以單一賦值安裝 `result.state` 再發送結果，中間不 await。斷線分支以
同一個當前狀態呼叫 `demo.settle_void_disconnect`。兩個 API 都比對
match_id 及 attempt_id，保留離開者的歷史。最後排名由當前有效名單過濾。
此入口不執行審查或處罰。DESIGN §2.4 的兩種公開前匿名畫廊仍待組長決議。

```python
from pretend2paint.core import rules
from pretend2paint.core.rules import demo

players = ("host", "b", "c", "d")
state = demo.MatchState("m", rules.RoundProgress(2), dict.fromkeys(players, 0))
state = state.begin_attempt(players)
result = demo.settle_round(
    state=state,
    match_id="m",
    attempt_id=1,
    spy="d",
    safe_author="b",
    ballots={"host": "d", "c": None},
    guess_correct=False,
    rules=demo.ScoreRules(),
)
state = result.state
assert state.progress.completed_rounds == 1
```
