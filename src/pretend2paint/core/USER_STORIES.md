# Core A/B User Stories & Given–When–Then — v0.2 review draft


**狀態：PROPOSED / NOT TESTED；不是遊戲規則核准、也不是測試已通過。** 依據 [DESIGN v5.3](https://github.com/NTUST-ICN-G7/Pretend2Paint/blob/91727a493c8b1b33646af6b9d9f5334c8d209eba/src/pretend2paint/core/DESIGN.md)、[game-rules v2](https://github.com/NTUST-ICN-G7/Pretend2Paint/blob/91727a493c8b1b33646af6b9d9f5334c8d209eba/docs/game-rules.md)、PR #14（仍待組長核准）、#5、#8、#11。固定來源 commit `91727a493c8b1b33646af6b9d9f5334c8d209eba`。如有衝突，正式核准的規則與協定優先，不以本留言覆蓋 main。

User Story = As a / I want / so that（角色、需求、目的）。Given = 前置狀態；When = 單一事件；Then / Should = 可驗證的 Core 輸出及狀態。A=flow/runtime；B=rules；A+B=整合。以下 **13 個使用者故事、151 個情境（含獨立技術驗收）**。數值除另註依 #14 暫定預設；除下列局部追溯外，情境尚未對應或驗收，不代表 CI 通過。

修訂來源：[A 回覆](https://github.com/NTUST-ICN-G7/Pretend2Paint/issues/11#issuecomment-7239994870)、[Streaming 回覆](https://github.com/NTUST-ICN-G7/Pretend2Paint/issues/11#issuecomment-7241869249)。09-11 的原提案 P3→P1 違反清白圖禁投，因此改為 P3 棄票；保留兩名 civilian 並列最高且 spy 零票的測試目的。10-07、11-06 同步 NEXT_ROUND 前提。所有新增／修改情境均為候選，不提升既有核准狀態。

通用不變條件：無效操作不得改動已提交分數、進度、角色歷史、合法票數或洩漏秘密；拒絕操作不得中斷正常遊戲。測試使用固定 RNG、假時鐘及假網路；不以真實 sleep 等待計時。涉及真實網路與 UI 的案例另做整合驗收。

### US-01 — Lobby / 大廳與開始

As a room owner, I want to manage the lobby so that a valid match can begin.

身為開房者，我希望管理房間，讓符合條件的遊戲能開始。

依據：DESIGN §1, §2, §4.1, §6; rules §2。**狀態：架構已獲組長授權；人數、暱稱、設定與加入限制依 #14 候選規則。**

| ID | Given | When | Then — Core should | Owner |
| --- | --- | --- | --- | --- |
| 01-01 | 大廳開放 | 新合法玩家加入 | 新增玩家並同步名單 | A |
| 01-02 | 暱稱重複 | 新玩家加入 | 依規則附加編號，保持不同 PlayerId | A |
| 01-03 | 4 人，設定有效 | owner 開始 | 建立 match_id、attempt_id，進入 DEAL | A+B |
| 01-04 | 3 人 | owner 開始 | 拒絕；維持 LOBBY | A+B |
| 01-05 | 10 人 | 第 11 人要求加入 | 拒絕且名單不變 | A |
| 01-06 | 非 owner | 要求開始、更新設定或下一局 | 拒絕，設定及階段不變（NEXT_ROUND 候選） | A |
| 01-07 | 設定不合法 | owner 更新設定 | 拒絕，保留原設定 | A+B |
| 01-08 | 遊戲進行中 | 新玩家加入 | 拒絕，參賽名單不變 | A |
| 01-09 | 10 人，設定有效 | owner 開始 | 允許開始且每位玩家皆有角色 | A+B |

### US-02 — Deal / 發題與角色

As a player, I want to receive only my role's information so that secrets remain private.

身為玩家，我希望只收到自己角色可知的資訊。

依據：DESIGN §1, §4.2, §7, §11.3; rules §3.1。**狀態：基本發題已核准；加權、題庫循環及封包欄位需依對應契約。**

| ID | Given | When | Then — Core should | Owner |
| --- | --- | --- | --- | --- |
| 02-01 | 本局有 N 位不同玩家 | 開始 DEAL | 恰好 1 位 spy，其餘 civilian | B |
| 02-02 | owner 是參賽者 | 抽間諜 | owner 也在候選集合；可由受控 RNG 選中 | A+B |
| 02-03 | 玩家是 civilian | 發題 | 單播自己的 role=civilian 與答案，不附其他角色 | A+B |
| 02-04 | 玩家是 spy | 發題 | 單播 role=spy 與提示，不附答案或作者對應 | A+B |
| 02-05 | 歷史次數 s 不同 | 加權抽間諜 | 依 1/(1+s)^2 計算權重；每位仍有正權重 | B |
| 02-06 | 題庫有未使用題 | 抽題 | 不選已使用題 | B |
| 02-07 | 題庫耗盡且有至少兩個不同答案 | 抽題 | 重置 used 並排除 last_answer | B |
| 02-08 | 題目已發出、該局作廢 | 補局抽題 | used 與 last_answer 不回滾；有其他題可選時不重複 | A+B |
| 02-09 | 已完成有效局或作廢局 | 更新 spy_history | 僅有效完成局的間諜次數加一；作廢不加 | B |

### US-03 — Drawing / 一般玩家作畫

As a civilian, I want to submit a drawing privately within the allowed period.

身為一般玩家，我希望在期限內私下提交自己的畫作。

依據：DESIGN §1, §2.2, §4.3, §6.5; rules §3.2。**狀態：交圖細節與寬限屬候選。**

| ID | Given | When | Then — Core should | Owner |
| --- | --- | --- | --- | --- |
| 03-01 | DRAWING，合法 civilian | 提交合法快照 | 接受並只保存於權威端 | A |
| 03-02 | 已交過畫，仍可交圖 | 第二份合法快照抵達 | 以最後抵達者覆蓋舊圖 | A |
| 03-03 | 玩家端倒數到 0 | UI 自動提交 | PlayerEngine 送最後快照；UI 鎖畫布（UI+Runtime 驗證） | A+UI |
| 03-04 | 伺服器尚在 2 秒寬限 | 合法快照延遲抵達 | 接受 | A |
| 03-05 | 收圖已截止 | 快照抵達 | 拒絕且定稿不變 | A |
| 03-06 | civilian 未提交 | 收圖截止 | 補 BLANK_DRAWING | B |
| 03-07 | spy 在 DRAWING | 提交畫作 | 拒絕 | A |
| 03-08 | 有效 SUBMIT_CLOSE | 計時器觸發 | 定稿全體 civilian 畫作，進 SPY_ACTION | A+B |

### US-04 — Spy action / 間諜行動

As a spy, I want to see one anonymous reference before drawing.

身為間諜，我希望取得一張匿名參考圖後作畫。

依據：DESIGN §1, §4.3–4.4; rules §3.3。**狀態：自動抽參考圖、時間與畫作契約屬候選。**

| ID | Given | When | Then — Core should | Owner |
| --- | --- | --- | --- | --- |
| 04-01 | civilian 畫作已定稿 | 進 SPY_ACTION | 從 civilian 選一位參考作者，不選 spy | B |
| 04-02 | 參考圖已選出 | 發送 SPY_REFERENCE | 只單播給 spy；不含作者 ID | A |
| 04-03 | civilian 在 SPY_ACTION | 查看狀態 | 等待，不獲其他人畫作 | A |
| 04-04 | spy 未逾時 | 合法交圖 | 接受並保存 | A |
| 04-05 | civilian 在 SPY_ACTION | 交圖 | 拒絕，定稿不變 | A |
| 04-06 | spy 未交圖 | 收圖截止 | 補白紙 | A+B |
| 04-07 | spy 作畫結束 | 切換 REVIEW | 建每人一張畫的匿名對應，保留內部參考作者 | A+B |

### US-05 — Review / 審查

As a civilian, I want to flag recognizable text so that unfair hints can be moderated.

身為一般玩家，我希望檢舉含可辨認文字的畫作。

依據：DESIGN §1, §4.5, §6.4; rules §3.4, §4.2。**狀態：REVIEW、門檻、額度、處罰待核准。**

| ID | Given | When | Then — Core should | Owner |
| --- | --- | --- | --- | --- |
| 05-01 | 全部畫作完成 | 開始 REVIEW | 只建立一次 ReviewPlan，固定順序、資格、額度和門檻 | A+B |
| 05-02 | civilian 在 eligible | 播放目前畫作 | 單播匿名圖，允許檢舉 | A |
| 05-03 | civilian 在 suspended | 播放目前畫作 | 可以看圖但不得檢舉 | A+B |
| 05-04 | spy | 進 REVIEW | 等待，收不到 REVIEW_ITEM，不可檢舉 | A |
| 05-05 | eligible、額度尚有 | 檢舉目前畫作 | 記錄一次有效檢舉並減額度 | A+B |
| 05-06 | 已檢舉目前圖 | 重複檢舉 | 拒絕，不重複計數或耗額度 | A+B |
| 05-07 | 額度為 0 | 檢舉 | 拒絕，已記錄資料不變 | A+B |
| 05-08 | 目前 D3 | 檢舉 D2 | 拒絕非目前圖 | A |
| 05-09 | 未檢舉 | 該圖逾時 | 不計檢舉或失敗次數 | A+B |
| 05-10 | 檢舉有效票數等於 T | 結算審查 | 確認違規 | B |
| 05-11 | 有效票數 T−1 | 結算審查 | 不確認違規 | B |
| 05-12 | 待停權人數超過 N−1−T | 建立計畫 | 延後超出的停權，仍至少 T 位有資格 | B |
| 05-13 | 失敗連續次數大於 0 | 檢舉成功 | 待提交 streak 歸零 | B |
| 05-14 | 連續第 3 次有效檢舉失敗 | review_round | 待提交扣 3 分（預設係數） | B |
| 05-15 | 連續第 4 次有效檢舉失敗 | review_round | 待提交再扣 6、安排後續停權、streak 歸零 | B |
| 05-16 | 作者首次被確認違規 | review_round | 待提交扣 15 分（預設係數） | B |
| 05-17 | 作者第二次被確認違規 | 正式提交 | 列入 removed_players，結算後移出 | A+B |
| 05-18 | civilian 的目前圖是自己的圖 | 合法檢舉 | 依提案允許，不當作投票自投禁令 | A+B |
| 05-19 | 本局審查中產生新停權 | review_round | 不追溯更改已固定 ReviewPlan；後續局才執行 | B |
| 05-20 | N=4,5,6,7,8,9,10 | 計算 Q、T | Q 依序 1,1,2,2,3,3,4；T 依序 2,3,4,4,5,6,6 | B |

### US-06 — Void reference / 參考圖作廢

As a player, I want unfair reference hints to invalidate the attempt.

身為玩家，我希望違規參考圖使本局作廢。

依據：DESIGN §1, §4.7, §11; rules §3.5。**狀態：候選規則。**

| ID | Given | When | Then — Core should | Owner |
| --- | --- | --- | --- | --- |
| 06-01 | 參考圖違規 | 審查結束 | VOID_REFERENCE；跳過 VOTING、SPY_GUESS | A+B |
| 06-02 | VOID_REFERENCE | 結算 | 所有 normal_delta=0 | B |
| 06-03 | VOID_REFERENCE 含已確認處罰 | 提交 | 保留 disciplinary_delta 和 ledger 變更 | B |
| 06-04 | 只有非參考圖違規 | 審查結束 | 進 VOTING，保留 pending 處罰 | A+B |
| 06-05 | 只有 spy 的畫違規 | 審查結束 | 不因該圖作廢 | A+B |
| 06-06 | VOID_REFERENCE 已提交且仍達最低人數 | 補局 | completed_rounds 不變；attempts_settled 加一；下一 attempt ID 新且 round_no 相同 | A+B |

### US-07 — Voting / 匿名投票

As a civilian, I want to cast one valid anonymous ballot without live counts.

身為一般玩家，我希望公平地投一張匿名有效票。

依據：DESIGN §4.6, §6.4–6.5, §7; rules §3.6。**狀態：候選規則。**

| ID | Given | When | Then — Core should | Owner |
| --- | --- | --- | --- | --- |
| 07-01 | civilian 進 VOTING | 接收 GALLERY | 匿名畫作與清白標記；不得含作者或其他票數 | A+B |
| 07-02 | 合法 civilian、vote_state=OPEN | 投合法 D# | 接受並鎖定 VOTED | A+B |
| 07-03 | 已 VOTED | 再次投票 | 拒絕；第一張票保留 | A+B |
| 07-04 | 尚未投票 | 投自己的圖 | 拒絕；仍 OPEN | A+B |
| 07-05 | 尚未投票 | 投清白圖 | 拒絕；仍 OPEN | A+B |
| 07-06 | 尚未投票 | 投未知 D# | 拒絕；仍 OPEN | A+B |
| 07-07 | spy | 嘗試投票 | 拒絕，票數不變 | A+B |
| 07-08 | civilian 尚未投票 | CastVote(None) | 鎖定 ABSTAINED；不增加任何候選者票數 | A |
| 07-09 | 已 ABSTAINED | 再次投票 | 拒絕；維持棄票 | A |
| 07-10 | 未投票 | 投票逾時 | 計票等同棄票 | A+B |
| 07-11 | 非參考圖違規且可合法投 | 投該圖 | 接受；違規不是投票排除條件 | B |
| 07-12 | 投票進行中 | 檢查輸出封包與 PlayerView | 不含他人選票及即時票數 | A |

### US-08 — Vote resolution & guessing / 結果與猜詞

As a spy, I want one guess when the voting result requires it.

身為間諜，我希望在規則要求時有一次猜詞機會。

依據：DESIGN §4.6, §6.5; rules §3.7–3.8。**狀態：被抓要猜的基本行為已核准；其他結果、可見範圍、正規化屬候選。**

| ID | Given | When | Then — Core should | Owner |
| --- | --- | --- | --- | --- |
| 08-01 | spy 唯一最高票 | 投票結束 | SPY_CAUGHT，進 SPY_GUESS | A+B |
| 08-02 | civilian 唯一最高票 | 投票結束 | SPY_ESCAPED，跳過猜詞 | A+B |
| 08-03 | 沒有任何有效票（棄票或逾時） | 投票結束 | TIE，all_abstained=True，進 SPY_GUESS | A+B |
| 08-04 | 至少一票，spy 與其他畫並列最高 | 投票結束 | TIE，進 SPY_GUESS | A+B |
| 08-05 | spy 需猜詞 | 發送 SPY_GALLERY | 只給 spy 未違規匿名畫作 | A+B |
| 08-06 | spy 尚未作答 | 提交正確答案 | 猜對 | B |
| 08-07 | 題目有合法別名 | 提交別名 | 猜對 | B |
| 08-08 | 答案僅全半形、空白、大小寫不同 | 比對 | NFKC、去空白、小寫後判定 | B |
| 08-09 | spy 未作答 | 猜詞逾時 | 猜錯 | A+B |
| 08-10 | spy 已提交一次有效答案 | 再送答案 | 拒絕，不改第一次結果 | A |
| 08-11 | civilian | 提交猜詞 | 拒絕 | A |
| 08-12 | spy 合法提交錯誤答案 | 比對 | 猜錯；不可取得第二次機會 | A+B |
| 08-13 | 兩張 civilian 畫並列最高，spy 不在其中 | 投票結束 | SPY_ESCAPED，跳過猜詞 | A+B |

### US-09 — Scoring / 計分

As a player, I want identical outcomes to yield consistent scores.

身為玩家，我希望相同結果得到一致分數。

依據：DESIGN §1.1, §4.7; rules §4.1。**狀態：所有數值為候選；P1 是清白圖作者，P4 是 spy，N=4、base=5，無違規處罰（除另註）。箭頭為投票對象。**

| ID | Given | When | Then — Core should | Owner |
| --- | --- | --- | --- | --- |
| 09-01 | P1→P4、P2→P4、P3→P4 | P4 猜錯 | P1/P2/P3 各+8，P4−3 | B |
| 09-02 | P1→P4、P2→P4、P3→P4 | P4 猜對 | P1/P2/P3 各+5，P4+1 | B |
| 09-03 | P1→P3、P2→P3、P3→P4 | P3 唯一最高 | P1/P2=0，P3+5，P4+3 | B |
| 09-04 | P1/P2/P3 全棄票 | P4 猜對／猜錯或逾時 | P1/P2/P3=0；P4+1／0 | B |
| 09-05 | P1→P2、P2→P3、P3→P4 | 平票且 P4 猜對 | P1/P2=0，P3+5，P4+1 | B |
| 09-06 | 同上合法平票 | P4 猜錯或逾時 | P1/P2/P4=0，P3+5 | B |
| 09-07 | VOID_REFERENCE，P1 首次違規 | 結算 | 正常分全 0，P1 處罰−15，其他處罰依 ledger | B |
| 09-08 | VOID_DISCONNECT，有 pending 處罰 | 作廢結算 | 所有正常及處罰分均 0 | B |
| 09-09 | N=4,5,6,7,8,9,10 | 計算 base | 依序 5,8,11,14,17,20,23 | B |
| 09-10 | 正常分與處罰皆存在 | 組合結算 | total_delta=normal_delta+disciplinary_delta；每位只加一次 | B |
| 09-11 | P1→P2、P2→P3、P3 棄票（P1 是清白圖作者） | P2/P3 並列最高，P4 零票 | SPY_ESCAPED；P4+3、P1/P2/P3=0 | B |

### US-10 — Settlement & reveal / 結算與公開

As a player, I want results committed exactly once and revealed only afterward.

身為玩家，我希望結果只提交一次，且提交後才公開。

依據：DESIGN §4.7–4.8, §5, §11; rules §3.9。**狀態：原子提交為 A/B 技術共識；新版結算與公開規則待核准。**

| ID | Given | When | Then — Core should | Owner |
| --- | --- | --- | --- | --- |
| 10-01 | review 已計算 pending 處罰 | 檢查 committed board/ledger | 保持原值 | A+B |
| 10-02 | 完整合法結算結果已備妥 | 提交 | 一次採用 board、progress、history、ledger；不留下部分更新 | A+B |
| 10-03 | 同一 attempt 已提交 | 重複結算事件 | 忽略或拒絕；分數和進度不再變 | A+B |
| 10-04 | 尚未提交 | 檢查輸出 | 不得公開答案、間諜、作者對應、個別票或檢舉 | A |
| 10-05 | 已提交 | 進 REVEAL | 按核准後的公開契約發 REVEAL_ALL；包含違規畫及總票數 | A |
| 10-06 | REVEAL 結束 | 進 ROUND_END | 發 ROUND_RESULT、顯示 committed 分數；ROUND_END 無計時器 | A |
| 10-07 | completed_rounds=target_rounds | 進最終分數畫面 | 結束遊戲，不再發題或允許 NEXT_ROUND | A+B |
| 10-08 | ROUND_END，未達目標且人數足夠 | owner 送合法 NEXT_ROUND | 新 attempt，清除上局暫存 | A+B |
| 10-09 | 最後有效回合完成，例如 5/5 | 顯示 REVEAL/ROUND_END | round_no 仍為 5 而非 6 | A |
| 10-10 | ROUND_END | 非 owner 送 NEXT_ROUND | 拒絕，階段及分數不變 | A |
| 10-11 | 非 ROUND_END 或已達目標回合 | owner 送 NEXT_ROUND | 拒絕，階段及進度不變 | A |

### US-11 — Disconnection / 斷線

As a connected player, I want disconnects not to corrupt settled results.

身為在線玩家，我希望斷線不破壞已確定的結果。

依據：DESIGN §11; rules §5; #8。**狀態：候選規則；以 Core 收到 PeerLeft 為測試事件，心跳時間尚待 P2P。**

| ID | Given | When | Then — Core should | Owner |
| --- | --- | --- | --- | --- |
| 11-01 | LOBBY，非 owner 已加入 | PeerLeft(player) | 移除並同步名單 | A |
| 11-02 | DRAWING，尚未提交 | PeerLeft(non-owner) | VOID_DISCONNECT，終止本局正常流程 | A+B |
| 11-03 | review 產生 pending ledger | 提交前 PeerLeft | 丟棄 pending ledger、處罰及 history 更新；已發題 used 保留 | A+B |
| 11-04 | VOTING 或 SPY_GUESS 未提交 | PeerLeft(non-owner) | 作廢，不增 completed_rounds | A+B |
| 11-05 | 已提交，REVEAL 或 ROUND_END | PeerLeft(non-owner) | 已提交結果不改，下一局前移除 | A |
| 11-06 | 作廢且移除後 >=4 人，進 ROUND_END | owner 送合法 NEXT_ROUND | 開始新 attempt，round_no 不變 | A+B |
| 11-07 | 移除後不足 4 人 | 結束本局 | GameOver(NOT_ENOUGH_PLAYERS)，不開下一局 | A |
| 11-08 | 客戶端曾收 ROUND_RESULT | PeerLeft(server) | GameOver(HOST_LEFT)，顯示最後收到快照及回合號 | A |
| 11-09 | 從未收到 ROUND_RESULT | PeerLeft(server) | 顯示中斷且尚無分數；ranking 空、snapshot_round=None | A |
| 11-10 | 玩家已離開且遊戲進行中 | 要求重連 | 拒絕 | A |
| 11-11 | 參考圖違規但尚未提交 | 先處理 PeerLeft，再處理結算事件 | 只提交 VOID_DISCONNECT，處罰 0 | A+B |
| 11-12 | 參考圖違規已提交 | 後處理 PeerLeft | 保留 VOID_REFERENCE 及處罰，不第二次結算 | A+B |
| 11-13 | server 已提交但尚未送 ROUND_RESULT | server 當機、客戶端收到 PeerLeft | 只顯示最後已收到快照，不聲稱有最新結果 | A |
| 11-14 | 普通玩家的斷線已處理 | 重複 PeerLeft | 不重複作廢、移除或增加 attempts_settled | A |

### US-12 — Event validation / 事件驗證

As a player, I want stale and unauthorized messages rejected.

身為玩家，我希望過期及未授權訊息不影響遊戲。

依據：DESIGN §2, §6.2, §6.5, §7; protocol 契約待同步。**狀態：技術共識，具體封包契約待對應 PR。**

| ID | Given | When | Then — Core should | Owner |
| --- | --- | --- | --- | --- |
| 12-01 | 目前 match=M2 | 收到 M1 的操作 | 忽略且不改變狀態 | A |
| 12-02 | 目前 attempt=3 | 收到 attempt=2 畫作 | 忽略 | A |
| 12-03 | VOTING | 收到 CANVAS_SNAPSHOT | 拒絕階段不符 | A |
| 12-04 | 舊 TimerId 已取消 | TimerFired 舊 token | 忽略，不推進階段 | A |
| 12-05 | sender 不在本局名單 | 收到遊戲操作 | 拒絕 | A |
| 12-06 | 玩家已投票 | 重複同一票 | 不重複計票 | A+B |
| 12-07 | 連線實際 sender 非宣稱玩家 | 操作訊息 | 以可信連線身分驗證，拒絕冒名；依 P2P/Streaming 契約 | A+Streaming/P2P |
| 12-08 | sender 非 server | 收到偽造階段同步 | PlayerEngine 拒絕，不改本機階段 | A |
| 12-09 | payload 缺欄位或錯型別 | 解析 | Streaming/Core 依層級拒絕；無未處理例外或狀態破壞 | A+Streaming |
| 12-10 | owner 以玩家身分操作 | 本機 loopback | 走與遠端相同角色、階段、截止及投票驗證 | A |
| 12-11 | 已完成舊 attempt | 可信 server 宣告合法新 DEAL | 接受合法新局同步；不得用任意玩家封包切換 attempt（同步次序需契約測試） | A+Streaming |
| 12-12 | 同一有效 TimerId 已消費 | 重複 TimerFired | 只轉換一次，不重複發題或結算 | A |

### US-13 — Ranking / 排名

As a player, I want only qualified players to participate in the final ranking.

身為玩家，我希望最終排名只列具資格的玩家。

依據：DESIGN §1, §4.7, §5; rules §4.3。**狀態：候選規則。**

| ID | Given | When | Then — Core should | Owner |
| --- | --- | --- | --- | --- |
| 13-01 | 遊戲正常結束，active board 有分數 | 排名 | 由高到低 | B |
| 13-02 | 兩位仍在場玩家同分 | 排名 | 同名次 | B |
| 13-03 | 兩位仍在場玩家最高分相同 | winners | 兩人皆為冠軍 | B |
| 13-04 | 最高分玩家已被踢出 | 排名 | 排除該玩家及其冠軍資格 | A+B |
| 13-05 | 玩家中途離開 | 顯示結果 | 歷史分數保留在 departed，不列正式排名 | A |

### Technical acceptance criteria — Technical acceptance / 技術驗收

As a Core developer, I want reproducible and isolated rule tests so that integration is safe.

身為 Core 開發者，我希望規則可獨立重現與驗證，避免整合破壞。

依據：DESIGN §4.1–4.8, §11。**狀態：技術契約；依候選規則產生的行為測試仍須核准。**

| ID | Given | When | Then — Core should | Owner |
| --- | --- | --- | --- | --- |
| B-01 | 原始 ledger/board/history/progress | 呼叫 review_round 或 settlement | 輸入不被原地修改，回傳 pending 新值 | B |
| B-02 | eligible∪suspended 不等於 civilians | 驗證 ReviewPlan | RuleError | B |
| B-03 | order 重複 drawing ID | 驗證 ReviewPlan | RuleError | B |
| B-04 | 作者未知或一人多圖、有人缺圖 | 驗證畫作映射 | RuleError | B |
| B-05 | eligible 與 suspended 重疊 | 驗證 ReviewPlan | RuleError | B |
| B-06 | ReviewResolution attempt_id 與 progress 不符 | settle_round | RuleError；committed 不變 | B |
| B-07 | progress.finished=True | begin_attempt | RuleError | B |
| B-08 | 已結算的新 progress | 再次結算 | 拒絕；A 另須阻止以舊 progress 重複提交 | A+B |
| B-09 | 自訂 ScoreRules | 計算勝負及審查處罰 | 使用傳入係數，不硬編碼預設值 | B |
| B-10 | 相同有序輸入與固定 random.Random(seed) | 各自呼叫隨機規則函式 | 同一測試環境結果可重現 | B |
| B-11 | runtime 已讀取 records | WordBank.from_records | 不做檔案 I/O，驗證後建立題庫 | B |
| B-12 | ReviewPlan 的 attempt_id 與目前回合不符 | A/B 邊界驗證 | 拒絕跨局資料；需明確傳遞或綁定目前 ID，見待確認 | A+B |
| B-13 | 合法 plan 及 ledger，review_round 完成 | 比較 plan 與輸入 ledger | 不重新抽取停權，不原地變更 plan 或 committed ledger | B |
| B-14 | 候選結算資料不一致或驗證失敗 | 嘗試提交 | 無部分加分、無進度增量、無秘密公開 | A+B |


### Q-01～Q-12：A 的建議與待確認事項

以下收錄 A 的回覆；不是組長核准或已實作的契約。Q-12 欄位已有 A、B 與 Streaming 的技術意見，仍待組長確認及各端實作；其他候選玩法仍受 ADR0008 核准限制。

| ID | A 的建議 |
| --- | --- |
| Q-01 | 畫圖、間諜行動、審查一律跑到截止。**投票可以提前結束**：所有有投票資格的人都已經 VOTED／ABSTAINED 就結束，因為投票後不能改，等下去沒有意義 |
| Q-02 | 以**伺服器處理事件的先後順序**為準，不用時間戳。`SUBMIT_CLOSE` 先被處理，之後到的快照一律拒絕；2 秒寬限已經包含在 `SUBMIT_CLOSE` 的時間裡 |
| Q-03 | 設定驗證時拒絕：題庫至少要有 **2 個不同答案**，否則 `WordBank.from_records` 丟 `RuleError`，不能開始遊戲 |
| Q-04 | 標準競賽排名：**1, 1, 3** |
| Q-05 | 接受風險，在報告的「已知限制」說明；不在本期加規則 |
| Q-06 | 例外只有一個：PlayerEngine 收到**伺服器**送來的 `ROUND_STATE_SYNC(phase=DEAL)`，而且 `attempt_id` 比目前的大（或 `match_id` 是新的）時，切換到新 attempt。其他封包的 ID 必須完全符合。我會在 PlayerEngine 的 PR 寫這個契約測試 |
| Q-07 | `HOST_LEFT` 時沒有正式冠軍：顯示最後收到的分數快照，標示「截至第 N 回合（遊戲中斷）」；沒收過分數就顯示「尚無分數」，`ranking` 是空的、`snapshot_round=None` |
| Q-08 | 依 `ReviewPlan.order` 處理 streak。streak 跨局延續；`VOID_DISCONNECT` 丟棄本局所有變化；`VOID_REFERENCE` 保留已確認的處罰和 streak |
| Q-09 | 同意：A 呼叫 `review_round` 之前先比對 `plan.attempt_id == 目前 attempt`；B 檢查內部一致性；`settle_round` 和 `progress` 比對 |
| Q-10 | 只公開真的存在的資料：答案、間諜、已定稿的畫。還沒定稿的畫標成「未產生」，不補白紙；參考圖沒選出就是 `None`；沒有票數。不偽造資料 |
| Q-11 | 「只結算一次」用 `settled_attempt` 判斷，只擋重複結算；REVEAL 計時器和 `NEXT_ROUND` 照 `TimerId`／階段驗證，不受影響。我會寫「作廢後的合法 REVEAL timer 仍會推進」測試 |
| Q-12 | 建議新增單播 `ACTION_RESULT {req, action, accepted, reason, attempt_id}`（S → P）。UI 送出後先顯示「送出中」，收到 `accepted=True` 才把 `vote_state` 改成 VOTED／ABSTAINED；被拒絕就回到 OPEN 並顯示原因。交畫、檢舉、猜詞也共用。**此為 DESIGN §7.3 提案；#48 只有選填 req，沒有回執封包。** |

B 的技術補充（提案）：Q-12 依 DESIGN §7.3 與 #49，以可信 sender 在本次房間連線內從 1 遞增的 `req` 關聯回執。大廳 attempt_id=null。相同 req 重送已快取回執，更舊的 req 忽略；UI 只處理當前房主、對應操作與局次的回執。不修改正式封包契約。Q-06 的新 match 切換也須排除已退休 match 的重播。Q-03 不直接改變既有 WordBank API，待設定邊界契約確認。

### 建議實作與追蹤

- 每個 ID 對應一個或多個 pytest case；例如 `test_us_07_08_abstention_locks_ballot`、`test_us_11_11_disconnect_before_commit`。名稱僅為建議，尚未建立或執行。
- B：`tests/core/rules/`（純規則、輸入不變、錯誤輸入、分數）；A：`tests/core/flow/`（事件、Effect、PlayerView、計時、權限）；A+B：`tests/core/test_full_game.py`（4/7/10 人、正常局、兩種 VOID、斷線、保密與結算一次性）。
- 建議先做 P0：秘密隔離、角色/投票權限、提交一次性、斷線競爭、過期事件、ReviewPlan 資格與不可變性；其餘依實作階段安排。待核准玩法的測試可先在提案分支草擬，不當成 main 的正式驗收政策。
- 跨模組測試須依 #7、#8、#15、#16、#17 以及正式 protocol 的核准結果；心跳時限不預設已實作。
- A 已 review v0.1；本 v0.2 收錄其修訂與建議，仍待團隊核准候選規則及契約。

### 已核對的局部測試追溯（不是完整情境 PASS）

基準 PR #5 `9a49eacfc2ad8af6da71c8024de34860f22d5d62`，[正式 CI](https://github.com/NTUST-ICN-G7/Pretend2Paint/actions/runs/46261294170)。其餘未映射情境均 NOT TESTED（情境層級）。

| ID | 現有測試（tests/core/） | 限制 |
| --- | --- | --- |
| 02-01, 02-03, 02-04 | `test_part_b_foundation_invariants.py::test_deal_views_are_role_specific_and_noninterfering` | 局部；非封包路由驗收 |
| 04-01 | `test_part_b_foundation_invariants.py::test_blind_reference_index_matches_private_order` | 原核准手動盲選；非自動選圖 |
| 09-01, 09-02 | `test_part_b_rules.py::test_scoring_spy_caught_guesses_wrong`, `test_scoring_spy_caught_guesses_right` | 舊候選計分局部；非 runtime |
| 09-07 | `test_part_b_v120.py::test_flagged_reference_void_without_normal_scores_or_history` | 候選 VOID_REFERENCE 局部 |
| 13-02, 13-03 | `test_part_b_v120.py::test_competition_rank_and_winners_are_true_ties` | 呼叫者仍須排除 departed |
| 09-11, 09-08, 08-13 | 尚未完成 v5.3 判定及 VOID_DISCONNECT | NOT TESTED |
