# Forge event-path model (TLA+)

The model of the event path of [the forge-interface design](../forge-interface.md), "The event
path" (rules E1 to E9) and "How the event path is checked". It is the primary model of that
design; "Code conforms to the model" there says how the package's code is checked against it.

## Files

- `EventPath.tla`: the event path. One record variable `S` holds the forge (objects with their
  versions), the event baseline, the due table, the reads in flight, the polls and their marks, the
  webhooks in flight, the fuses, the cache, the event log and the consumers' view. Each step of the
  path is one action (`Deliver`, `LoseWh`, `DupWh`, `SendFresh`, `SendLagging`, `SendMix`,
  `SendSplit`, `SendLag404`, `LateSecond`, `LateSingle`, `ApplyA`, `PollStep`, `CiPollA`, `Flip`,
  `FuseOn`, `Restart`, `CallerSend`, `CallerAnswer`, and `ForgeStep` for the forge's own changes).
  The rule set is the record constant `R`, one flag per rule; the constant `Bait` switches on one
  broken rule.
  - Invariants: `NoBad` (no event older than what consumers hold or than the forge's value at the
    answer's version, no spurious event, no change written to the baseline without an event, no
    cache row older than a write's drop) and `ConsumerOK` (every event acted on exactly once after
    a consumer replays from its cursor).
  - Property: `Live` under `FairSpec` (weak fairness on deliveries, sends, applies, polls, the CI
    poll and the fuse; faults are bounded): consumers end up holding every value the forge holds,
    and no object stays due on its own.
- `models/`: one module per checked configuration. Each holds only its constants and
  `EXTENDS EventPath`:
  - `MC_<scenario>.tla`: the 92 scenarios on the design's rules;
  - `MC_baitNN.tla`: the 39 baits, each a scenario with one rule broken, which must fail;
  - `MC_pre_<rules>_<scenario>.tla`: the scenarios of reviews r10 to r16 and decision 18 on the
    rules before their fix (review r16's `R16A` and `R16B` on offset paging, `key_paging` off;
    the final review's tie block on the old GitHub rule, `MC_pre_fixed_final_tie_*`);
  - `MC_tie_K<k>_D<d>.tla`: the four checks of `TieBlock.tla` on the design's rule.
- `TieBlock.tla`: E5's GitHub rule for the rows of one `updated_at` second (issues and comments),
  on its own, because `EventPath.tla` does not page a tie by offset. The K rows of the second are
  one row per page, any subset was read before the rule started, and the forge removes up to D
  rows at any time. Invariant `AllRead`: when `since` moves past the second, every row still in it
  has been read. Property `Ends` under `FairSpec`: the rule ends. The design's rule ("read again
  until two passes in a row return the same ids") passes for K=4 with D=1 and 2 and K=5 with D=2
  and 3; the old rule ("until a pass returns no new id") fails at K=4, D=1 and K=5, D=3.
- `expected.tsv`: the expected result of every model: the verdict and number of distinct states
  of the invariant check, and the verdict with `Live`. A bait is caught when its `Live` verdict
  is `FAIL` or `FAIL-LIVE`.
- `LagPath.tla` and `LagMC.tla`: one field read by lagging replicas, for Apalache, with time,
  dates and the lag as unbounded integers, checked for 14 steps. `LagMC.tla` holds ten configurations: E4's orders
  (by date, by a change record in the same response, by the settled read, signal-only), with the
  lag under 60 s or of any size, the settled read counted from the answer or from the send, fields
  that move no date, and two broken rules.
- `tlarun.py`: runs everything and compares with `expected.tsv` and the expected Apalache
  outcomes.

## Tools

- Java 11 or later (tested with OpenJDK 21).
- TLC from `tla2tools.jar` of the [TLA+ tools release v1.8.0](https://github.com/tlaplus/tlaplus/releases/tag/v1.8.0).
  Put it next to `tlarun.py` or set `TLA2TOOLS_JAR`.
- [Apalache](https://github.com/apalache-mc/apalache/releases) 0.63.0, `apalache-mc` on `PATH` or
  set `APALACHE_MC`. Its bundled Z3 4.14.1 needs glibc 2.34 or later; on an older system, replace
  `com/microsoft/z3/linux/amd64/libz3.so` inside `lib/apalache.jar` with the `libz3.so` of the
  `z3-solver` 4.14.1.0 manylinux_2_17 wheel.

TLC runs with 4 workers and `-Xmx3g`, one model at a time.

## Run

```
python3 tlarun.py
```

It checks every model with TLC (invariants and `Live`), then the Apalache configurations, and
prints one line per model. The expected end is `ALL AS EXPECTED` with exit code 0: every scenario
of the pass set passes with its expected number of states, the two scenarios outside the pass
set (`N4-approval-no-updated` passes, `R14G-gitlab-jobs-call-has-no-jobs-yet` fails), every bait
fails, each run on the rules before a fix gives its expected verdict (40 fail; 13 are controls
that pass), the four `MC_tie_*` checks pass, and Apalache gives no error on the five safe configurations and an error on the five
unsafe ones. The whole run takes about 35 minutes on four cores (TLC about 30, Apalache about 5).
`--safety` checks the invariants only (about 6 minutes), and `--only <text>` limits the run to
models whose name contains the text.
