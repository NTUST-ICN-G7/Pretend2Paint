# Incentive compatibility | 誘因相容性

Fix ballots, roster, starting board and moderation decisions. Let g₂ be the spy's complete score increase from a second-stage success over a miss. Let bᵢ be each rival's complete increase under that same counterfactual. The spy's margin changes by g₂ − bᵢ. If g₂ > max bᵢ, every pairwise margin strictly improves. The check must use the entire board, including changes in civilian vote reward, any funded repeated report credits and elimination transfers. TG5 also checks full first-stage success against second-stage success. A strict pairwise improvement cannot worsen the spy's current ordinal rank on a fixed eligible roster. It does not ensure a preferred outcome for allies, eliminate strategic abstention or establish incentive compatibility over future rounds.

固定選票、名單、原分數及審查。g₂ 是間諜二猜成功相對猜錯的完整增分，bᵢ 是各對手同條件增分。相對該玩家分差為 g₂−bᵢ。g₂ 大於所有 bᵢ 則每一對分差嚴格改善。必須用完整分數板，包括一般玩家因猜詞而改變的投中分、同人多張累積獎勵，以及淘汰轉移。TG5 也檢查一猜成功相對二猜成功的分差。在固定排名資格的名單下，嚴格改善不會使間諜當前排名變差，但不保證盟友結果，不防止策略棄票，也不是跨局的相容性證明。

## Counterexamples and guardrails | 反例與限制

| Case 案例 | Consequence 結果 |
|---|---|
| Escaped spy starts 2 ahead of a rival; two 15-point debits split among 3 and 4 eligible recipients, including that rival twice. Second success adds 3 to spy and 8 to rival. ／ 逃脫間諜領先 2；兩張圖實扣各 15，合格人數分別 3、4，該對手兩次都有份。二猜對令間諜 +3、對手 +8。 | The margin goes from +2 to −3. Missing or timing out can keep first place. This pure-model case is tested with actual allocation and full boards. ／ 分差 +2 變 −3。最後一局猜錯或逾時可保住第一，已用完整分數與實際分配驗證。 |
| Voter wants the spy to guess right after reporting, or a friend wants to supply an obvious clue. ／ 檢舉後希望間諜猜對，或隊友故意提供明顯線索。 | TG3/TG4 may reward increasing the very leakage risk that made the report worthwhile. Banning all obvious but text-free drawing would penalize normal play. ／ 與降低答案外洩的目標相反，若連沒有文字但明顯的正常畫作也禁，會過度處罰。 |
| Someone about to lose draws text intentionally and removes themselves to transfer a 61-point balance. ／ 已落後玩家故意畫字出局，將持有的 61 分轉出。 | E1 gives two eligible survivors 30 each. A 28-point gap can reverse. Stronger linkage to guessing makes the possible swing much larger than a modest spy bonus. Keep E1 as a separate stress comparator, not a stage-dependent payout. ／ 兩名合格生還者各得 30，差 28 分也可翻轉。綁到猜詞會讓增量遠大於間諜獎勵，E1 僅作獨立壓力比較。 |
| Four eligible reviewers ignore the image and always agree on the first label. Three remain after leave-one-out. ／ 四名合格者只按第一張，不辨讀。留一後仍有三人。 | Agreement, and possibly a three-vote threshold, can still be reached. Calibration accuracy and agreement reputation have different meanings. ／ 一致度及三票門檻仍可達到。校準能力分與一致度信譽意義不同。 |
| First-stage success scores more for the spy but gives their preferred winner no prize. ／ 一猜成功間諜自己得分較高，但他想扶持的對象沒獎勵。 | Kingmaker utility can prefer delaying to give a rival a chance at the prize. A local guard on the spy's own rank does not detect this motive. ／ 造王者可偏好故意延後，讓特定玩家有機會加分，自己的分差檢查無法消除此動機。 |

In the normal experiment only actual debits fund TG3–TG5. Integer division floors each source share, leaving unpaid points deducted rather than minting or banking them. The same player cannot profit from reporting their own drawing; eliminated recipients get no payout; bounds apply after accumulation across drawings. E5 shares the same funded debit, so the extension rejects combining it with a separate payout calculation. Reference voids bypass guessing, use Revision 2's independent policy, and can enforce a match cap. The TG5 implementation checks structurally valid score configurations at research settlement and returns a clear rejection if margins fail. A live version would have to preflight or use a fixed passing configuration before exposing a guess, to avoid dead-ending an attempt.

正常研究中 TG3–TG5 只用實扣分數。各來源向下取整，未支付仍保持已扣，不鑄分或存入新池。不得從自我檢舉獲益，淘汰玩家不分，累計多張後套上限。E5 與正式檢舉同用實扣來源，故拒絕在另一條分配計算重複使用。參考圖作廢不猜詞，走 Revision 2 的獨立政策，可設跨局上限。TG5 在研究結算比對分差，不可行就報錯。正式接線前應先驗證固定設定或在開始前檢查，避免進行到結算才不能收局。

A fixed denominator E keeps p = k/E stable when non-hitters abstain. Participation v = valid/E remains separately observable to the referee. Revision 2's experimental deception term D(valid−k)/E awards zero on universal abstention and does not turn absence into evidence of deception. G0 stays as the current control. Compare bounded G4/G5 without report prizes before adding a catch-comeback reward that could make being caught more profitable than escaping.

固定分母 E 讓未命中者棄票也不改 p=k/E。參與率 v=有效票數/E 獨立量測。Revision 2 的候選偽裝項 D(有效票−k)/E 在全棄票時為零，不把缺席當成功偽裝。既有 G0 留作控制。先在無檢舉分的情況比較有界 G4/G5，避免翻盤加成讓被抓比逃脫更有利。
