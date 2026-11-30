# Progressive guessing | 漸進猜詞

## Research boundary | 研究範圍

This is a Core B branch based on Revision 2 #44, not a live wire contract. The current Demo uses its existing path. The research uses the frozen review and ballots, normalized `WordCard` answers/aliases, the immutable Revision 2 snapshot, and the original reference-void and disconnect rules. Revision 1 choices and papers remain in their original files. [Revision 2](MODERATION_REVISION_2_DESIGN.md) · [External sources](EXTERNAL_GAME_MECHANISM_RESEARCH.md)

本分支沿用 Revision 2 #44 進行 Core B 純模型研究。Demo 沿用原路徑。本模型使用凍結審查與選票、既有的答案／別名正規化、Revision 2 不可變快照及原有參考圖與斷線作廢。第一版材料維持原樣。[第二版](MODERATION_REVISION_2_DESIGN.md) · [外部來源](EXTERNAL_GAME_MECHANISM_RESEARCH.md)

| Model 模型 | Guessing and award 猜詞與獎勵 |
|---|---|
| TG0 | Historical single guess for caught or tied, including no valid ballots; escaped skips. ／ 被抓或平手（含無票）猜一次，逃脫跳過。 |
| TG1 | Universal single guess for a non-void attempt. ／ 所有未作廢局猜一次。 |
| TG2 | Two stages; report credits use independently selected economy. Default stage two requires additional flagged art. ／ 兩階段，報酬和猜詞分開，預設有新成立圖才開第二階段。 |
| TG3 | User proposal retained: only a stage-two correct answer releases the full funded report payout. ／ 保留原構想，只在第二階段猜對，才支付全額有資金來源的檢舉獎勵。 |
| TG4 | Basic percentage on normal settlement, remainder released by stage-two correctness. Sweep 0/25/50/75/100. ／ 平常付基本比例，第二階段猜對釋出餘額；比較五種比例。 |
| TG5 | Per-player and round limits plus complete first > second > miss pairwise margin checks. Reject infeasible combinations. ／ 個人及本局上限，並檢查完整一階段、二階段與失敗分差；不可行配置拒絕。 |
| TG6 | Short second stage with a pre-authored clue and the original gallery. Empty clue skips; literal answer or alias rejected. ／ 短第二階段，另加預寫提示並維持原畫廊；無提示跳過，拒絕文字直接含答案或別名。 |
| TG7 | Two stages with competitive scores separated from reviewer history. No report or elimination prize. ／ 兩階段並分離競賽分和審查紀錄，不發檢舉或淘汰轉移獎勵。 |
| TG8 | First stage determines competition; second is recorded privately for research only. Publication waits until the challenge closes. ／ 第一階段決定競賽分，第二階段只留私下研究紀錄，挑戰結束前不公開答案。 |
| TG9 | Same short retry with no new clues, including when there are no flags. ／ 同樣的短重試，沒有新線索，無成立圖也能測。 |

## Privacy, timing and atomicity | 私密、時序與原子性

A reference already received can never be unseen. If formally flagged, the host skips voting and all guesses and applies the independent reference-void settlement. Voters receive anonymous labels, with the retained reference identified only during voting. Suspicion does not enter formal support, visibility or payouts. The stage-one private view has only unflagged labels (not a finding of innocence). For the all-art research arm the stage-two view deliberately adds flagged anonymous artwork and marks it as flagged. It transmits no authoritative solution, author map, review tally, or identities. Artwork itself can contain a literal solution. Keep that arm confined to a controlled test with pre-labeled examples. In the hint arm classify cards as category, second descriptive clue or feature, and stratify by independent pilot difficulty. Lexical alias checks do not establish that a clue is semantically safe or sufficiently difficult.

已收過的參考圖無法「取消看過」。若該圖正式成立，房主直接跳過投票和猜詞，依參考圖作廢政策結算。投票階段才標明保留的參考圖。懷疑不進成立、可見性或獎金。第一階段私有視圖只含未成立違規的畫作編號，未成立不代表客觀清白。全畫作研究組第二階段刻意補上成立圖，附匿名編號與旗標，不發送權威答案欄位、作者、票數或其他身分。畫作本身仍可能寫出答案，因此只用預標資料作受控研究。提示組應區分類別、第二層文字或特徵，以獨立先導測試分層難度。字面和別名檢查不能保證語意安全或難度。

A prospective message envelope needs match ID, attempt ID, phase, stage, typed authenticated actor and request ID. Deadlines use server monotonic time and the cutoff is exclusive for answers. A single nonblank normalized submission consumes the stage. An exact retry produces the current snapshot, a changed or stale retry has no effect, and a stage-specific timer can only close its own stage. A correct first guess ends the session immediately. A late server timer starts eligible stage two at receipt of the lock event, so that stage gets its whole interval. Core A owns serialized event handling, exact snapshot installation and one publication. A disconnect before the single commit in either stage closes the attempt from its previous committed snapshot. A later disconnect preserves its committed result. TG8 computes the first-stage result at settlement and suppresses second-stage competitive effects. This experiment deliberately defers the commit rather than allowing mid-challenge publication. Keep phase changes, private payload checks, score breakdown and old protocol fallback in one coordinated integration. Use 20/25/30 and 5/8/10 seconds as experiment knobs only.

候選訊息應帶場次、局、phase、stage、經認證角色及操作 ID。以房主單調時鐘判定，正好截止不能交答案。正規化後非空的第一個有效提交消耗該階段。完全相同重試回傳現況，已換內容或過期要求不改狀態，計時器只能結束自己的階段。一猜對立即跳過第二段。計時事件若延遲，仍從實際鎖定時起給下一階段完整時間。Core A 負責序列化、安裝當前快照及發布一次。兩階段任一處在提交前斷線，都用上一個正式快照關局；更晚斷線保留結算。TG8 於結算取第一階段結果，二階段沒有競賽效果。研究採延後提交、不在挑戰中發布分數。正式整合要同時協調 phase、私密 payload、分項計分及舊協定相容。20/25/30 和 5/8/10 秒只供實驗。

## Verification and system cost | 驗證與系統成本

The candidate uses an isolated pure session and keeps the existing scoreboard APIs. The full host/player path would add one state/timeout and one spy-only view, with stage-aware late submissions and a stage-two readiness test. A hint is one bounded payload. A flagged gallery adds drawing data, needs the old framing/size limits and warrants separate approval for pre-reveal artwork disclosure. Team lead decides approval, vote-eligibility lock and investigation of observable UI. Core A, Streaming and UI must agree before introducing fields. Replay protection inside the pure model assumes the caller retains the latest snapshot and authenticates the sender.

此分支使用隔離純模型並沿用既有分數介面。正式房主與玩家端要增加狀態、計時、間諜私有視圖及舊階段拒絕。追加提示只需一段有界資料；成立畫廊增加圖量，須兼顧既有封包容量與公開前傳圖的邊界。組長決定核准、投票資格凍結及 UI 可觀察資訊。Core A、Streaming、UI 須先協調再新增欄位。純模型能拒絕重播的前提是呼叫端保留最新快照並認證傳送者。
