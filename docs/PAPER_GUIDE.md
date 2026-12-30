# From the paper to the code

A query asks whether **every** split of the boundary counts makes total variation (TV) exceed the threshold in **at least one** window pair. The pair that exceeds the threshold can depend on the split. The user chooses the comparison time. CoCert certifies an empirical shift and does not diagnose a fault.

## Query execution

The [Figure 1 example](../examples/metropt2.jsonl) compares two pairs of windows. The [input format](FORMATS.md) maps Problem 1 to [`Engine.query`](../src/cocert/api.py). Figure 2 and Algorithm 1 organize the computation into three stages.

| Stage | What it does | Implementation |
| --- | --- | --- |
| Screen | Try common splits, bound each pair separately, then look for conflicting requirements among pairs. | [Screen and PairScreen](../src/cocert/_screen.py), [Refine](../src/cocert/_histogram.py), [exact single-pair checks](../src/cocert/_split.py) |
| Solve | For unresolved queries, use one three-dimensional second-order cone for all pairs. A supplied split total fixes the denominators and gives a linear program. | [SOCP in Theorem 2](../src/cocert/backends/conic.py), [fixed-total LP](../src/cocert/backends/fixed.py) |
| Verify | Recover a rational split or a lower bound and check it against the original counts. An unresolved recovery returns `undecided`. | [Recovery](../src/cocert/_certificate.py), [fixed-total certificates](../src/cocert/backends/fixed_certificates.py), [verification in Theorem 3](../src/cocert/verification.py) |

When the boundary is empty or the threshold is at least one, the engine checks the answer directly. For a known split total, it uses fixed-total checks before the LP. For an unknown total, PairScreen considers at most ten combinations among the five highest-ranked window pairs. The [execution policy](../execution-policy.json) specifies the order.

## Why sharing matters

Run the nested example from Proposition 1 in the repository root.

```sh
uv run --frozen cocert compare examples/sharing-gap.jsonl --output runs/comparison.jsonl
cat runs/comparison.jsonl
```

Each pair separately admits TV zero, so `bounds.separate` is `"0"`. The two pairs require incompatible splits. At the default threshold of 0.1, `certified.separate` is `false` and `certified.cocert` is `true`.

## Experiment outputs

The [figure and table guide](../evaluation/vldb/README.md#figures-and-tables) connects each output to its data. Q1 compares independent decisions with a common split, including [matched window selections](../evaluation/vldb/rerun/windows.py). Q2 [checks certificates](../evaluation/vldb/check_packets.py) using exact arithmetic. Q3 measures [paired engines and shared screening](../evaluation/vldb/rerun/benchmark.py) separately from [scaling in the two input dimensions](../evaluation/vldb/rerun/scaling.py).

## Further reading

- [Rerun Q1–Q3 or check saved results](../evaluation/vldb/README.md) · [Comparison methods](RECENT_BASELINES.md)
- [Integer splits and Proposition 5](INTEGER_DOMAIN.md) · [Optional pair-specific thresholds](SAMPLING.md)
- [File index](../paper-map.json) · [Implementation tests](../tests/)
