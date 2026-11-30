# Moderation Revision 2 | 審查制度修訂 2

## Baseline and scope | 基準與範圍

The experiment is stacked on [Revision 1 #43](https://github.com/NTUST-ICN-G7/Pretend2Paint/pull/43), whose original M0, M1, M2, B1, B2, model and results remain readable in [the Revision 1 rationale](MODERATION_DESIGN_RATIONALE.md). The lineage is [Core A/B agreement](https://github.com/NTUST-ICN-G7/Pretend2Paint/issues/11#issuecomment-7168048387), [v5.4 rules](https://github.com/NTUST-ICN-G7/Pretend2Paint/blob/14764cdc6e24970c13d08807fe69ecae5656b53c/docs/game-rules.md), [v5.4.1 design](https://github.com/NTUST-ICN-G7/Pretend2Paint/blob/14764cdc6e24970c13d08807fe69ecae5656b53c/src/pretend2paint/core/DESIGN.md) and the [full candidate #29](https://github.com/NTUST-ICN-G7/Pretend2Paint/pull/29). [Demo #38](https://github.com/NTUST-ICN-G7/Pretend2Paint/pull/38) removes moderation for the demo proposal. Team approval for a semester-release moderation policy is pending. Core B's December 2 scoring, Streaming and Demo paths remain on the original branches. Runtime #42 was merged into its stack base and remained outside main at this revision's verified baseline.

本研究疊在 [Revision 1 #43](https://github.com/NTUST-ICN-G7/Pretend2Paint/pull/43)，原有 M0、M1、M2、B1、B2、模型與結果仍在 [Revision 1 設計說明](MODERATION_DESIGN_RATIONALE.md)。沿用 [Core A/B 共識](https://github.com/NTUST-ICN-G7/Pretend2Paint/issues/11#issuecomment-7168048387)、[v5.4 規則](https://github.com/NTUST-ICN-G7/Pretend2Paint/blob/14764cdc6e24970c13d08807fe69ecae5656b53c/docs/game-rules.md)、[v5.4.1 設計](https://github.com/NTUST-ICN-G7/Pretend2Paint/blob/14764cdc6e24970c13d08807fe69ecae5656b53c/src/pretend2paint/core/DESIGN.md) 與[完整候選 #29](https://github.com/NTUST-ICN-G7/Pretend2Paint/pull/29) 的脈絡。[Demo #38](https://github.com/NTUST-ICN-G7/Pretend2Paint/pull/38) 提議展示版移除審查。期末交付是否保留審查仍待團隊核准。12/2 Demo 計分與 Streaming 接線維持原分支。核對當下 Runtime #42 已合入堆疊基底，仍未進主線。

## Research switches | 研究開關

| Module 模組 | Implementation and separate control 實作與獨立控制 |
|---|---|
| M3-R | `ReputationPolicy` and `reputation_enabled`: raw/Beta prior, window, recency, relative weights, graded misses, leave-one-out. ／ 原始比例、Beta 先驗、窗口、近期權重、分級與留一法。 |
| M3-S | `allow_suspicion`, `editable`, B1 or B2. ／ 懷疑、立即鎖定或截止前可編輯，以及逐張或雙張。 |
| M3-Q | `QuotaPolicy.adaptive`, individual limits and randomized ties. ／ 個人上下限與同分隨機配置。 |
| M3-B | Fixed, floating or historical total budget with explicit bounds. ／ 原始固定總額、浮動總額及信譽總額。 |
| M3-I / M3-E | Independently select report rewards R0–R6 and elimination rewards E0–E5. ／ 檢舉獎勵與淘汰分配分別選擇。 |
| M3-G | G0–G5 civilian curves, vote denominator, separate spy deception and comeback sliders. ／ 一般玩家比例曲線、分母、獨立間諜偽裝與翻盤參數。 |
| M3-A / M3-P | [Agent experiment](MODERATION_REVISION_2_EXPERIMENTS.md) and [paper playtest](GAMEPLAY_AND_MODERATION_EXPLAINED.md). ／ 代理人研究與紙上試玩。 |

Individual strategic behavior includes spending early quota on attractive or easy-consensus artwork, or abstaining to change a valid-only denominator. A minority can coordinate on an anonymous tile without knowing the reference. A threshold coalition can manufacture findings. There is no objective text classifier in this study. Host modifications or external answer sharing cannot be controlled by these voting rules.

個人策略性行為包括把前幾票花在容易形成共識的畫作，或用棄票改變有效票分母。少數人可以對同一張匿名圖串通，不必知道參考圖。達門檻的團體可以製造誤判。本研究沒有客觀文字分類器。房主程式被修改與外部交換答案都無法透過這些表決規則控制。

## Suspicion and server authority | 懷疑與伺服器權威

Every tile has one final state, clear, suspect or report. Immediate mode locks the first committed mark on each tile. Editable mode accepts a strictly increasing per-reviewer request sequence in the current match, attempt, batch and before the host's deadline. Clearing or downgrading a report refunds quota during that batch. Duplicate and stale sequences, exhausted quota, stale batches, unauthorized roles and deadline equality are rejected. Closed marks cannot be changed. Each reviewer only sees their own status and remaining quota. The spy receives no review view. The host associates private reference identity only after the final batch. Even all players suspecting all drawings leaves findings, penalties, voids and guess visibility unchanged.

每張圖只有一種最終狀態：未標記、懷疑或正式檢舉。立即鎖定模式會鎖住每張圖的首個非空標記。可編輯模式須使用同一檢舉者嚴格遞增的操作序號，且場次、局、批次一致、房主截止時間未到。同批次取消檢舉或降級為懷疑會返還額度。重複／過時序號、超額、舊批次、未授權角色及剛好到截止時刻都拒絕。已鎖定圖不再修改。玩家僅能看見自己的標記與剩餘額度；間諜不收審查畫面。參考圖只在最後批次鎖定後由房主私下比對。全員懷疑全部圖，也不會改變成立、處罰、作廢或猜詞畫廊。

B1 uses 5 seconds for one tile, B2 compares 7 or 8 seconds for a pair with an odd single tile at 5 seconds. Those are clock-model parameters. Human trials should also use an untimed control and a 10-second pair, alternate left/right, and track accidental report selection, corrections, text readability, and whether both tiles were actually inspected.

B1 每張 5 秒，B2 候選為兩張 7 或 8 秒，奇數最後一張仍為 5 秒，皆是時鐘模型參數。真人另做不限時控制組與 10 秒雙張組，交換左右位置，記錄誤按檢舉、更正、文字可讀性及是否真的看完兩張。

## Reputation and quotas | 信譽與額度

For weighted support evidence, use $R=(\alpha+s)/(\alpha+\beta+s+f)$. The raw rate uses zero prior and 0.5 when empty. With Beta(2,2), one favorable observation moves 0.5 to 0.6 rather than 1. We evaluate weights 0.1, 0.25 and 0.5, a per-attempt suspicion weight cap of 0.5, a five-observation-attempt window and optional decay. A window counts informative attempts for that reviewer. Silence, spy turns and fully neutral attempts do not become negative observations or age the slice. When enabled, leave-one-out excludes the reviewer's own report from support to reduce a pivotal reporter's guaranteed agreement. It consequently under-credits sincere pivotal reports as well. An observation with zero support or exactly one vote below threshold can receive discounted negative weight under the graded policy, while neutral treats unconfirmed cases as no evidence. The server releases no reputation ledger, author mapping or per-target report totals.

加權證據使用 $R=(\alpha+s)/(\alpha+\beta+s+f)$。原始比例相當於零先驗，無資料時用 0.5。Beta(2,2) 下一次有利觀察把 0.5 改為 0.6，原始比例則直接變成 1。比較懷疑權重 0.1、0.25、0.5，每局懷疑總權重上限 0.5、最近五次有資訊的局及可選衰減。窗口以個人有資訊的局計算，未檢舉、間諜局和完全中性的局不會記成負面或推移窗口。留一法排除本人檢舉，降低臨界票為自己加分的內生性，但也低估真誠的臨界票。分級政策對零支持與差一票未達門檻施予較低負權重，中立政策則不給未成立案例負面證據。房主不發布信譽帳本、作者對應或每圖檢舉票數。

Counterexamples include hedging by suspecting every drawing, targeting obvious consensus, and coordinating enough votes that leave-one-out still passes. With neutral failures a reviewer who suspects all tiles earns positive evidence whenever anything is confirmed. A cap limits the rate of inflation but does not remove the incentive. With five useful rounds and a rotating spy, a player may have only four civilian opportunities and fewer observed reports. Assigning larger quotas from that evidence can create a feedback loop. Minimum positive quotas, different seed-based tie order each attempt, a prior and a fixed upper bound reduce permanent exclusion. They do not establish a fair estimate or guarantee rehabilitation.

反例包括把每張圖都標成懷疑、只選容易形成共識的畫，以及串通到扣除本人仍可達標。未成立不扣權重時，懷疑所有圖的人只要有任何圖成立就可能取得正向證據。上限只能抑制膨脹，無法消除誘因。五個有效回合且間諜輪替時，一人可能僅有四次一般玩家機會，有效檢舉證據更少。依此給更高額度會形成正回饋。正的最低額度、每局隨機同分排序、先驗與固定上限可降低永久排除，但不能保證信譽公平或一定恢復。

For $N$ players, $T=\lceil2(N-1)/3\rceil$ and $Q_0=\lceil(N-3)/2\rceil$. Each reporter has one vote per target. Selecting $k$ simultaneous targets is feasible exactly when $\sum_i\min(q_i,k)\ge kT$, with unrestricted reviewer-to-target edges including self-reports. The capacity $K$ is the largest such $k$. Non-void guess access has at least $N-2-K$ new labels. For a target $L$, reject allocations with $K>N-2-L$, even when a global sum looks reasonable. A sufficient but possibly tighter budget cap is $B_{max}=T(N-2-L+1)-1$. For N=10 and L=2 it is 41. With T=2, caps [5,1,0] and [2,2,2] have the same total, but support one versus three targets. This example concerns capacity analysis, not the admissible positive-quota policy. If self-report edges are removed, reevaluate via the actual bipartite graph. At N=4 or 5, a fixed total and one guaranteed slot per reviewer leave no reallocation space. An impossible requested bound fails before review. Flags do not guarantee any residual picture contains an independent useful clue.

在 $N$ 人時，$T=\lceil2(N-1)/3\rceil$、$Q_0=\lceil(N-3)/2\rceil$。每人對每圖只有一票。允許檢舉任何圖且可自我檢舉時，$k$ 張圖能同時達標的充要條件為 $\sum_i\min(q_i,k)\ge kT$，取最大 $k$ 得容量 $K$。未作廢且進猜詞時，至少有 $N-2-K$ 張新增可見圖。要求保留 $L$ 張時，拒絕 $K>N-2-L$ 的配置。保守全局上限為 $B_{max}=T(N-2-L+1)-1$，例如 10 人、L=2 時上限 41。T=2 時，[5,1,0] 與 [2,2,2] 雖同為總額 6，前者只支援一張、後者支援三張。此例用於容量分析，並非允許零額度。若禁止自我檢舉，要按實際二分圖重算。四、五人局基準總額配合最低一票，不剩重新分配空間。不可行設定在開審前拒絕。新可見圖仍可能是白紙、重複圖或沒有獨立線索。

## Commit and integration | 結算與跨模組

Normal settlement applies the vote/guess components and author penalty, then report and elimination transfers, then replaces the committed board, ledger, evidence, role history and round progress together. Elimination eligibility is frozen across all transfers, historical amounts are retained separately, and players below the roster minimum are reported after accounting. Reference-void profiles compare author consequences alone, capped per-match reporting points with no elimination transfer, full redistribution, and reputation-only. In all four, no normal points or completed round accrue. A disconnect returns the pre-attempt committed state with the attempt closed. A caller must compare the current snapshot, serialize review, normal and disconnect events, and install exactly one return value. The pure model cannot arbitrate two callers using the same stale snapshot.

正常結算依序計算投票／猜詞、作者處罰、檢舉獎勵及淘汰轉移，再一起替換正式分數、帳本、信譽、角色歷史與回合進度。淘汰資格在所有轉移前凍結，歷史分另外保存，帳務完成後才回報剩餘人數是否不足。參考圖作廢比較保留作者處罰、跨局封頂的檢舉獎勵且不轉移淘汰分、完整重分及僅信譽；四種皆不發一般勝負分或增加有效回合。斷線保留提交前快照並關閉當局。呼叫端須比對現況，依事件順序處理且只安裝一次回傳值。純模型無法判定同時使用同一舊快照的兩個呼叫哪個先提交。

Core A owns authenticated sender, event order and one-time commit. UI must validate control labels, private quota, interaction timing and display legibility. Streaming and Core A would need a shared versioned batch and acknowledgement contract before connecting a client. ADR 0008, common types and protocol remain pending team decisions. Start with M1 and fixed quotas, optionally trial suspicion with no visible reputation or rewards, and calibrate normal points before adding a score economy.

Core A 負責傳送者身分、事件時序與單次提交。UI 須驗證控制方式、私有額度、操作時間與可讀性。接入客戶端前，Streaming 與 Core A 需一起確認含版本的批次與回執契約。ADR 0008、共用型別及協定均等團隊決議。建議用 M1 與固定額度作試玩基線，再試不公開信譽、不發獎勵的懷疑選項，先校準一般遊戲分數再談獎勵經濟。
