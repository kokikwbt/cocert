# Optional pair-specific thresholds

The paper compares empirical distributions at a common TV threshold. A certificate concerns the retained counts and needs no sampling assumption. For an application with different tolerances across window pairs, [`decide`](../src/cocert/window_thresholds.py) accepts a vector in input order.

```python
import json
from pathlib import Path
from cocert.window_thresholds import decide
from cocert.verify_window_thresholds import verify

query = json.loads(Path("examples/metropt2.jsonl").read_text())
tolerances = ["1/100", "1/50"]
answer = decide(query, tolerances)
if answer["proof"] is not None:
    assert verify(query, answer["proof"], epsilon=tolerances) == (answer["status"] == "positive")
```

When supplying a split total, pass the same `total` to both functions.

## Calibrated thresholds

Two optional functions translate a sampling model into tolerances. Both require fixed bins and endpoints, integral observations, a category-independent count schedule, a nonnegative effect tolerance, an error probability strictly between zero and one, and a positive integer grid denominator. Each rounds the complete tolerance upward.

- [`calibrated`](../src/cocert/window_thresholds.py) uses a Hoeffding bound over subsets, sides and window pairs. It assumes independent categorical sampling or uniform sampling without replacement.
- [`paired_calibrated`](../src/cocert/paired_calibration.py) uses a bounded-differences bound for two-sample TV. It assumes independent observations or independent blocks of known maximum length `block_size`. Dependence within a block is allowed.

These guarantees apply to one query under the stated assumptions. The paper uses the empirical interpretation for its sensor data.
