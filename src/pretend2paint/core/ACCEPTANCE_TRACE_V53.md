# User Stories v0.2 acceptance trace

151 IDs from [USER_STORIES.md](USER_STORIES.md). Each row links to its source case.
`PASS (candidate)` denotes successful isolated mechanics on the v5.3 Draft PR; all
v5.3 policy remains pending team-leader approval. `PASS (#23)` is evidence from Core A's
isolated CI ([46154058226](https://github.com/NTUST-ICN-G7/Pretend2Paint/actions/runs/46154058226)
at `13d44f236b21e99eed1329b5140ad1b219bbdb03`).
`PASS (existing)` and candidate rows use the Draft PR's CI at the commit containing
this document. `PARTIAL` identifies the scope tested. `NOT TESTED` means there is no
verified matching test in this audit. A passing rules test says nothing about UI or LAN.

| Status | IDs |
| --- | ---: |
| NOT TESTED | 54 |
| PARTIAL (#23) | 6 |
| PARTIAL (candidate) | 32 |
| PARTIAL (existing) | 8 |
| PASS (#23) | 10 |
| PASS (candidate) | 32 |
| PASS (existing) | 9 |

## US-01 — Lobby / 大廳與開始

| ID | Owner | Evidence | Test node ID or gap |
| --- | --- | --- | --- |
| [01-01](USER_STORIES.md#L22) | A | PASS (#23) | `tests/core/flow/test_server_lobby.py::test_01_01_join_adds_player_and_syncs_list` |
| [01-02](USER_STORIES.md#L23) | A | PASS (#23) | `tests/core/flow/test_server_lobby.py::test_01_02_duplicate_nickname_gets_number_and_keeps_ids` |
| [01-03](USER_STORIES.md#L24) | A+B | PASS (#23) | `tests/core/flow/test_server_lobby.py::test_01_03_01_09_owner_starts_with_4_to_10_players` |
| [01-04](USER_STORIES.md#L25) | A+B | PASS (#23) | `tests/core/flow/test_server_lobby.py::test_01_04_three_players_cannot_start` |
| [01-05](USER_STORIES.md#L26) | A | PASS (#23) | `tests/core/flow/test_server_lobby.py::test_01_05_eleventh_player_rejected` |
| [01-06](USER_STORIES.md#L27) | A | PARTIAL (#23) | `tests/core/flow/test_server_lobby.py::test_01_06_non_owner_cannot_start` Start/config authorization has tests; NEXT_ROUND remains pending. |
| [01-07](USER_STORIES.md#L28) | A+B | PASS (#23) | `tests/core/flow/test_server_lobby.py::test_01_07_bad_config_rejected_and_unchanged` |
| [01-08](USER_STORIES.md#L29) | A | PASS (#23) | `tests/core/flow/test_server_lobby.py::test_01_08_join_after_start_rejected` |
| [01-09](USER_STORIES.md#L30) | A+B | PARTIAL (#23) | `tests/core/flow/test_server_lobby.py::test_01_03_01_09_owner_starts_with_4_to_10_players` Start at 10 passes; role delivery remains pending. |

## US-02 — Deal / 發題與角色

| ID | Owner | Evidence | Test node ID or gap |
| --- | --- | --- | --- |
| [02-01](USER_STORIES.md#L42) | B | PARTIAL (existing) | `tests/core/test_part_b_foundation_invariants.py::test_deal_views_are_role_specific_and_noninterfering` Single spy in local role/deal logic; DEAL integration pending. |
| [02-02](USER_STORIES.md#L43) | A+B | NOT TESTED | No matching verified test. |
| [02-03](USER_STORIES.md#L44) | A+B | PARTIAL (existing) | `tests/core/test_part_b_foundation_invariants.py::test_deal_views_are_role_specific_and_noninterfering` Private per-role data only; unicast delivery pending. |
| [02-04](USER_STORIES.md#L45) | A+B | PARTIAL (existing) | `tests/core/test_part_b_foundation_invariants.py::test_deal_views_are_role_specific_and_noninterfering` Private per-role data only; unicast delivery pending. |
| [02-05](USER_STORIES.md#L46) | B | PARTIAL (existing) | `tests/core/test_part_b_v120.py::test_weights_disfavor_frequent_spy_but_never_remove_them` Weighted legacy candidate; v5.3 runtime selection pending. |
| [02-06](USER_STORIES.md#L47) | B | PASS (existing) | `tests/core/test_part_b_words.py::test_no_repeats_until_exhaustion_then_reset` |
| [02-07](USER_STORIES.md#L48) | B | PASS (existing) | `tests/core/test_part_b_words.py::test_draw_avoids_repeat_across_cycles` |
| [02-08](USER_STORIES.md#L49) | A+B | NOT TESTED | No matching verified test. |
| [02-09](USER_STORIES.md#L50) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_settlement_model_and_replayed_events` |

## US-03 — Drawing / 一般玩家作畫

| ID | Owner | Evidence | Test node ID or gap |
| --- | --- | --- | --- |
| [03-01](USER_STORIES.md#L62) | A | NOT TESTED | No matching verified test. |
| [03-02](USER_STORIES.md#L63) | A | NOT TESTED | No matching verified test. |
| [03-03](USER_STORIES.md#L64) | A+UI | NOT TESTED | No matching verified test. |
| [03-04](USER_STORIES.md#L65) | A | NOT TESTED | No matching verified test. |
| [03-05](USER_STORIES.md#L66) | A | NOT TESTED | No matching verified test. |
| [03-06](USER_STORIES.md#L67) | B | PARTIAL (existing) | `tests/core/test_part_b_updated_rules.py::test_blank_drawings_independent_objects` Blank factory tested; proposed common.BLANK_DRAWING and deadline pending. |
| [03-07](USER_STORIES.md#L68) | A | NOT TESTED | No matching verified test. |
| [03-08](USER_STORIES.md#L69) | A+B | NOT TESTED | No matching verified test. |

## US-04 — Spy action / 間諜行動

| ID | Owner | Evidence | Test node ID or gap |
| --- | --- | --- | --- |
| [04-01](USER_STORIES.md#L81) | B | PARTIAL (existing) | `tests/core/test_part_b_foundation_invariants.py::test_blind_reference_index_matches_private_order` Manual blind pick; candidate auto-pick integration pending. |
| [04-02](USER_STORIES.md#L82) | A | NOT TESTED | No matching verified test. |
| [04-03](USER_STORIES.md#L83) | A | NOT TESTED | No matching verified test. |
| [04-04](USER_STORIES.md#L84) | A | NOT TESTED | No matching verified test. |
| [04-05](USER_STORIES.md#L85) | A | NOT TESTED | No matching verified test. |
| [04-06](USER_STORIES.md#L86) | A+B | NOT TESTED | No matching verified test. |
| [04-07](USER_STORIES.md#L87) | A+B | NOT TESTED | No matching verified test. |

## US-05 — Review / 審查

| ID | Owner | Evidence | Test node ID or gap |
| --- | --- | --- | --- |
| [05-01](USER_STORIES.md#L99) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_plan_limits_and_stable_eligibility` Pure plan/validation and visibility filtering; A and Streaming delivery or timers pending. |
| [05-02](USER_STORIES.md#L100) | A | NOT TESTED | No matching verified test. |
| [05-03](USER_STORIES.md#L101) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_plan_limits_and_stable_eligibility` Pure plan/validation and visibility filtering; A and Streaming delivery or timers pending. |
| [05-04](USER_STORIES.md#L102) | A | NOT TESTED | No matching verified test. |
| [05-05](USER_STORIES.md#L103) | A+B | NOT TESTED | No matching verified test. |
| [05-06](USER_STORIES.md#L104) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_plan_limits_and_stable_eligibility` Pure plan/validation and visibility filtering; A and Streaming delivery or timers pending. |
| [05-07](USER_STORIES.md#L105) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_success_resets_streak_and_rejects_forged_roster_and_quota` B bounds report list; A event validation and quota persistence pending. |
| [05-08](USER_STORIES.md#L106) | A | NOT TESTED | No matching verified test. |
| [05-09](USER_STORIES.md#L107) | A+B | NOT TESTED | No matching verified test. |
| [05-10](USER_STORIES.md#L108) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_plan_limits_and_stable_eligibility` |
| [05-11](USER_STORIES.md#L109) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_failure_delta_uses_rules_and_new_suspension_waits` |
| [05-12](USER_STORIES.md#L110) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_plan_limits_and_stable_eligibility` |
| [05-13](USER_STORIES.md#L111) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_success_resets_streak_and_rejects_forged_roster_and_quota` |
| [05-14](USER_STORIES.md#L112) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_failure_delta_uses_rules_and_new_suspension_waits` |
| [05-15](USER_STORIES.md#L113) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_failure_delta_uses_rules_and_new_suspension_waits` |
| [05-16](USER_STORIES.md#L114) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_plan_limits_and_stable_eligibility` |
| [05-17](USER_STORIES.md#L115) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_settlement_model_and_replayed_events` Snapshot and event order modeled in B; A orchestration, live roster, word history and publication pending. |
| [05-18](USER_STORIES.md#L116) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_plan_limits_and_stable_eligibility` Pure plan/validation and visibility filtering; A and Streaming delivery or timers pending. |
| [05-19](USER_STORIES.md#L117) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_failure_delta_uses_rules_and_new_suspension_waits` |
| [05-20](USER_STORIES.md#L118) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_plan_limits_and_stable_eligibility` |

## US-06 — Void reference / 參考圖作廢

| ID | Owner | Evidence | Test node ID or gap |
| --- | --- | --- | --- |
| [06-01](USER_STORIES.md#L130) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_settlement_model_and_replayed_events` Snapshot and event order modeled in B; A orchestration, live roster, word history and publication pending. |
| [06-02](USER_STORIES.md#L131) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_settlement_model_and_replayed_events` |
| [06-03](USER_STORIES.md#L132) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_settlement_model_and_replayed_events` |
| [06-04](USER_STORIES.md#L133) | A+B | NOT TESTED | No matching verified test. |
| [06-05](USER_STORIES.md#L134) | A+B | NOT TESTED | No matching verified test. |
| [06-06](USER_STORIES.md#L135) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_settlement_model_and_replayed_events` Snapshot and event order modeled in B; A orchestration, live roster, word history and publication pending. |

## US-07 — Voting / 匿名投票

| ID | Owner | Evidence | Test node ID or gap |
| --- | --- | --- | --- |
| [07-01](USER_STORIES.md#L147) | A+B | NOT TESTED | No matching verified test. |
| [07-02](USER_STORIES.md#L148) | A+B | NOT TESTED | No matching verified test. |
| [07-03](USER_STORIES.md#L149) | A+B | NOT TESTED | No matching verified test. |
| [07-04](USER_STORIES.md#L150) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_illegal_ballots_rejected` Invalid ballot rejection; A label decoding, UI feedback and VoteState pending. |
| [07-05](USER_STORIES.md#L151) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_illegal_ballots_rejected` Invalid ballot rejection; A label decoding, UI feedback and VoteState pending. |
| [07-06](USER_STORIES.md#L152) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_illegal_ballots_rejected` Invalid ballot rejection; A label decoding, UI feedback and VoteState pending. |
| [07-07](USER_STORIES.md#L153) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_illegal_ballots_rejected` Invalid ballot rejection; A label decoding, UI feedback and VoteState pending. |
| [07-08](USER_STORIES.md#L154) | A | NOT TESTED | No matching verified test. |
| [07-09](USER_STORIES.md#L155) | A | NOT TESTED | No matching verified test. |
| [07-10](USER_STORIES.md#L156) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_candidate_scoring_against_reference` Missing ballot equals explicit abstention; timer pending. |
| [07-11](USER_STORIES.md#L157) | B | NOT TESTED | No matching verified test. |
| [07-12](USER_STORIES.md#L158) | A | NOT TESTED | No matching verified test. |

## US-08 — Vote resolution & guessing / 結果與猜詞

| ID | Owner | Evidence | Test node ID or gap |
| --- | --- | --- | --- |
| [08-01](USER_STORIES.md#L170) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_candidate_scoring_against_reference` Rule decision and guess requirement; A transitions pending. |
| [08-02](USER_STORIES.md#L171) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_candidate_scoring_against_reference` Rule decision and guess requirement; A transitions pending. |
| [08-03](USER_STORIES.md#L172) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_candidate_scoring_against_reference` Rule decision and guess requirement; A transitions pending. |
| [08-04](USER_STORIES.md#L173) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_candidate_scoring_against_reference` Rule decision and guess requirement; A transitions pending. |
| [08-05](USER_STORIES.md#L174) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_plan_limits_and_stable_eligibility` Pure plan/validation and visibility filtering; A and Streaming delivery or timers pending. |
| [08-06](USER_STORIES.md#L175) | B | PASS (existing) | `tests/core/test_part_b_rules.py::test_is_correct_guess` |
| [08-07](USER_STORIES.md#L176) | B | PASS (existing) | `tests/core/test_part_b_rules.py::test_is_correct_guess` |
| [08-08](USER_STORIES.md#L177) | B | PASS (existing) | `tests/core/test_part_b_rules.py::test_is_correct_guess` |
| [08-09](USER_STORIES.md#L178) | A+B | PARTIAL (existing) | `tests/core/test_part_b_updated_rules.py::test_guess_timeout_or_empty_wrong` None is wrong; timer and A transition pending. |
| [08-10](USER_STORIES.md#L179) | A | NOT TESTED | No matching verified test. |
| [08-11](USER_STORIES.md#L180) | A | NOT TESTED | No matching verified test. |
| [08-12](USER_STORIES.md#L181) | A+B | PARTIAL (existing) | `tests/core/test_part_b_rules.py::test_is_correct_guess` Wrong guess only; subsequent guess rejection pending. |
| [08-13](USER_STORIES.md#L182) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_candidate_scoring_against_reference` Rule decision and guess requirement; A transitions pending. |

## US-09 — Scoring / 計分

| ID | Owner | Evidence | Test node ID or gap |
| --- | --- | --- | --- |
| [09-01](USER_STORIES.md#L194) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_candidate_scoring_against_reference` |
| [09-02](USER_STORIES.md#L195) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_candidate_scoring_against_reference` |
| [09-03](USER_STORIES.md#L196) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_candidate_scoring_against_reference` |
| [09-04](USER_STORIES.md#L197) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_candidate_scoring_against_reference` |
| [09-05](USER_STORIES.md#L198) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_candidate_scoring_against_reference` |
| [09-06](USER_STORIES.md#L199) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_candidate_scoring_against_reference` |
| [09-07](USER_STORIES.md#L200) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_settlement_model_and_replayed_events` |
| [09-08](USER_STORIES.md#L201) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_settlement_model_and_replayed_events` |
| [09-09](USER_STORIES.md#L202) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_candidate_scoring_against_reference` |
| [09-10](USER_STORIES.md#L203) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_failure_delta_uses_rules_and_new_suspension_waits` |
| [09-11](USER_STORIES.md#L204) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_candidate_scoring_against_reference` |

## US-10 — Settlement & reveal / 結算與公開

| ID | Owner | Evidence | Test node ID or gap |
| --- | --- | --- | --- |
| [10-01](USER_STORIES.md#L216) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_settlement_model_and_replayed_events` Snapshot and event order modeled in B; A orchestration, live roster, word history and publication pending. |
| [10-02](USER_STORIES.md#L217) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_settlement_model_and_replayed_events` Snapshot and event order modeled in B; A orchestration, live roster, word history and publication pending. |
| [10-03](USER_STORIES.md#L218) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_settlement_model_and_replayed_events` Snapshot and event order modeled in B; A orchestration, live roster, word history and publication pending. |
| [10-04](USER_STORIES.md#L219) | A | NOT TESTED | No matching verified test. |
| [10-05](USER_STORIES.md#L220) | A | NOT TESTED | No matching verified test. |
| [10-06](USER_STORIES.md#L221) | A | NOT TESTED | No matching verified test. |
| [10-07](USER_STORIES.md#L222) | A+B | NOT TESTED | No matching verified test. |
| [10-08](USER_STORIES.md#L223) | A+B | NOT TESTED | No matching verified test. |
| [10-09](USER_STORIES.md#L224) | A | NOT TESTED | No matching verified test. |
| [10-10](USER_STORIES.md#L225) | A | NOT TESTED | No matching verified test. |
| [10-11](USER_STORIES.md#L226) | A | NOT TESTED | No matching verified test. |

## US-11 — Disconnection / 斷線

| ID | Owner | Evidence | Test node ID or gap |
| --- | --- | --- | --- |
| [11-01](USER_STORIES.md#L238) | A | PASS (#23) | `tests/core/flow/test_server_lobby.py::test_11_01_peer_left_in_lobby_removes_player` |
| [11-02](USER_STORIES.md#L239) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_settlement_model_and_replayed_events` Snapshot and event order modeled in B; A orchestration, live roster, word history and publication pending. |
| [11-03](USER_STORIES.md#L240) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_settlement_model_and_replayed_events` Snapshot and event order modeled in B; A orchestration, live roster, word history and publication pending. |
| [11-04](USER_STORIES.md#L241) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_settlement_model_and_replayed_events` Snapshot and event order modeled in B; A orchestration, live roster, word history and publication pending. |
| [11-05](USER_STORIES.md#L242) | A | NOT TESTED | No matching verified test. |
| [11-06](USER_STORIES.md#L243) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_settlement_model_and_replayed_events` Snapshot and event order modeled in B; A orchestration, live roster, word history and publication pending. |
| [11-07](USER_STORIES.md#L244) | A | NOT TESTED | No matching verified test. |
| [11-08](USER_STORIES.md#L245) | A | NOT TESTED | No matching verified test. |
| [11-09](USER_STORIES.md#L246) | A | PASS (#23) | `tests/core/flow/test_player_lobby.py::test_11_09_server_left_ends_game_without_scores` |
| [11-10](USER_STORIES.md#L247) | A | NOT TESTED | No matching verified test. |
| [11-11](USER_STORIES.md#L248) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_settlement_model_and_replayed_events` Snapshot and event order modeled in B; A orchestration, live roster, word history and publication pending. |
| [11-12](USER_STORIES.md#L249) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_settlement_model_and_replayed_events` Snapshot and event order modeled in B; A orchestration, live roster, word history and publication pending. |
| [11-13](USER_STORIES.md#L250) | A | NOT TESTED | No matching verified test. |
| [11-14](USER_STORIES.md#L251) | A | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_settlement_model_and_replayed_events` Snapshot and event order modeled in B; A orchestration, live roster, word history and publication pending. |

## US-12 — Event validation / 事件驗證

| ID | Owner | Evidence | Test node ID or gap |
| --- | --- | --- | --- |
| [12-01](USER_STORIES.md#L263) | A | NOT TESTED | No matching verified test. |
| [12-02](USER_STORIES.md#L264) | A | NOT TESTED | No matching verified test. |
| [12-03](USER_STORIES.md#L265) | A | NOT TESTED | No matching verified test. |
| [12-04](USER_STORIES.md#L266) | A | NOT TESTED | No matching verified test. |
| [12-05](USER_STORIES.md#L267) | A | PARTIAL (#23) | `tests/core/flow/test_server_lobby.py::test_12_05_not_joined_sender_rejected` Lobby membership only. |
| [12-06](USER_STORIES.md#L268) | A+B | NOT TESTED | No matching verified test. |
| [12-07](USER_STORIES.md#L269) | A+Streaming/P2P | NOT TESTED | No matching verified test. |
| [12-08](USER_STORIES.md#L270) | A | PASS (#23) | `tests/core/flow/test_player_lobby.py::test_12_08_message_from_non_server_is_ignored` |
| [12-09](USER_STORIES.md#L271) | A+Streaming | PARTIAL (#23) | `tests/core/flow/test_player_lobby.py::test_bad_room_state_is_ignored` Lobby message type validation. |
| [12-10](USER_STORIES.md#L272) | A | PARTIAL (#23) | `tests/core/flow/test_player_lobby.py::test_owner_actions_go_through_server_validation` Fake network and lobby operations. |
| [12-11](USER_STORIES.md#L273) | A+Streaming | PARTIAL (#23) | `tests/core/flow/test_player_lobby.py::test_q06_only_newer_attempt_can_start_new_round` Core sync only; Streaming ordering remains pending. |
| [12-12](USER_STORIES.md#L274) | A | NOT TESTED | No matching verified test. |

## US-13 — Ranking / 排名

| ID | Owner | Evidence | Test node ID or gap |
| --- | --- | --- | --- |
| [13-01](USER_STORIES.md#L286) | B | PASS (existing) | `tests/core/test_part_b_rules.py::test_ranking_score_then_player_id` |
| [13-02](USER_STORIES.md#L287) | B | PASS (existing) | `tests/core/test_part_b_v120.py::test_competition_rank_and_winners_are_true_ties` |
| [13-03](USER_STORIES.md#L288) | B | PASS (existing) | `tests/core/test_part_b_v120.py::test_competition_rank_and_winners_are_true_ties` |
| [13-04](USER_STORIES.md#L289) | A+B | NOT TESTED | No matching verified test. |
| [13-05](USER_STORIES.md#L290) | A | NOT TESTED | No matching verified test. |

## Technical acceptance criteria — Technical acceptance / 技術驗收

| ID | Owner | Evidence | Test node ID or gap |
| --- | --- | --- | --- |
| [B-01](USER_STORIES.md#L302) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_invalid_settlement_and_input_mutation_leave_committed_snapshot_unchanged` |
| [B-02](USER_STORIES.md#L303) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_plan_limits_and_stable_eligibility` |
| [B-03](USER_STORIES.md#L304) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_plan_limits_and_stable_eligibility` |
| [B-04](USER_STORIES.md#L305) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_success_resets_streak_and_rejects_forged_roster_and_quota` |
| [B-05](USER_STORIES.md#L306) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_success_resets_streak_and_rejects_forged_roster_and_quota` |
| [B-06](USER_STORIES.md#L307) | B | NOT TESTED | No matching verified test. |
| [B-07](USER_STORIES.md#L308) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_failure_delta_uses_rules_and_new_suspension_waits` |
| [B-08](USER_STORIES.md#L309) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_settlement_model_and_replayed_events` Snapshot and event order modeled in B; A orchestration, live roster, word history and publication pending. |
| [B-09](USER_STORIES.md#L310) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_failure_delta_uses_rules_and_new_suspension_waits` |
| [B-10](USER_STORIES.md#L311) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_plan_limits_and_stable_eligibility` |
| [B-11](USER_STORIES.md#L312) | B | PASS (existing) | `tests/core/test_part_b_words.py::test_from_records_no_io_and_independent_of_input` |
| [B-12](USER_STORIES.md#L313) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_plan_limits_and_stable_eligibility` Pure plan/validation and visibility filtering; A and Streaming delivery or timers pending. |
| [B-13](USER_STORIES.md#L314) | B | PASS (candidate) | `tests/core/test_part_b_v53_candidate.py::test_review_plan_limits_and_stable_eligibility` |
| [B-14](USER_STORIES.md#L315) | A+B | PARTIAL (candidate) | `tests/core/test_part_b_v53_candidate.py::test_invalid_settlement_and_input_mutation_leave_committed_snapshot_unchanged` Committed state stays unchanged; A effects and secrecy pending. |
