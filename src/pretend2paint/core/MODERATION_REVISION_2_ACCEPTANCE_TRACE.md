# Revision 2 acceptance | 第二版驗收追溯

All new behavior is available only through the Revision 2 research package. Evidence applies to exact repository commits and the completed local model, with the synthetic study and human evaluation tracked independently. The [Revision 1 rationale](MODERATION_DESIGN_RATIONALE.md) and `ACCEPTANCE_TRACE_V53.md` retain their historical roles. The following extends them for research.

本次行為僅由 Revision 2 研究套件提供。證據對應實際提交和已執行純模型，合成研究、真人驗收另有狀態。[第一版理由](MODERATION_DESIGN_RATIONALE.md) 和 `ACCEPTANCE_TRACE_V53.md` 保留原有歷史驗收，以下加上研究增量。

| Requirement 需求 | Evidence 證據 | Status 狀態 |
|---|---|---|
| 4–10 people, anonymity, authorized Review, batching, independent locks, duplicate and stale events. ／ 4～10 人、匿名、資格、批次、獨立鎖、重複或過期事件。 | Revision 1 cases plus `test_editable_batch_refunds_reports_and_enforces_identity_and_cutoff` and `test_unlimited_suspicion_never_changes_findings_or_gallery`. ／ 沿用第一版，新增操作回歸。 | PASS, pure model ／ 純模型 |
| Suspicion/report exclusivity, all marks do not hide drawings, no reference metadata, refunds before lock. ／ 互斥、全標不遮、無參考資訊及返還。 | Same batch and gallery tests, all roster sizes. ／ 同批次與畫廊測試。 | PASS |
| Evidence, raw/prior/weighted/window/leave-one-out, no activity, disputed reports. ／ 信譽、原始及加權估計、歷史、留一、沒操作及爭議。 | `test_support_weight_prior_leave_one_out_and_history_window` and `test_retention_and_neutral_evidence`. Synthetic seed sweeps weights .1/.25/.5. ／ 全權重與觀察政策。 | PASS |
| Exact quota feasibility, equal-rank tie fairness, minimum and maximum, capacity beyond global totals. ／ 額度可行、同分公平、上下限和精確容量。 | `test_capacity_matches_independent_ballot_enumeration`, `test_quota_capacity_bounds_and_recovery`, equal-rank test. ／ 獨立窮舉及固定種子。 | PASS |
| R0–R6, E0–E5, integer remainder, self exclusion, zero recipients, simultaneous exits, spending conservation. ／ 獎勵、整數餘數、自我排除、零受益人、多淘汰與守恆。 | `test_integer_economy_conservation_multiple_eliminations`, `test_remainders_and_kingmaker_transfer`, active minimum test. ／ 每組模式及反例。 | PASS |
| Normal votes, tied ballots, abstention, valid-only and eligible denominators. ／ 正常、平票、棄票及兩種分母。 | `test_scoring_all_legal_nonself_ballots_and_guesses`, exhaustive four-person ballots and Revision 1/legacy multi-roster cases. ／ 四人票型窮舉與既有多名單測試。 | PASS |
| Atomic normal/reference/disconnect, replay and match-wide void cap. ／ 原子提交、作廢、斷線、重播與跨局上限。 | `test_atomic_candidate_void_transitions_and_disconnection`, `test_two_eliminations_keep_history_but_transfer_from_available_board`. ／ 候選結算。 | PASS in pure snapshot transitions ／ 純快照 |
| M0/M1/M2, B1/B2, public imports, Streaming DTO, Demo path. ／ 第一版、公開匯入、Streaming 與 Demo。 | Full existing suite, including six real loopback player scenarios at 4, 7 and 10 players. ／ 包含六組 TCP 本機整合。 | PASS local and GitHub job subject to exact-head result ／ 本機及精確提交 CI |
| Agent objectives and cohort comparisons. ／ 代理人策略及玩家群組比較。 | Responsive action regression and seeded CSV reproduction with assumptions in [experiments](MODERATION_REVISION_2_EXPERIMENTS.md). ／ 可重現種子研究。 | PASS synthetic ／ 合成 |
| Moderation policy approval, two-device clients, UI layout, batch wire contract and human comprehension. ／ 核准、跨裝置、版面、協定與人類理解。 | [Paper playtest](GAMEPLAY_AND_MODERATION_EXPLAINED.md) and team protocol decision required. ／ 需紙上試玩、組內決策及接線。 | NOT TESTED |
| Guaranteed detection of hidden coordination, host modifications and real text truth from report counts. ／ 保證辨識私下串通、被改房主程式及文字真值。 | Threshold and adversarial counterexamples. ／ 門檻及反例。 | UNSUPPORTED |

A/B's 05-* stories gain editable flags, quota and private-view evidence. 06-* and 11-* gain one-time settlement and cancellation cases. 07-* to 09-* gain alternate score components and unchanged official outcomes. The roster redistribution tests cover the critical ordering if two removals would leave fewer than four players. No UI, P2P protocol, Runtime or published rule change is part of the proof.

05-* 增補可編輯標記、額度和私有畫面證據。06-* 與 11-* 增補單次結算和取消。07-* 至 09-* 增補候選計分分項且保留既有投票結果。淘汰轉移測試涵蓋帳務結算後才檢查是否不足四人的關鍵順序。UI、P2P 協定、Runtime 與已發布規則變更皆不在此證明範圍。
