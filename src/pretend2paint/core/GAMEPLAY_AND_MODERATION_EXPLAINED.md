# Gameplay and moderation, without the formulas first | 給組員的玩法與審查說明

## Walk one attempt | 走一局

Players enter the host's room. The host is also a player and the host program privately acts as the referee. Civilians get the answer and the spy gets a hint. Civilians draw, the spy privately sees one civilian reference and then draws. In a moderation-enabled candidate, civilians anonymously inspect every picture, including the spy's. The spy waits. If the reference is confirmed as violating the “recognizable text” rule, the attempt is void. Other confirmed pictures stay in the civilian voting gallery but are omitted from the spy's guess gallery. The reference is labeled only when civilian voting opens. A civilian may vote for another eligible picture or abstain. The spy guesses if uniquely highest, tied for highest, or there are zero valid ballots. A civilian-only highest tie is an escape. The host settles once, reveals the appropriate data, shows scores, and opens another attempt or ends the match. A pre-commit disconnect void drops pending effects; an after-commit disconnect preserves the result. A void does not advance the completed-round count.

玩家進入房主房間。房主也參賽，程式私下擔任裁判。一般玩家拿答案，間諜拿提示。一般玩家作畫，間諜私下看一張一般玩家的參考圖再畫。若採審查候選，一般玩家匿名看完每張圖，包含間諜的；間諜等待。參考圖被判違反「可辨認文字」規定時該局作廢。其他成立圖仍能被一般玩家投票，但間諜猜詞看不到。清白圖的標記只在一般玩家投票時顯示。一般玩家可投其他合法畫作或棄票。間諜唯一最高、並列最高或完全無有效票時要猜詞；並列最高都是一般玩家時，間諜逃脫。房主一次結算，公開對應資料，再顯示分數，進下一局或結束。提交前斷線作廢取消暫存效果；已提交才斷線則保留結果。作廢不增加有效回合。

December 2 uses the simplified Demo plan under discussion in #38. Expect the underlying loop of dealing roles, drawing, voting, guessing when needed, and settlement. Moderation features on these research branches need a separate decision for any semester release and are not part of the Demo test plan.

12 月 2 日以 #38 討論的簡化 Demo 為整合方向，驗收發題、畫畫、投票、需要時猜詞與結算。研究分支上的審查功能須等期末交付範圍定案，不列入 Demo 驗收。

## Cards for a paper meeting | 可在會議桌上直接玩的卡片

Use index cards labeled A–G, report chips, three color tokens per tile, and a separate host envelope. Prepare six ambiguous pictures and four examples with clearly legible words or numbers. Two independent reviewers mark the reference labels in advance. Resolve disagreement about the definition of text before using the cards as measurement truth. A third person tracks time and accidental clicks. Run each scenario twice and exchange presenter/spy roles.

準備 A～G 卡片、檢舉籌碼、每張圖的三色標記與房主信封。事先準備六張模糊例子、四張清楚可辨讀文字或數字的圖，由兩位獨立人員預標註。若對「文字」定義有分歧，先釐清再拿來當真值。第三人記錄時間及誤按。每個情境跑兩次、交換主持及間諜角色。

| Round 情境 | What participants do 操作 | Discuss after settlement 結算後討論 |
|---|---|---|
| Four players, false finding ／ 四人誤判 | Assign a spy in the envelope. Civilians each get one report; two secretly report the same clean card. Rerun with the card as the reference, then as a non-reference. ／ 設間諜，每名一般玩家一籌碼，兩人同報一張乾淨圖。先把該圖設為參考，再重跑設為非參考。 | The same two votes can void a clean reference. Counted support and objective truth differ. ／ 同樣兩票可能錯誤作廢，票數與真值是兩件事。 |
| Seven players, suspicious tiles ／ 七人懷疑 | Give six civilians two report chips. Threshold is four. Let everyone put unlimited gray suspicion tokens without spending chips, then allow formal red reports. Rerun with two or four red on the same card. ／ 六名一般玩家各兩籌碼，門檻四。灰色懷疑不消耗，再正式投紅票。重跑同圖兩票及四票。 | The scrapped old layer could hide every marked picture. New gray marks never hide pictures or award points. Without a personal cap, every player could report everything. The total budget also bounds how many drawings can reach the threshold. ／ 舊雙層可把所有被標記的畫都遮掉。新灰標記不遮也不發分。沒有個人限額，每人能全部檢舉；總額另限制可同時成立多少張。 |
| Report rewards ／ 檢舉分 | A four/five-player example with three eligible reports and one −15 debit pays +5 each under R5. Give two people a report opportunity and ask a third if they still want more support once the threshold is met. ／ 用四／五人可成立的例子，三名合格檢舉者分作者 −15，R5 各 +5。門檻已達後問有人是否仍希望更多人加入。 | Some would rather share with fewer winning reporters. With two equal recipients from 15, each gets 7 and 1 stays deducted. ／ 可能想讓參與分配者少一人。若只有兩人平分，則各 7，1 分維持已扣。 |
| Elimination and ranking ／ 淘汰與排名 | Put a twice-flagged author at 61, two eligible reviewers at 25 and a surviving leader at 53. E1 pays 30 to each reviewer. Repeat for the author at −10. ／ 有兩次記點的作者 61 分，兩名合格者各 25，生還領先者 53。E1 讓兩名檢舉者各加 30，再把作者改為 −10 重玩。 | E1 flips the winner from 53 to tied 55, while negative balances transfer zero. Explain why a high scorer becomes a more rewarding target. ／ 正分實驗把冠軍從 53 改為兩人同為 55。負分不轉移，討論為何高分者會成為目標。 |
| Votes and the spy ／ 投票與間諜 | In a seven-player example, two correct ballots and four abstentions give G1 scores 7 with fixed denominator versus 5 with valid-only. Compare unanimously abstaining to four valid votes diverted to a civilian. ／ 七人局兩票投中、四人棄票，G1 固定分母 7，有效票分母 5。再比較全棄票與四票實際錯投。 | Unanimous abstention still makes the spy guess and earns no deception bonus. Two hypotheses produce distinct incentives despite a low spy vote share. ／ 全棄票仍要猜，偽裝分為零；同樣低得票的兩種情形有不同誘因。 |
| Timing and correction ／ 計時與反悔 | Compare B1 with pairs shown at 7, 8 or 10 seconds. Randomize the side of each text example and include uncapped time. Compare immediate lock with editable before deadline. Ask someone to downgrade a formal report and then spend the refunded chip on the other tile. ／ B1 對照雙張 7、8、10 秒與不限時。文字例子隨機換邊。比較送出鎖定與可修改，實測降級後如何使用返還籌碼。 | Record time-to-first view on each tile, errors, missed text, actual number choosing to correct and whether players know suspicion is private. ／ 記錄看完兩圖耗時、誤按、漏字、更正及是否明白懷疑為私有。 |

Before leaving the meeting, each person explains from memory who sees the reference, which action affects guilt, why a report can fail on real text, where redistribution points originate, and what happens on a disconnect. Independently tally answers and track the least understood term. For a pilot, use a pre-labeled truth sheet and compare paired rates and median time. Predeclare that suspicion is retained only if players can reliably distinguish it from reports, and that pairs must maintain legibility and error rates while shortening total time. Record counts and anonymized round-level results. Human comprehension, actual play validation and UI rendering are **NOT TESTED** here.

會議結束前，每人用自己的話說明誰見過參考圖、哪個操作計入成立、為何真文字仍可能未成立、分配資金從哪裡來、斷線如何結算。分開計數並記錄最容易誤解的詞。小規模試玩使用預標真值表，比較配對正確率及時間中位數。事先訂下採用條件：玩家能穩定分辨「懷疑」與「正式檢舉」，雙張在縮短總時間時仍維持可讀性與錯誤率。記錄實際人數與匿名局級結果。真人理解、實際試玩、介面呈現目前皆為 **NOT TESTED**。

## Five-minute second-guess exercise | 五分鐘二猜桌遊演練

**Minute 1.** Deal four roles, mark one reference privately and hand out one formal-report chip per civilian. A separate unlimited suspicion mark costs no chip and never hides a drawing. Have two civilians report one picture. In the reference case the spy has already seen it, so void the attempt without voting or guessing. In the non-reference case retain it in civilian voting but hide it from the spy's first gallery.

**第 1 分鐘。** 發四人角色，私下標參考圖、每位一般玩家一枚正式檢舉籌碼。不限圖數的懷疑標記不耗籌碼、不遮圖。兩名一般玩家檢舉同一圖。若它是參考圖，間諜已看過，直接作廢不投不猜。若是其他畫，一般玩家仍能投它，但間諜首猜看不到。

**Minutes 2–3.** For a seven-player table, six civilians each have two chips and four votes are needed to flag an image. The cap protects the spy against losing every new picture while preserving room to report genuinely ambiguous text. First play the existing single-guess rule. Then run a separate card with one private retry after an initial miss, using a category or feature clue instead of showing the answer. For a fair comparison use a different topic in each run. Until the retry closes, only the host knows the answer; no authors or reviewer IDs are printed on tiles.

**第 2～3 分鐘。** 七人局六名一般玩家各兩籌碼，四票成立。額度防止間諜所有新圖都被遮，也保留有人檢舉疑似文字的空間。先玩現有一猜，再用另一題試首猜錯後私下重試，給分類或特徵、不直接給答案。公平比較不要用同題。二猜結束前僅房主知道答案，牌面無作者與檢舉者身分。

**Minute 4.** Put the spy two points ahead. A second-stage success earns the spy three, but the same rival receives five plus three in report awards for two pictures. The spy now loses by three, so timing out can preserve the lead. Replay with no report points and ask what changes. A team can test second guesses without making them count for rank (TG8).

**第 4 分鐘。** 設間諜領先 2 分。二猜對時自己多 3，對手在兩張圖分得 5+3，結果間諜落後 3 分，故逾時可能保住領先。用無檢舉分重玩並問差異。也能先讓二猜只供挑戰，不影響名次（TG8）。

**Minute 5.** Each player explains what the Demo actually ships, who sees which drawing, why these votes may be wrong, and whether a later answer can change the score. Use the full protocol for data collection. [Playtest protocol](PLAYTEST_PROTOCOL.md)

**第 5 分鐘。** 每人解釋 Demo 實際範圍、誰可看哪張圖、為何兩票可能誤判，以及二猜是否會改分。需要記資料時使用[完整試玩規程](PLAYTEST_PROTOCOL.md)。

## Quick whole-game readout | 組員快速玩法說明

The straightforward table uses four to ten players. Deal answers to civilians and a hint to the spy. Each civilian sketches without letters, digits or the answer. The spy privately sees one random civilian picture and tries to blend in. Civilians compare anonymous pictures and each makes one locked vote or abstains. Nobody votes for their own work or the marked reference. A caught or tied spy guesses once; when everyone abstains it is a tied/no-vote result. If only other drawings lead, the spy escapes without guessing. Reveal the completed result and continue, keeping your own art, deduction and disguise as the ways to win.

簡單版是四到十人。一般玩家收答案、間諜收提示；一般玩家各畫，不寫字、數字或答案。間諜私看一張均抽的一般玩家畫，再畫得像知情者。一般玩家比較匿名作品，各鎖一票或棄票，不能投自己或已標示的參考圖。抓到或平票時間諜猜一次，全棄票也算平票／無票。若最高票只有其他圖，間諜逃脫、不猜。回合結算後公開，靠畫畫、推理和偽裝爭勝。

Four players can try two pictures of a watermelon, one spare sketch and one imitation. A recognizable drawing style or blank canvas is a deduction problem, while a direct written answer can defeat the secret. The team can log the latter after the game. At seven players, a basic score trial gives +5 per correct vote instead of scaling with roster; test it on the same tally before adding side mechanisms. Paper comparisons and new moderation rules are optional research; December 2 first needs a complete live game.

四人可用兩張西瓜、一張簡筆與一張模仿當同局。認得畫風或見到白紙是推理問題，直接寫答案則能破壞猜詞。後者可局後記錄。七人可對同一份票數紙上試固定投中 +5，不隨人數膨脹，先看名次和玩法感受再談新機制。對照及審查是候選，12/2 優先完成實際一局。
