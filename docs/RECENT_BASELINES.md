# Comparison methods

## Q1 · Certification

[`cocert compare`](../src/cocert/comparison.py) evaluates six methods on the same counts, window pairs, threshold and optional split total.

| Output key | Method |
| --- | --- |
| `audb` | AU-DB propagates attribute ranges through the TV inequalities. |
| `audb_plus` | Our AU-DB+ variant clamps negative lower bounds on absolute differences to zero. |
| `interval` | Interval TV bounds each bin probability separately. |
| `density_band` | Density band also requires probabilities to sum to one. |
| `separate` | Separate minimizes TV independently for each pair and takes the largest minimum. |
| `cocert` | CoCert tests one split shared by all pairs. |

A `false` entry under `certified` means the method did not certify a shift. Use `cocert_status` to distinguish a verified compatible split from an undecided query.

## Q3 · Latency

Adaptive LP bisects the range of possible split totals, solves a fixed-total LP at each midpoint and uses a Lipschitz bound to discard intervals. Symb-SMT expresses feasibility as a conjunction of constraints on one shared split. The following example uses the `symbolic` extra and runs the two public adapters on the same input.

```python
import json
from pathlib import Path
from cocert.baselines.recent import adaptive_lp
from cocert.baselines.symbolic import decide

query = json.loads(Path("examples/sharing-gap.jsonl").read_text())
print(adaptive_lp(query, "1/10", backend="highs")["status"])
print(decide(query, "1/10")["status"])
```

The [evaluation guide](../evaluation/vldb/README.md) describes the 10-second comparison protocol, the four baselines and the separate screening experiment. The example uses the local adapter defaults. For the Gurobi backend, install the [commercial extra](DEPENDENCIES.md) and pass `backend="gurobi"`.

## Additional adapters

[`cocert.baselines.recent`](../src/cocert/baselines/recent/__init__.py) also exports `minimum_tv_bounds` for bounds on the minimum TV between two sets of distributions, `eris_lp` for a supplied total, `conditional_lp` for a grid of candidate totals and `mmd_tv` for a one-sided bound using integer counts and known sample sizes. The six methods in Figure 3 are available through `cocert compare`.
