# Rule selection | 規則選擇紀錄

Status: research recommendation. ADR 0008 remains Proposed at the verified baseline; no team approval of these variants. [Demo #38](https://github.com/NTUST-ICN-G7/Pretend2Paint/pull/38) and the [Runtime #42 handoff](https://github.com/NTUST-ICN-G7/Pretend2Paint/pull/42) retain priority. #42 merged into its stacked base; the verified main tree still lacked Runtime, so a complete official Demo game remains NOT TESTED.

狀態為研究建議。核對時 ADR 0008 仍為 Proposed，這些選項尚未由全組核准。[Demo #38](https://github.com/NTUST-ICN-G7/Pretend2Paint/pull/38) 和 [Runtime #42 交接](https://github.com/NTUST-ICN-G7/Pretend2Paint/pull/42) 優先。#42 合入原堆疊基底，核對的主線仍無 Runtime，因此正式 Demo 完整遊戲仍為 NOT TESTED。

| Decision 問題 | Recommendation and rationale 決策與原因 |
|---|---|
| 1. Keep moderation? ／ 保留審查？ | Keep a candidate for after Demo only. Ship it if actual leakage occurs often enough to justify false findings and extra phase time. ／ Demo 後留候選；真人證明外洩具足夠頻率且審查成本合理，才納入。 |
| 2. M1 or M3? ／ M1 是否足夠？ | M1 is the simple control; Revision 2 did not show enough robust benefit for bundled M3. ／ M1 作基準。整套 M3 未展現足夠且穩健的利益。 |
| 3. Suspicion button? ／ 懷疑按鈕？ | Omit by default. Retain only as a private pilot if it improves comprehension or review quality. ／ 預設省略，若真人理解或判讀改善再留私有選項。 |
| 4. Adaptive reputation or quota? ／ 信譽與額度？ | Detached observation only, baseline fixed personal and total quota. Short histories and correlated agreement undermine rank-based redistribution. ／ 信譽先獨立觀察，個人與總額固定；短歷史與一致性相關不適合直接分配額度。 |
| 5. Competitive report points? ／ 檢舉競賽分？ | R0. A rival's score should not turn a report into the main game. ／ 採 R0，避免檢舉成為主要刷分。 |
| 6. Redistribute author debits? ／ 重分扣分？ | Omit by default. R6 is a capped research comparator if objective underreporting is observed. ／ 預設不重分。真人證明明顯漏檢後，才試封頂 R6。 |
| 7. Redistribute eliminated players' balances? ／ 淘汰分？ | E0. E1 targets high scorers and allows kingmaking; no link to guessed outcome. ／ 採 E0。E1 鼓勵針對高分與造王，也不綁猜詞。 |
| 8. Guess after escape? ／ 逃脫也猜？ | TG0. If players find spy turns unsatisfying, blind-test TG1 on duration and fun. ／ 維持 TG0。真人覺得間諜回合欠趣味才另測 TG1。 |
| 9. Two stages? ／ 要二猜嗎？ | Keep out of semester default. Trial TG8 as noncompetitive research if extra guessing is desirable. ／ 不進期末預設。需要多猜一次時，先試 TG8 非競賽。 |
| 10. Which information? ／ 二猜給什麼？ | Prefer controlled legal clues (TG6) for a pilot, time-only TG9 as control. All flagged imagery is a contained research arm. ／ 試合法追加提示 TG6，TG9 純時間作對照。成立畫廊只供受控實驗。 |
| 11. Bind reward to guessing? ／ 二猜連動獎金？ | Reject TG3/TG4 as defaults. TG5's narrow margin guarantee adds complexity and still misses coalition utility. ／ 拒絕 TG3/TG4 作預設。TG5 只證局部條件，增加複雜度且不能排除串通誘因。 |
| 12. Which scoring? ／ 勝負分？ | Keep G0 for schedule compatibility. Compare bounded G4/G5 with eligible denominator and no report awards after Demo. Avoid increasing caught-score above escape. ／ 為時程留 G0，Demo 後用固定分母、無檢舉分比較 G4/G5，避免被抓更有利。 |
| 13. Remove which ideas? ／ 淘汰哪些？ | Drop full elimination transfer, uncapped hidden-mark layer, automatic scoring from agreement or supposedly causal second-correct trigger. ／ 淘汰全額淘汰轉移、不限額遮圖、從一致或二猜對直接給競賽收益。 |
| 14. Which measures need people? ／ 哪些要真人？ | Legibility and comprehension, difficulty of hints, early submission, acceptability and actual fun versus wait. ／ 可讀性、理解、提示難度、提前交答案、實際趣味和等待負擔。 |
| 15. Minimal semester release? ／ 期末最小正式版？ | Demo-style moderation-off, one established guess flow, existing scoring and disconnect semantics. If the team requires moderation for the release, add only M1 fixed quota, author-only reference void, R0/E0 and TG0, after separate confirmation. ／ 展示路徑、無審查、一階段既有觸發、沿用計分和斷線。若團隊要求期末審查，另核准後只加 M1 固定額度、參考圖作者處罰、R0/E0 與 TG0。 |

## Acceptance and integration decision | 驗收與接線決策

| Evidence 證據 | Status 狀態 |
|---|---|
| TG0–TG9, 4–10, all established vote states, times, replay, disclosure, reference/disconnect voids, penalties and bounded payout counterexamples. ／ 各模式、4～10 人、選票結果、期限、重播、揭露、作廢及分配反例。 | PASS in isolated source/tests ／ 隔離純邏輯 |
| Paired synthetic arms, duration sweeps, agent best responses and exhaustive oracle grid. ／ 配對合成、時間敏感度、代理人與窮舉。 | PASS synthetic ／ 合成 |
| M0/M1/M2, R2, B1/B2, legacy API/packets and Demo regression. ／ 第一／二版、原 API／封包和 Demo 回歸。 | PASS in full test suite. Branch PR supplies exact-head CI. ／ 已執行全量，精確 GitHub 結果見本 PR。 |
| Human trial, signed-off rules, actual hint curation, staged Runtime or Streaming, LAN and target client UI. ／ 真人、規則核准、提示審核、Runtime／封包與實機。 | NOT TESTED here ／ 尚未驗收 |
| Claim that stage-two success proves artwork causality, or that outcome votes determine truth or block majority collusion. ／ 二猜證明圖作因果、票數是真值或保證阻止多數串通。 | UNSUPPORTED ／ 定義上無法推出 |

The next release increment is the existing Runtime-to-main integration, with end-to-end Demo verification. If the leader approves a separate study, first build a paper prototype and use R0/E0 with M1 and TG0 as the control. A private TG8/TG6 comparison needs one new timer, actor-bound stage IDs, a private bounded UI view and repeat/reorder tests. Adding rewards also needs policy preflight, scoring visibility, and complete projected boards, which is poor value on the current schedule. Leadership decisions are limited to whether the semester includes moderation at all, the definition of reportable text, and whether a small noncompetitive retry study may be run.

下一個正式增量仍是 Runtime 接回主線並跑完整 Demo。若組長同意獨立研究，先做紙上版及 M1 固定額度、TG0、R0/E0 對照。TG8/TG6 私下比較須增加計時、角色綁定的 stage、受限的私有 UI 與重複／亂序測試。若再加獎金，還須事先驗證分差條件、協調計分顯示及試算完整分數板，不符合目前時程。只待三項決策：期末是否含審查、可檢舉文字定義、是否做小型非競賽二猜試玩。

## Whole-game update | 從無審查基準重新選擇

Start with the #38 S0 controls independently of #29. For the Demo, keep one conditional guess, one randomly selected civilian reference, locked anonymous votes, current score and approved disconnect semantics. Verify the recipient and wire gates before running the integrated game. For semester delivery prefer S0 unless post-game observations show repeated material leakage. Then compare simple S3 (fixed M1, no reporter points, reference void and non-reference filtering) against S0. Before S3, a private after-game observer note can establish whether there is a problem. Test either fixed individual ballot points or a different reference source separately. Keep the existing two-guess and economic studies as research comparators.

以 #38 S0 為獨立對照。Demo 維持一次條件猜詞、一般玩家均抽參考圖、匿名鎖票、現行計分與已核准斷線。整合前核對收件及封包。期末先採 S0，除非局後觀察出現多次實質洩題，才對照精簡 S3（固定 M1、檢舉無分、參考圖作廢與其他圖過濾）。在 S3 前可先做局後觀察。固定個人投票分與更換參考來源應分開測。既有二猜與分數實驗保留作研究比較。

[Independent baseline, alternatives and quantitative role exposure](WHOLE_GAME_DESIGN_REASSESSMENT.md) · [整體基準、替代方案與角色計算](WHOLE_GAME_DESIGN_REASSESSMENT.md)
