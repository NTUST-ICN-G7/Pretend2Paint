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

Use a fresh detached worktree at this candidate. The following overlays the
exact Core A, Streaming and UI heads used in the local compatibility check.
Run from the repository root. The probe deliberately has an opt-in filename
because these upstream modules are not present on the candidate PR base.

```sh
git fetch origin refs/pull/23/head refs/pull/24/head refs/pull/27/head
git worktree add --detach ../pretend2paint-v53-probe HEAD
cd ../pretend2paint-v53-probe
git merge --no-commit --no-ff 13d44f236b21e99eed1329b5140ad1b219bbdb03 ae09b38bb64c56c5072fef7472b00ada94cd5c5d 513c245f134f8b86f30277f0ea21c6e2cafce73d
uv sync --locked
uv run pytest tests/core/probe_v53_lobby_streaming.py
```

The parameterized probe starts 4, 7, or 10 local TCP peers and routes Core A lobby effects through
Streaming to DEAL. It then checks Core B's private deal output through Streaming
separately, including the host loopback. Production GameServer-to-deal wiring,
UI and LAN behavior require additional integration.


On the same overlay, this test file also checks Core A's drawing codec against
Core B's shared Drawing completion and confirms the current Streaming lobby
and void-result shapes. These checks do not add v5.4 wire fields. In #14 v5.4,
adding `req` to lobby messages or `void_reason`/`attempt_id` to a void result will
require coordinated Streaming changes because the existing validators check
the allowed key sets. Canvas submission currently uses `image` on the wire,
while the candidate Core drawing codec uses the normalized `drawing` object.
