# Comparison adapters

The original methods evaluate different queries. Feng et al. bound ranks and window aggregates, Eris measures discord between numerical sources, and Kallus et al. bound classification disparities with unknown group assignments. The adapters formulate the retained-count TV query for the corresponding solver approaches. [Feng et al.](https://www.vldb.org/pvldb/vol16/p1346-feng.pdf) · [Eris](https://link.springer.com/article/10.1007/s00778-023-00810-3) · [Kallus et al.](https://arxiv.org/abs/1906.00285)

| Adapter | Public function | Input and output |
| --- | --- | --- |
| Minimum TV | `minimum_tv_bounds(query, total=None)` | Independent lower-probability cores; returns one lower bound per scale. A nonpositive bound is not a shared negative answer. |
| Eris-LP | `eris_lp(query, epsilon="1/10", total=None)` | Known split total and shared linear TV constraints through OSQP; returns positive, negative, undecided, or not applicable. |
| Conditional LP | `conditional_lp(query, epsilon="1/10", total=None, ...)` | Fixed-total LP; unknown totals use nested 9/33/129-point grids with reuse and a one-second budget. Positive bounds include a grid-gap correction. |
| Adaptive LP | `adaptive_lp(query, epsilon="1/10", ...)` | Unknown split total. Bisects intervals and checks Lipschitz lower bounds using the original fixed-total TV LP. The matched timing comparison runs without a wall-time cap or an LP-call cap. |
| MMD-Miss TV | `mmd_tv(query, epsilon="1/10", total=None, bandwidth="fixed")` | Eligible integer counts with known sample sizes; fixed and median kernels. Converts a checked lower MMD bound into a one-sided TV certificate. |

Conditional LP and Adaptive LP use HiGHS by default. The Gurobi variant uses the `commercial` extra and a valid license. When a configured budget is exhausted, the adapter reports `undecided`. [Matched timing protocol](../evaluation/vldb/README.md)

## Matched runtime settings

Symb-SMT gives Z3 a feasibility formula for a common allocation and places one auxiliary variable on each absolute value. Adaptive LP fixes the split total for its inner LPs and refines the remaining intervals using a Lipschitz bound. For the matched timing study, both use the original TV inequalities with their own decision rules. Each method receives the same retained counts, windows, and threshold.

With the `symbolic` extra installed, run the matched-study settings on a bundled query from the repository root.

```python
import json
from pathlib import Path

from cocert import Engine
from cocert.baselines.recent import adaptive_lp
from cocert.baselines.symbolic import decide as symbolic_decide

query = json.loads(Path("examples/sharing-gap.jsonl").read_text().splitlines()[0])
print(Engine().query(query, "1/10")["status"])
print(symbolic_decide(query, "1/10", seed=20261115, timeout_ms=None)["status"])
print(adaptive_lp(query, "1/10", time_limit=None, max_calls=None,
                  check_endpoints=True)["status"])
```

Set `backend="gurobi"` to use the second LP backend. These settings disable the runtime and LP-call limits and check the two endpoint allocations when the first LP leaves the decision open. The full timing protocol and saved measurements are in the evaluation guide. [Matched runtime records](../evaluation/vldb/README.md#find-a-result)

For the strengthened interval search, also set `tight_transport=True`. Moving counts changes a normalized histogram by at most the moved mass divided by the larger total. The search uses this bound to prune more split totals. Both LP versions solve the original TV constraints.
