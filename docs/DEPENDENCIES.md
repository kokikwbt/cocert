# Installation and tests

Run commands from the repository root with Python 3.11. The solver uses NumPy 2.4.6, SciPy 1.17.1 and Clarabel 0.11.1. [uv.lock](../uv.lock) pins the dependencies.

```sh
uv sync --frozen
uv run --frozen cocert --help
```

The [saved-results check](../evaluation/vldb/README.md), [offline verifier](../scripts/verify_offline.py) and [integer examples](INTEGER_DOMAIN.md) use only the Python standard library. Keep assertions enabled.

## Optional features

Pass the same `--extra` options to `uv sync --frozen` and `uv run --frozen`.

| Option | Purpose | Packages |
| --- | --- | --- |
| `--extra archive` | Read Parquet checkpoints | Polars 2.0.0 |
| `--extra symbolic` | Symb-SMT | z3-solver 5.3.1.0 |
| `--extra recent` | Additional [comparison adapters](RECENT_BASELINES.md) | NetworkX 3.6.1, OSQP 0.6.7.post3 |
| `--extra commercial` | Adaptive LP with a licensed Gurobi installation | gurobipy 12.0.3 |
| `--extra test` | Run tests | pytest 9.1.1 |

`--extra all` combines `archive`, `symbolic` and `recent`. The tests and the saved-results check do not require a Gurobi license.

```sh
uv sync --frozen --extra all --extra test
uv run --frozen --extra all --extra test python -m pytest -q
```

## Measurement environment

The paper reports measurements on an Apple M1 with 16 GiB of memory, CPython 3.11.15 and one thread per numerical library. The comparison runs used gurobipy 14.0.0 and cvc5 1.4.2. The public Gurobi adapter is pinned separately at 12.0.3. The cvc5 and direct-QP measurements are included as [saved records](../evaluation/vldb/README.md).
