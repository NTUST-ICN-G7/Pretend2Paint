# Moderation Revision 1 | 審查制度修訂 1

**Post-Demo research candidate.** The December 2 Demo has a separate, simplified settlement path. This branch adds an opt-in server-side model based on Draft PR #29. The group still needs to confirm whether moderation is deferred only for the Demo or omitted from the semester submission. ADR 0008 still says Proposed at the verified baseline. [Draft #29](https://github.com/NTUST-ICN-G7/Pretend2Paint/pull/29) · [Demo #38 and scope question](https://github.com/NTUST-ICN-G7/Pretend2Paint/pull/38#issuecomment-7264867743)

**Demo 後研究候選。** 12 月 2 日 Demo 另有簡化結算路徑。本分支以草稿 PR #29 為基礎，新增需主動選用的房主端模型。審查功能是僅在 Demo 暫緩，還是期末正式交付也省略，仍待團隊確認。核對基準的 ADR 0008 狀態仍為 Proposed。

## History and scope | 歷史與適用範圍

The original two-layer design separated preliminary marks from formal reports. According to the Core B design history, uncapped marks could remove every drawing from the spy's guess gallery. That was a deliberate reason to replace the two layers with limited formal reports and a shared support threshold. The v5.1 A/B agreement added a frozen plan and a settlement point. The pinned v5.4.1 design specifies the chronological M0 failure streak and all-drawing anonymous review. The later improvement proposal separates evidentiary support from reviewer discipline and compares single-item and paired review. [A/B agreement](https://github.com/NTUST-ICN-G7/Pretend2Paint/issues/11#issuecomment-7168048387) · [Prior rules](https://github.com/NTUST-ICN-G7/Pretend2Paint/blob/14764cdc6e24970c13d08807fe69ecae5656b53c/docs/game-rules.md) · [Prior DESIGN](https://github.com/NTUST-ICN-G7/Pretend2Paint/blob/14764cdc6e24970c13d08807fe69ecae5656b53c/src/pretend2paint/core/DESIGN.md) · [Improvement proposal](https://github.com/NTUST-ICN-G7/Pretend2Paint/pull/38#issuecomment-7266165695)

原雙層設計區分初步標記與正式檢舉。依 Core B 提供的設計歷史，不限額的標記可能讓間諜在猜詞畫廊一張圖也看不到，因此有意改為有額度的正式檢舉和共用成立門檻。v5.1 A/B 共識加入固定審查計畫與結算提交點。固定版本的 v5.4.1 設計定義了按順序累計的 M0 失敗紀錄及全畫作匿名審查。後續提案分開評估支持度與檢舉者處分，並比較逐張和雙張審查。

Our goals are to keep honest play practical, limit what a single participant or small coalition can achieve, preserve enough potential information for the spy, and retain predictable settlement behavior. A single participant can strategically spend a quota without coordinating. A private coalition can synchronize on the same thumbnail even if the reference label is hidden. A threshold coalition can establish a false finding. External answer sharing, modified clients or a compromised host, and independent classification of recognizable text are outside the guarantees of this rule set. Reports and threshold decisions provide observations about player behavior. A finding does not establish the actual presence of text or the intent of a reviewer.

目標是減輕正常玩家的負擔、限制個人與少數串通能造成的影響、保留間諜可能取得的資訊，並維持可預期的結算。單一玩家可以獨立地策略分配額度。私下串通者仍可藉縮圖對齊共同目標，即使清白畫標記未公開。票數達門檻的串通者可以使誤判成立。外部交換答案、修改客戶端、控制房主及獨立判斷是否有可辨認文字，都超出這套規則能提供的保證。表決只能觀察玩家行為，無法確定文字是否真的存在或檢舉動機。

## Capacity and counterexamples | 容量與反例

Let \(E=N-1\) be the civilian electorate, \(Q=\lceil(N-3)/2\rceil\) its per-person cap, and \(T=\lceil2E/3\rceil\) distinct positive reports for a confirmed drawing. With equal active quotas, \(K\le\lfloor EQ/T\rfloor\) drawings can be confirmed. For unequal caps \(q_i\) with suspended players counted as zero, confirming \(k\) chosen drawings requires \(\sum_i\min(q_i,k)\ge kT\). This is also sufficient in the unrestricted reviewer–drawing graph (self-report is permitted). The subset constraints for all \(j\le k\) follow because \(\min(q_i,j)/j\) is nonincreasing in \(j\); use unit-capacity reviewer-to-drawing edges and a maximum-flow allocation. The test independently enumerates capped ballots for all three-reviewer, three-target quota vectors. At least \(T\) positive quotas are needed for one target. After suspending \(S\le E-T\) reviewers this remains theoretically possible, but if exactly \(T\) remain, one missed report is decisive. Keeping one target reachable does not preserve multi-target capacity or honest-only reachability.

令 \(E=N-1\) 為一般玩家數，個人全局額度為 \(Q=\lceil(N-3)/2\rceil\)，每張圖需 \(T=\lceil2E/3\rceil\) 名不同玩家檢舉才成立。額度相同且全員可檢舉時，成立圖數 \(K\le\lfloor EQ/T\rfloor\)。各玩家額度不同時，將停權者額度視為零，要讓指定 \(k\) 張圖成立，須 \(\sum_i\min(q_i,k)\ge kT\)。因每位合格玩家可檢舉任意圖（包括自己的），這也是充分條件。對任意 \(j\le k\)，\(\min(q_i,j)/j\) 隨 \(j\) 單調不增，所以所有子集合容量條件都成立。可用每條檢舉者到畫作邊容量為 1 的最大流配置。測試另窮舉三名審查者、三張圖的全部額度向量。單張圖成立至少需 \(T\) 份正額度，停權上限為 \(E-T\)，但若剛好只剩 \(T\) 人，任何一人漏檢即無法成立。能讓單張圖成立，並不保證多張圖或只靠誠實玩家也能達標。

| Players 人數 | \(Q\) | \(T\) | \(E-T\) | Max confirmed 最多成立 | Min newly visible labels 最少新增可見圖 | B1 seconds 秒 | B2 seconds 秒 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 4 | 1 | 2 | 1 | 1 | 1 | 20 | 14–16 |
| 5 | 1 | 3 | 1 | 1 | 2 | 25 | 19–21 |
| 6 | 2 | 4 | 1 | 2 | 2 | 30 | 21–24 |
| 7 | 2 | 4 | 2 | 3 | 2 | 35 | 26–29 |
| 8 | 3 | 5 | 2 | 4 | 2 | 40 | 28–32 |
| 9 | 3 | 6 | 2 | 4 | 3 | 45 | 33–37 |
| 10 | 4 | 6 | 3 | 6 | 2 | 50 | 35–40 |

When guessing actually occurs and the reference survived, the spy can see \(N-K\) existing labels in the worst case. At least \(N-2-K\) are newly visible after excluding the known reference and the spy's own drawing. A visible blank, duplicate picture, or ambiguous picture may add zero useful clues. A reference void gives no guessing phase. Two colluding civilians can independently report the same clean targets, leaving no singleton for those reports. Four players give \(T=2\), so two coordinated reports can prove a false finding under the game rule. At larger rosters the pair needs extra votes, which may come from honest ambiguity rather than coordination. A single player can never meet \(T\) alone, but can move a target from \(T-1\) to \(T\). With four players and one blocked reviewer, two true violations cannot both reach threshold because each of the two remaining reviewers has only one report. This illustrates the distinction between threshold and aggregate capacity.

在確實進入猜詞且參考圖未被判違規時，最壞仍可看見 \(N-K\) 張現有圖。排除已看過的參考圖及自己的畫作，最少有 \(N-2-K\) 張新圖。白紙、重複或模糊畫作可能提供零條有效線索。參考圖作廢時沒有猜詞階段。兩名一般玩家合作檢舉同一張清白畫，可避開這些檢舉的單人紀錄。四人局 \(T=2\)，雙人即可使誤判成立。人數更多時仍須額外票，來源可能只是一般玩家對邊界案例的誤判。單一玩家無法自行達標，卻能把 \(T-1\) 票推到 \(T\)。四人局若停權一名審查者，剩兩人皆只有一票，因而不可能讓兩張真違規畫都達標。單張門檻可達與總容量是不同條件。

## Policies | 檢舉者政策

| Policy 政策 | Candidate transition 候選轉移 | Risk and counterexample 風險與反例 |
|---|---|---|
| M0 original 原制度 | Chronological failed reports increment the streak. At 3 apply −3, at 4 apply −6 and schedule one suspension, then reset. Success resets immediately in review order. ／ 依審查順序累計未成立票，第三次 −3，第四次再 −6 並排隊停權一次、歸零。成功立即清零。 | An honest true positive can be below threshold. At streak 2, one singleton before a success costs −3, while the reverse order costs 0 using identical votes. ／ 真違規也可能未達門檻。起始紀錄 2，同樣選票先遇單人再成功扣 −3，反過來扣 0。 |
| M1 quota only 僅用額度 | Keep the author rule and current reporting limit. Apply no reporter sanctions or suspensions. ／ 作者規則與額度仍相同，檢舉者沒有處罰或停權。 | Repeated low-support reports remain possible, but individual reports still consume finite quota. Lowest reviewer burden of the three in the model. ／ 可反覆提交低支持度檢舉，但每次仍會消耗額度。模型中給檢舉者的負擔最小。 |
| M2 low support 低支持度 | No reports or disputed reports alone keep the prior record. One or more singletons add at most one per committed attempt. Any successful report in that attempt resets the counter. Optional suspension duration and trigger are explicit research settings. No reporter score deduction. ／ 無檢舉或只有爭議票不新增紀錄；同局多個單人票最多累計一次；當局有任何成功票即清零。停權觸發次數與期限可調，本候選不扣檢舉者分。 | Two players can evade it with matching reports. A sincere reviewer seeing text that others missed can still accumulate singletons. A coordinated true success also clears prior low support. ／ 兩人同報即可避開。一位誠實玩家發現其他人漏看的文字也能累積。串通者成功一次亦可清掉原紀錄。 |

The same historical author sanctions are held constant for comparison (first confirmed violation applies the configured −15 by default, second removes after settlement). These sanctions can still punish false findings under all policies. M2 records observations by default. The simulated restriction uses two distinct committed attempts, one eligible civilian-review opportunity of suspension, a reset when queued, and deferral when the threshold would be unreachable. No report and disputed-only attempts preserve the counter. Normal and reference-void commits can advance it, while disconnect voids drop pending changes. Keep policy fixed per match because M0 and M2 reuse the same internal integer field for different quantities. No migration plan is proposed. An experimental reduction to a positive quota would keep more distinct voters but still reduce total capacity and needs separate evaluation. If post-Demo testing proceeds, M1 gives the clean first baseline and M2 can observe support without enforcing suspensions until false-positive and chilling effects are measured.

為了可比較，三種候選固定使用歷史作者處罰（第一次成立預設依配置扣 −15，第二次於結算後移出）。所以三種政策都可能把誤判轉成作者處罰。M2 預設只觀察。啟用限制的模擬參數是兩次不同的已提交局、停權一次具一般玩家資格的審查機會、加入停權排隊即清零，若門檻無法達成則延期。沒有檢舉或只有爭議的局保留紀錄。正常結算及參考圖作廢可推進紀錄，斷線作廢會捨棄 pending 變動。因 M0 與 M2 重用同一內部整數欄位存放不同意義，單場固定政策，不提出移轉方案。調低但保持正額度可保留較多不同選民，仍會降低總容量，需另比較。若 Demo 後要試玩，可先採 M1 作比較基準，M2 先只觀察，等待誤判率與寒蟬效應的資料再討論停權。

## Batches and integration | 批次與整合契約

Both schedules use one injected random permutation per attempt, independent of the reference. B1 gives each drawing 5 seconds. B2 gives a pair 7 or 8 seconds, with 5 seconds if the last batch is a singleton. Each target can be reported independently, consuming the same global quota. Eligibility and the deadline are enforced on the trusted host's monotonic clock. An event at the deadline is late. The host locks each step once and opens the next batch with its own full duration, including when timer processing is late. The displayed time in the table excludes timer delay and rendering. B2 can shorten the whole phase but reduces per-image inspection time if players look sequentially, and may introduce left/right or contrast effects. B1 is easier to read at a glance but early draws can exhaust the quota. Rank-first is an experimental comparison to estimate this bias, not a rule change. Deferring choices would require a separate study because it changes timing and exposure.

兩種節奏皆在每局用可注入的隨機數產生一次排列，與參考圖獨立。B1 每張 5 秒；B2 每組兩張 7 或 8 秒，奇數張最後單張 5 秒。兩張各自可檢舉，都扣同一個全局額度。權限和截止由房主單調時鐘判定，正好抵達截止時刻也算逾期。每步鎖一次。即使計時事件處理延遲，下一組仍從實際切換時起取得完整時間。表中未計入事件延遲及畫面渲染。B2 縮短整體審查，但若玩家逐張觀看，單張有效檢視時間可能更短，也可能有左右位置或對比偏差。B1 較易單張辨讀，但早出場的圖可能用盡額度。依信心排序只是估計這類偏差的實驗比較。若讓玩家延後選擇，會改變時序與曝光，應另做研究。

Core A should bind an authenticated sender, match, attempt, phase and batch step to every event. Use referee timestamps and a single state assignment before publication. Keep original score, progress, spy history and moderation ledger together. After the last lock, compute one pending result; a reference match takes the reference-void branch, other flagged drawings remain in the civilian vote gallery but are absent from the guess gallery. A normal or reference-void commit persists the resolved records exactly once. If disconnect wins first, preserve the last committed board and ledger. The pure model validates a passed-in open snapshot. Core A has to install it on a serial event loop and must not reuse the earlier open snapshot as current. The previous wording “immediately void” should be clarified as after the final lock when batch review is chosen. Publishing identifiable sanctions after reference void can indirectly identify the reference author; keep that boundary explicit in team review.

Core A 應為每個事件綁定經驗證的傳送者、場次、局、階段及批次步驟。用房主時間判定，在發布前一次安裝分數、進度、間諜歷史與審查帳本。最後一組鎖定後才計算一次 pending 結果；參考圖成立時走參考圖作廢，其餘成立圖留在一般玩家投票畫廊，從間諜猜詞畫廊移除。正常或參考圖作廢的結果只提交一次。若斷線事件先提交，保留上一版已提交分數與帳本。純模型驗證傳入的開局快照，由 Core A 在單一事件迴圈安裝新快照，不能再用舊快照處理後續事件。若採用批次審查，原文「立刻作廢」應釐清為最後一組鎖定後。參考圖作廢後若公開可辨識身分的處分資訊，可能間接透露參考圖作者，須由團隊確認邊界。

UI needs independent per-tile controls, remaining quota for the viewer only, a shared countdown per group, locked state, and a layout readability comparison on the intended display. Suspended civilians can see the anonymous review with zero controls, while the spy receives no review view. No author, reference tag, other person's quota, other person's reports or live tally appears in review metadata. Core A should supply anonymous drawings alongside the view. Streaming's existing single-item REVIEW_ITEM has no paired-batch contract. If the group adopts B2, agree on versioning, batch identity, per-tile labels, size limits, and acknowledgements or idempotent rejection in one cross-module migration. The local deadline uses the server clock; publish display timing without treating peer clocks as authoritative. Package changes in this branch are restricted to Core B research and test code. The public scoring and wire interfaces were exercised through the existing suites.

UI 需提供每張圖獨立的檢舉控制、僅本人可見的額度、每組共用倒數、鎖定狀態，並在實際顯示裝置比較版面可讀性。停權的一般玩家可看匿名審查，但不能檢舉；間諜不收到審查畫面。審查資料不含作者、參考標記、他人額度、他人檢舉或即時票數。匿名畫作由 Core A 隨畫面資料提供。目前 Streaming 的單圖 REVIEW_ITEM 未定義雙張批次契約。若採 B2，需由相關模組一起定義版本、批次身分、每圖編號、大小上限及確認或冪等拒絕機制。房主時鐘上的截止時間由房主判定，UI 只負責顯示。本分支只在 Core B 研究與測試範圍變動，既有測試仍會走公開計分及封包介面。

## Evidence | 驗證證據

Run the independent mathematical and simulation model via `uv run python tests/core/test_moderation_revision.py`. The reference uses set intersections rather than the production tally and a separate per-reporter recurrence. The seeded comparison exercises all seven roster sizes, both batch sizes and all three policies against the candidate, with independent enumeration of bounded allocations and specific expiry, duplicate, eligibility, visibility and settlement replays. The full baseline plus revision passed **787 tests and 170 subtests** locally, including existing public import, scoring, Demo settlement and Streaming tests, plus Ruff lint/format, import layers and agent-workspace checks.

用 `uv run python tests/core/test_moderation_revision.py` 重現獨立數學與模擬模型。參考實作使用集合交集計票，並獨立推導每名檢舉者的紀錄轉移。固定種子的測試遍歷七種人數、兩種批次、三種政策，另窮舉有額度的投票分配，驗證截止、重複、資格、可見性及重播。完整本機回歸 **787 項測試、170 項子測試通過**，包括既有公開匯入、計分、Demo 結算及 Streaming，另通過 Ruff lint／format、分層與 agent workspace 檢查。

The single-attempt synthetic model uses seed 20261130, 300 attempts per roster size and scenario, 85% independent detection of truly labeled violations and 8% false suspicion per reviewer/drawing. Truth is assigned before reporting. Each clean civilian drawing is independently useful with 60% probability; the spy already knows its own drawing and the reference. “New useful” is the expected number of useful new drawings conditional on no reference void, assuming a guess would be requested. It is a proxy for information, not guessing accuracy. Reporters consume quota in presentation order (first) or under an optimistic ranking that knows which suspects are true (ranked). The timing alternatives have no assumed behavioral speed or comprehension effect.

單局模型使用種子 20261130，每種人數及情境 300 局。每位檢舉者對每張真違規畫獨立有 85% 檢出率，對非違規畫有 8% 誤疑率。真值在檢舉前設定，每張合法的一般玩家畫作獨立有 60% 機率提供新線索，間諜已看過參考圖及自己的畫。表中的「新增有用圖」以未因參考圖作廢為條件，假設該局需要猜詞。它只近似資訊量，並未模擬實際猜詞正確率。檢舉依顯示順序使用額度（first），或模擬能辨識真實違規排序的樂觀上界情境（ranked）。模型沒有假設 7、8 或 5 秒會如何影響判讀速度或正確率。

| Scenario 情境 (first) | True positive 檢出 % | False positive 誤判 % | Reference void 作廢 % | New useful 新增有用圖 | Zero new 新增 0 圖 % |
|---|---:|---:|---:|---:|---:|
| Clean 無真違規 | N/A | 0.12 | 0.24 | 2.95 | 3.53 |
| One true 一張真違規 | 86.24 | 0.05 | 13.10 | 2.56 | 8.49 |
| One malicious 一人惡意盲選 | N/A | 0.32 | 0.52 | 2.96 | 3.59 |
| Two blind 兩人串通盲選 | N/A | 2.36 | 4.29 | 2.97 | 4.83 |
| Threshold oracle 門檻人數串通且已知參考圖 | N/A | 14.29 | 100.00 | N/A | N/A |
| Three true 三張真違規 | 60.24 | 0.00 | 24.57 | 1.65 | 22.60 |

Under ranked allocation, one-violation detection changes from 86.24% to 91.86%, but three-violation detection changes from 60.24% to 59.63%. When more true targets compete than a quota can cover, ranking need not concentrate enough votes on the same targets. The threshold-oracle case deliberately grants knowledge the review interface withholds. It tests the limit under side information and coordinated behavior.

改用 ranked 時，一張違規的檢出率由 86.24% 升到 91.86%，三張違規則從 60.24% 略降至 59.63%。真違規目標超過額度時，依個人信心分配未必能集中足夠票在相同畫上。門檻串通壓力案例刻意給予正常審查畫面不提供的參考圖身分，用來測試額外資訊和串通一起發生時的上限。

The separate eight-attempt simulation pairs identical inputs across policies (integer seed 20261131; 8,400 committed attempts per cell), with one true violation, 80% detection and 10% false suspicion, and zero, one or two reporters replacing all their choices with a single blind target. It holds the spy and roster fixed and omits disconnects and author removals to isolate reviewer restrictions. Suspensions are applied only when \(T\) active voters remain. These assumptions are illustrative and provide no estimate of real player behavior.

獨立的八局模擬讓各政策使用相同輸入（整數種子 20261131，每格 8,400 次提交），每局一張真違規，檢出 80%、誤疑 10%，由零、一或兩人以一張盲選目標取代原本的檢舉。固定間諜和名單，省略斷線與作者移出，以隔離檢舉者停權的效果；停權後仍保留至少 \(T\) 名合格玩家。這些是研究假設，不能用來估計實際玩家的行為。

| Policy 政策 | Blind coalition 盲選串通人數 | Detection 檢出 % | False positive 誤判 % | Reference void 作廢 % | Reviewer points 檢舉者扣分 | Served suspensions 執行停權 |
|---|---:|---:|---:|---:|---:|---:|
| M0 | 0 | 73.86 | 0.12 | 11.07 | −23,697 | 1,509 |
| M0 | 1 | 50.74 | 0.25 | 7.92 | −48,333 | 3,479 |
| M0 | 2 | 24.17 | 2.09 | 6.57 | −69,486 | 5,356 |
| M1 | 0 | 77.54 | 0.12 | 11.52 | 0 | 0 |
| M1 | 1 | 60.54 | 0.26 | 8.99 | 0 | 0 |
| M1 | 2 | 33.67 | 2.18 | 7.63 | 0 | 0 |
| M2 | 0 | 75.58 | 0.11 | 11.19 | 0 | 654 |
| M2 | 1 | 55.99 | 0.20 | 8.19 | 0 | 2,326 |
| M2 | 2 | 30.12 | 2.14 | 7.18 | 0 | 1,927 |

M2 served 654 suspensions with zero strategic reporters in this model. Two-person behavior also triggered fewer M2 suspensions than one-person behavior despite more misclassification. Lower reference-void rates can be caused by missing real violations. A real playtest should pre-label examples with independent adjudication for text legibility, balance presentation position and order, and separately record elapsed time, false positives, false negatives, useful new clues, actual guess success and perceived fairness. Actual playtest, multi-device Runtime, B2 rendering, batch timing and new packet acceptance remain **NOT TESTED**.

模型沒有策略性檢舉者時，M2 仍執行了 654 次停權。兩人行動時雖有更多誤判，M2 停權卻比一人時少。參考圖作廢率低也可能只是漏判真違規。實際試玩應事先獨立標註文字可讀性案例、平衡出現位置與順序，分別記錄耗時、誤判、漏判、有效新增線索、實際猜詞成功率與公平感。真人試玩、跨裝置 Runtime、雙張 UI、實際計時與新封包接收皆為 **NOT TESTED**。

## Acceptance and decisions | 驗收追溯與待定事項

| Existing stories 既有情境 | Incremental evidence 增量證據 | Remaining 尚待 |
|---|---|---|
| 05-01, 05-03, 05-06–08, 05-10, 05-12–13, 05-16, 05-18, 05-20 | `test_review_matches_reference_across_rosters`, `test_batch_has_one_deadline_for_two_independent_targets_and_global_quota`, capacity enumeration ／ 全人數、全圖審查、私密 view、截止、額度及資格 | Core A dispatch, runtime timing, Streaming/UI acceptance are NOT TESTED ／ 正式接線、計時與 UI/封包未測 |
| 05-11, 05-14–15, 05-19 | M0 baseline, M2 cross-attempt and deterministic presentation-order comparison ／ 原制、跨局紀錄及順序反例 | Penalty parameters and post-Demo scope pending approval ／ 參數與交付範圍待定 |
| 05-17, 06-01–06, 11-02/03/12/14 | `test_atomic_commit_normal_reference_void_disconnect_and_replay` ／ 純模型的作廢、競爭、封存及重播 | Host event ordering, player removal/rejoin, wire privacy, UI still NOT TESTED ／ 房主事件、移除／重連、封包公開範圍與 UI 未測 |
| 07-01 and guess visibility cases ／ 投票和猜詞可見性 | `test_review_matches_reference_across_rosters`, `test_strategy_counterexamples_and_visibility_are_not_truth` ／ 清白標記、匿名投票畫廊、過濾間諜畫廊 | Client rendering and real clue usefulness are NOT TESTED ／ 客戶端與線索真實效用未測 |

If the team restores post-Demo moderation, the leader should decide the eligible delivery scope, author sanctions, adjudication examples, and whether M2 should remain observational. Core A should confirm the final-batch decision and commit ordering. UI and Streaming should evaluate B2 usability and the wire contract together. B2 is viable as a pure model, while ranking players, declaring author misconduct, or publishing live support still depend on the agreed rules and delivery boundary.

若團隊決定在 Demo 後恢復審查，組長需確認交付範圍、作者處罰、判讀範例及 M2 是否保持觀察模式。Core A 需確認最後一組判定與提交時序。UI 與 Streaming 應共同評估 B2 的可用性與封包契約。雙張模式已能在純模型運作，但實際排名、作者違規判定效力與任何支持度資料的公開範圍仍依團隊決議。
