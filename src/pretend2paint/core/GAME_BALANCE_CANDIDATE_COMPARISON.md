# Candidate comparison | 候選比較與重現

```bash
uv run python tests/core/simulate_progressive_guess.py > /tmp/p2p-progressive.csv
uv run pytest -q tests/core/test_progressive_guess.py
```

Seed 20261202 generates 50,400 paired synthetic attempts, 2,400 per 4–10 roster and each normal, mixed or threshold-coalition population. The CSV uses the same observations when sweeping nine combinations of 20/25/30 seconds and 5/8/10 seconds. The truth generator marks text and separately flags whether it would disclose an answer. Includes legal but obvious clues, independent drawing signals, early quota expenditure, conservative/eager reviewers, blind coordination and simulated abstention. It does not expose truth, the reference or private awards to ordinary report or rank strategies. The prior Revision 2 simulator supplies the repeated-match, reputation, quota and author/role comparisons with more reviewer types. This extension isolates guessing and score triggers rather than counting its paired arms as extra independent matches. [Revision 2 evidence](MODERATION_REVISION_2_EXPERIMENTS.md)

固定種子 20261202 生成 50,400 個配對合成局，4～10 人、正常／混合／門檻串通每組 2,400 局。CSV 用同樣觀察掃過 20/25/30 秒與 5/8/10 秒的九種組合。事先標註文字及其是否直接洩漏答案，另含合法但明顯的畫、雜訊線索、先用完額度、保守／積極檢舉、盲選串通及棄票。普通檢舉者與排名代理人不取得真值、參考或私有收入。既有 Revision 2 提供完整多局、信譽、額度、作者與角色的比較並涵蓋其他玩家類型。本輪隔離猜詞及觸發，配對組不算額外獨立比賽。[Revision 2 證據](MODERATION_REVISION_2_EXPERIMENTS.md)

## Matched failed-first cohort | 同一批一猜未中

The table conditions on a non-void attempt with new flagged art and a failed 30-second guess, then pairs simulated potential answers at the same 8-second retry and random draw. Estimated gains in each arm are consequences of chosen response assumptions. The simulated time-only tier is 15.1% by construction; extra clue effectiveness varies by the pre-labeled tile or clue. Mixed arm risk differences have descriptive model SEs of 0.51, 0.56 and 0.46 percentage points for flagged, hint and sampled tile. These describe Monte Carlo variability of one assumed model. They do not identify a causal effect in real players.

下表選定未作廢、有新增成立圖、30 秒首猜未中的同一批局，用同一亂數比較各 8 秒重試的假想答案。差異取決於指定的反應假設。純時間重試機率預設為 15.1%，其他增益由預標圖或提示種類決定。混合組中，全圖、追加提示、抽樣一張的模擬風險差描述性標準誤為 0.51、0.56、0.46 個百分點。它們只描述模型的 Monte Carlo 變異，不能辨識真人因果效果。

| Population 玩家組成 | Paired n 配對 | Time only 純時間 % | All flagged 全成立圖 % | Hint 合法提示 % | One random tile 抽一張 % |
|---|---:|---:|---:|---:|---:|
| Normal 正常 | 4,380 | 14.79 | 30.57 | 31.51 | 26.80 |
| Mixed 混合 | 4,207 | 15.28 | 27.74 | 31.02 | 25.15 |
| Majority 多數串通 | 8,534 | 15.22 | 20.71 | 31.40 | 19.39 |

In the mixed paired cohort the increments over time were +12.45, +15.74 and +9.86 percentage points. First-wrong/second-right also appears in the time-only control. Extra time, second opportunity and eliminating a wrong answer can produce that pattern without new evidence. Other complications are repeat viewing, multiple simultaneous tiles, wording unrelated to the answer and useful evidence already seen in the hint or reference. A random single-tile arm here is simulation-only; it does not select a specific person to pay.

混合配對組對純時間的增加為 +12.45、+15.74、+9.86 個百分點。純時間也有一錯二對。額外時間、第二次機會與排除錯誤答案都能造成相同現象。還有重看、多圖一起出現、無關文字，以及先前提示或參考圖已提供線索等混淆。抽一張圖組目前只在模擬，不能據此決定支付某人的獎勵。

## Time, payoff and participation | 耗時、收益與參與

At 30/8 in mixed matches the modeled mean guess-phase waits per non-void attempt were 19.14 s (TG0), 25.29 s (TG1), 27.49 s (flagged-only conditional second stage), and 30.15 s (always-available hint or time-only retry). The model assigns a first correct submission at 60% of its timer; failures and second-stage results consume full modeled time. Longest guess-only time is 38 s for 30/8 or 40 s for 30/10, before any review or drawing. Five non-void attempts would add on average 41.75 modeled seconds of guessing for conditional gallery TG2 relative to TG0 in this setup. Mixed void frequency was 8.96% in the synthetic roster; a void skips guessing but still incurs dealing, drawing and review. These are phase-time estimates rather than end-to-end or LAN timings. For independent void probability q and eligible games of unlimited retries, five completed rounds require 5/(1−q) attempts on average. Actual roster removals, correlated behavior and retry limits break that approximation.

混合 30/8 組每未作廢局的猜詞等待均值為 TG0 19.14 秒、TG1 25.29 秒、有成立圖才加二猜 27.49 秒、提示或純時間總能啟用 30.15 秒。模型將首猜成功設於倒數 60% 時交出，失敗與二猜用完整模型時間。最長猜詞時間分別為 30/8 的 38 秒、30/10 的 40 秒，未加畫圖與審查。五局未作廢下，條件畫廊 TG2 相對 TG0 平均多 41.75 秒。混合組合成作廢率為 8.96%，作廢跳過猜詞但前面發題、作畫和審查已經花費。數值是階段估計，實際 LAN 輸送與總時間仍未測。假設獨立作廢率 q 且可無限補局，完成五回合平均需 5/(1−q) 局；實際淘汰、策略相關與重試上限會破壞近似。

The rank agent uses a public standings gap and a proxy cap based on visible flagged count, without knowing the recipients. It declines 23 otherwise-correct mixed second guesses under TG3; an explicitly oracle payoff check marks 336 cases where some rival's model payout exceeds the spy's score gain. In the independent oracle grid, 3,450 of 16,800 states can change “not behind” to “behind” after choosing success; none do when strict pairwise gain holds. A separate first-stage grid gives 0/864 intentional delay preferences under the tested own-score and fixed-rank objectives, and 411/864 under the stated ally-weighted kingmaker objective. These are exhaustive grids of domain values, not frequencies of behavior. The broader Revision 2 study retains adversarial report strategies, abstention, writing, role variance, reputation recovery and long-match effects. No joint learning or strategic equilibrium is claimed.

排名代理人只用公開分差和成立圖數推估獎勵界，未知受益人。TG3 混合組有 23 次原本可猜對但選擇跳過；獨立明標 oracle 的收益比較有 336 次存在對手分增量高於間諜。另一個 oracle 網格 16,800 個狀態中，3,450 個會因選擇成功從「不落後」變成「落後」；具嚴格相對增益時為零。另做第一階段網格，自身分數和固定排名目標下延後偏好為 0/864，給盟友較高權重的造王者為 411/864。這些是指定值域的窮舉，並非行為發生機率。較廣的 Revision 2 延續檢舉策略、棄票、畫字、角色變異、信譽恢復和長場比較，尚未驗證雙方同時學習的策略均衡。

## Pareto trade-offs | 帕累托取捨

No composite weight is used. Compare nominal wait, extra clue safety, monetary rank reversals and comprehension burden on separate axes. TG0 minimizes phases and new disclosure, TG1 offers another universal action without a new stage, TG6 makes an extra curated clue possible with a time and authoring cost, and TG8 can observe second guesses without competitive spillover. TG3 has a demonstrable ranking reversal, so it is eliminated before subjective weighting. TG5 passes its local guard when feasible but carries counterfactual compute, new score knobs and a complex player explanation. No sampled timing difference substitutes for comprehension, fun or real-world uncertainty. M1 with fixed quota remains the independent moderation comparator.

不使用任意加權總分。等待時間、額外資訊安全、獎金造王與理解負擔各自比較。TG0 最少階段且無新增揭露，TG1 無額外階段但人人多一個動作，TG6 可用預寫可控線索但需時間及出題成本，TG8 可收二猜資料且不改競賽。TG3 有可驗證的排名反例，先排除，不靠主觀加權。TG5 可通過局部分差限制，但增加反事實運算、計分參數與解釋成本。模擬時間無法取代真人理解、公平感、趣味與測量不確定性。固定額度 M1 仍為獨立審查控制。
