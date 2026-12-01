# Core B v5.3 candidate

For Core A review and model testing. PR #14 merged the design into main.
[ADR 0008](https://github.com/NTUST-ICN-G7/Pretend2Paint/blob/main/docs/decisions/0008-gameplay-v2.md)
still records the rules as Proposed.
Use `pretend2paint.core.part_b.v53` in isolated integration work.
Existing `part_b` entry points retain v1.2 behavior.

```python
from pretend2paint.core.part_b import ModerationLedger, RoundProgress
from pretend2paint.core.part_b.v53 import CommittedState, settle_void_disconnect

players = ("a", "b", "c", "d")
state = CommittedState("m1", RoundProgress(2), dict.fromkeys(players, 0), {}, ModerationLedger())
state = state.begin_attempt()
settlement = settle_void_disconnect(state=state, match_id="m1", attempt_id=1, players=players)
assert settlement.state.progress.completed_rounds == 0
assert settlement.state.progress.attempts_settled == 1
```

| Entry point | Caller contract |
| --- | --- |
| `complete_drawings` | Provide the eligible author list and server-accepted `common.types.Drawing` values. Missing authors receive `common.types.BLANK_DRAWING`; an explicit blank submission stays a submission. |
| `resolve_ballots` / `guess_required` | Provide a trusted roster, spy, safe author, and final voter → author map. `None` represents explicit abstention. A must validate the sender and lock the first accepted ballot or abstention. |
| `plan_review` | Call once per match and attempt using the trusted drawing-to-author map and last committed active ledger. Pass a seeded RNG in tests. The plan is server-private. |
| `review_round` | Supply the same plan, trusted current IDs, drawing mapping, ledger, and received reports. It produces pending records and penalties with no random draws. A validates the current step and translates public labels to private drawing IDs. |
| `settle_round` | Supply the current immutable snapshot, round identity, reviewed drawings, and finalized ballots for normal settlement. Reference void accepts no ballot result. |
| `settle_void_disconnect` | Supply the current committed snapshot, before applying pending review or scores. This transition closes the attempt and retains the prior score, history, and ledger. |
| `RoundSettlement.state` | A must assign this complete snapshot once on the owning event loop using current state, with no await between reading state and installing the replacement. Effects and publication follow the assignment. |

These calls are synchronous on the server's Core event loop and raise `RuleError`
for inconsistent rule inputs or stale attempts. The candidate uses
`common.types.PlayerId` and the existing `ScoreRules` coefficient field names.
The 4–10 bounds apply to candidate voting, review and settlement. Runtime lobby
settings, phase scheduling, moderation disclosure and packets remain with the
corresponding module owners. Drawing completion uses the shared types merged
through #15. Candidate settlement statuses are internal.

For 4, 7, and 10 players, the finite reference model applies the design's score table independently of the
implementation. The state tests check the committed snapshot after each event,
including duplicate and out-of-order events. This follows the documented practice
of checking invariants after every transition in [Hypothesis](https://hypothesis.readthedocs.io/en/latest/stateful.html).
Orleans' [request scheduling documentation](https://learn.microsoft.com/dotnet/orleans/grains/request-scheduling)
illustrates why a single event-loop thread can still interleave at an await.
There is no runtime dependency on either project.

See [acceptance trace](../../ACCEPTANCE_TRACE_V53.md) for exact test nodes and remaining gaps.

## Localhost integration probe

The regular pytest suite collects the matrix now that Core A's lobby and
Streaming are on main. To run it by itself:

```sh
uv run pytest tests/core/test_v53_lobby_streaming.py
```

The parameterized probe starts 4, 7, or 10 local TCP peers and routes Core A lobby effects through
Streaming to DEAL. It then checks Core B's private deal output through Streaming
separately, alternating between a host and remote spy and checking the host loopback. Production GameServer-to-deal wiring,
UI and LAN behavior require additional integration.


This test file also checks the shared drawing model and the Streaming contract
merged in #39. Private deals carry the current match and attempt IDs. The demo
disconnect result includes the empty arrays still required by Streaming.

## Simplified demo settlement proposal

`pretend2paint.core.part_b.v53.demo_rounds` implements the separate settlement
interface proposed in #38. Normal scoring consumes a finalized ballot and guess
outcome. A disconnect closes the open attempt with zero delta and leaves both
completed rounds and spy history unchanged. The previous candidate remains
available for comparison while the team reviews #38.

Core A verifies the current match and attempt, calls the transition with the
latest progress, and applies the returned delta and progress together before
publishing a result. Pass only the active roster's spy history to either
settlement function. Streaming's current payload contract remains independent.

For the candidate gallery, call `pick_reference(civilians, rng)` and
`build_anonymity_map(drawing_authors, rng)` once per attempt. Keep the map on
the server. Use `public_gallery(reference_drawing)` for ordered labels and
`vote_options(ids, voter=pid, spy=spy, reference_drawing=ref)` for each
civilian's separate unicast. A checks sender, current match/attempt and
first accepted ballot, then resolves the label with `ids.author_for_label`.
