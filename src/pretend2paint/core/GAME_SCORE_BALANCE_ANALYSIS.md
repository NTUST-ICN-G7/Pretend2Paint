# Game score balance | 整體遊戲計分平衡

## Civilian and spy scores | 一般玩家與間諜得分

All candidate scores require the existing validated ballot outcomes. Let $k$ be voters who selected the spy, $e=N-1$ the civilian electorate, $v$ the number of valid ballots and $p=k/e$ by default. A valid-only alternative uses $p=k/v$ when $v>0$. An empty correct set receives no points in every curve. Ordinary points and adjudication points are separate components.

候選計分沿用既有已驗證的投票結果。令 $k$ 為投中間諜人數、$e=N-1$ 為一般玩家人數、$v$ 為有效票數，預設 $p=k/e$。有效票版本在 $v>0$ 時使用 $p=k/v$。沒有人投中時，各曲線都不發投中分。正常遊戲分與審查分有獨立分項。

| Model 模型 | Individual correct reward 個人投中獎勵 | Incentive check 誘因檢查 |
|---|---|---|
| G0 | $5+3(N-4)$; caught plus wrong guess uses $8+3(N-4)$. ／ 依人數，抓到且猜錯時多 3。 | At N=10 the civilian pool can reach $9\times26=234$. ／ 十人時正確票總獎勵可達 234。 |
| G1 | $5+\lfloor4$1-p$\rfloor$ | Extra correct voters can lower each existing winner's points. ／ 多人投對會稀釋個人分。 |
| G2 | $5+\lfloor4p\rfloor$ | Recognition of an obvious spy yields more individual and aggregate points. ／ 太好辨認的間諜使個人及總分一起上升。 |
| G3 | $\lfloor15/k\rfloor$, positive k. ／ 有人投中才分固定池。 | Strong crowding. One hit earns 15, five hits earn 3 each. ／ 一人投中得 15，五人投中每人 3。 |
| G4 | $5+\mathrm{clip}(\lfloor6p\rfloor-3,-2,2)$ | Keeps individual rewards between 3 and 7 under experimental defaults. ／ 預設把個人分限制在 3～7。 |
| G5 | $5+\lfloor2p\rfloor+2[\text{caught and wrong}]$ | Makes the spy guess matter while keeping civilian scaling modest. ／ 保留猜詞影響，限制一般玩家分數隨人數的成長。 |

Civilian total equals $k$ times the displayed amount. At N=7 with two hits, G1 gives each 7 with a fixed denominator. If four other eligible voters abstain, the valid-only version gives each 5 on identical hits. For G2 the change is 6 to 9. A player may prefer friends to vote incorrectly under G1/G3, while a G2 coalition can steer a high-participation target. These are changes in payoffs, with distinct risks depending on who controls the missing votes and rank gaps.

一般玩家總分為 $k$ 乘單人分。七人局有兩票投中時，G1 固定分母每人得 7。若其他四人棄票，有效票分母在命中數不變時每人變成 5；G2 則從 6 變成 9。G1/G3 可能讓玩家希望別人投錯，G2 可能讓團體集中放大容易辨識目標的得分。這些都是收益變化，是否值得利用取決於誰能控制缺席票與名次差距。

The spy keeps the basic escape outcome or the caught/tie guess score. The optional deception score is $\lfloor D(v-k)/e\rfloor$, combining $1-p$ with an explicit participation correction, so unanimous abstention receives zero deception points and remains a guess-required tie. A low vote share with real diversions can earn a small bonus. If the spy is uniquely caught and guesses correctly, the optional comeback adds $\lfloor Cp\rfloor$. Compare C=0 with C=2 before adopting it. A spy with a high probability of guessing may prefer being caught if the comeback can exceed the escape reward. For example, with N=7, all six correct and a sure guess, C=3 gives 1+3=4 instead of escape +3. The code keeps both D and C off by default. Wrong guesses and timeouts take the same loss outcome. Civilian-only top ties escape, spy top ties require guessing, and a zero-vote spy may still escape when other ballots exist.

間諜保留逃脫分或被抓／平票的猜詞分。可選偽裝分為 $\lfloor D(v-k)/e\rfloor$，相當於使用 $1-p$ 但要求真實參與，因此全員棄票偽裝分為零，且仍依平票進猜詞。存在有效錯投時，低得票可取得少量偽裝分。間諜唯一最高且猜對時可另加 $\lfloor Cp\rfloor$；採用前應比較 C=0 與 C=2。若翻盤分高過逃脫，高把握猜中的間諜可能偏好被抓，例如七人局六票全中且確定猜對，C=3 會得 1+3=4，高於逃脫的 +3。程式預設 D 與 C 關閉。猜錯與逾時同結果。一般玩家並列最高且間諜不在其中算逃脫，有其他有效票時零票間諜可逃脫，間諜並列則進猜詞。

## Reporting and elimination economy | 檢舉與淘汰帳務

| Policy 政策 | Funding, limits and consequence 資金來源、限制及後果 |
|---|---|
| R0 | No rewards. ／ 無獎勵。 |
| R1 | Issue 5 points per successful eligible report. Multiple findings can amplify issuance. ／ 每成功一票新發 5 分，多張可膨脹。 |
| R2 | Issue at most 5 per recipient per finding, decreasing toward the even share of a 15-point ceiling. ／ 每張每人最多 5，並隨 15 分封頂池的均分遞減。 |
| R3 | Issue a common 15-point attempt pool shared by unique eligible successful reviewers. A witness gains an incentive to exclude another. ／ 每局共發 15 分，成功者去重平均，可能希望少一人參與。 |
| R4 / R5 | Redistribute 50% or 100% of each author's actual debit. A 15-point debit and three eligible people give exactly 5 each under R5. ／ 轉移實扣 50% 或 100%。實扣 15 且三人合格，R5 正好每人 5。 |
| R6 | Redistribute 50% of actual debit, capped at 5 per recipient per attempt by proportionally scaling source shares and flooring. ／ 取實扣 50%，每人每局上限 5，按來源比例縮放再向下取整。 |
| E0 / E1 / E2 | Archive history and transfer zero, all transferable positive balance, or 50% respectively. ／ 保存歷史，選擇不轉移、轉移全部正餘額或 50%。 |
| E3 / E4 / E5 | E3 issues a flat 15 per removal. E4 debits at most 50% of positive available balance and at most 5. E5 uses only the remaining unused actual debit. ／ E3 每次淘汰新發 15。E4 最多用正餘額 50% 且封頂 5。E5 只用當次尚未分配的實扣。 |

Settling two findings uses the same frozen removal set. An author can count as a formal reviewer of their own picture to preserve existing feasibility, but earns no reward or evidence for that picture. Everyone being removed is excluded from all receipts in the same attempt. With no eligible recipient, a reward is zero. Integer floors keep distributions order-independent. Penalty remainders stay deducted without redistribution, wealth-transfer remainders stay with their original holder. The sum of transfer credits plus wealth debits equals newly issued points plus reallocated penalties. R4–R6 and E5 draw from the same penalty debit and cannot pay it twice. E5 frequently pays zero because historical second offenses remove the author without the first-offense debit.

多張成立用同一個凍結淘汰集合。作者自我檢舉仍可達成既有門檻，但無該圖的獎勵或信譽。同局被淘汰的人不收任何轉移。沒有合格受益人時不發獎。整數向下取整避免結算順序影響。扣分來源的餘數仍是已扣但未分配；持有分數來源的餘數留在原玩家。轉移入帳與持有分數扣帳加總，等於新發分加上重新分配的實際處罰。R4–R6 與 E5 共用同一筆處罰資金，不可重複支付。原候選第二次違規依規則移出，但沒有第一次的扣分，故 E5 常為零。

E1 creates a direct incentive to target a high scorer with a prior strike. An eliminated player with 61 balance can pay 30 each to two surviving recipients. A 28-point rank gap can thereby reverse in the final round. At zero or negative balances E1/E2/E4 debit zero. A low-ranked player can intentionally risk removal to transfer points to a friend, while the equivalent sacrifice by a negative-score player produces no transferable balance. Self-test example and synthetic maxima are in the [experiments](MODERATION_REVISION_2_EXPERIMENTS.md). E0 avoids this incentive and preserves history for audit. E4 limits its magnitude but preserves its direction and may still change a close winner.

E1 直接獎勵針對已有一次記點的高分者。淘汰前有 61 分的玩家可讓兩名合格生還者各得 30；若原本相差 28 分，最後一局就可能翻盤。零分或負分時 E1/E2/E4 轉移為零。低順位玩家也可能藉故意違規把分轉給朋友，但負分者犧牲不會產生可轉移額度。[實驗](MODERATION_REVISION_2_EXPERIMENTS.md)列有反例與合成最大值。E0 保留歷史且避開此誘因。E4 降低幅度，但誘因方向仍在，也可能改變接近的排名。

A reference void with repeatable rewards can be more attractive than ending the match. For an eligible pair and R5, a first violation transfers up to 14 points despite a zero-round outcome (7 each with the odd unit kept deducted). The author ledger and finite players eventually limit repeatability under settled second-offense removal, but resets, separate matches or minted pools create other routes. A match cap limits that exposure. Conversely, if formal reporting voids a likely high-value round and pays zero, a civilian may prefer keeping an observed clue violation quiet. These opposing incentives favor paper testing author-only against capped rewards without elimination transfers.

參考圖作廢若可重複獎勵，拖延完賽可能比正常進行划算。兩名合格者在 R5 下，首次扣 15 可在有效回合不增加時發出 14 分（每人 7，餘數維持已扣）。同一場的作者記點及有限人數最終會限制重複，但重置、分場或新發分池會形成其他路徑。跨局上限可以限制暴露。反之，若檢舉讓原本可能有高收益的局作廢且沒有獎勵，也可能讓玩家保持沉默。建議紙上比較只保留作者處罰和有上限的檢舉獎勵，兩案皆先避免淘汰分轉移。

## Decision | 決策建議

Keep G0 as the control and compare G4 or G5 with a small spy component in human trials. Keep the fixed civilian electorate as the denominator. Five rounds are much noisier than a long match because role draw and clue quality matter. Neither equal per-role means nor equal per-match role counts are required. Audit fairness using role-conditioned means and variation, exposure counts per person, rank changes and share of winnings from reports. Keep R0/E0 in any default candidate until the basic game works for players. Test small R6 privately only if there is evidence of under-reporting and staged rewards do not dominate.

保留 G0 為控制組，真人比較 G4 或 G5 搭配小幅間諜調整，分母維持固定一般玩家人數。五回合比長場更受角色抽樣與線索品質的波動影響。兩角色每局等期望與每場完全等次數並非必要。以依角色分組的平均和變異、每人角色暴露次數、排名變動及檢舉分占比檢查公平性。預設候選維持 R0/E0。若有真人證據顯示漏檢問題，且正常遊戲仍能主導得分，再私下小規模試 R6。
