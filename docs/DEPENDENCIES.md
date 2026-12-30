# Installation and tests

Run commands from the repository root with Python 3.11. The solver uses NumPy 2.4.6, SciPy 1.17.1 and Clarabel 0.11.1. [uv.lock](../uv.lock) pins the dependencies.

```sh
uv sync --frozen
uv run --frozen cocert --help
```

The [table renderer and saved-results check](../evaluation/vldb/README.md#figures-and-tables), [offline verifier](../scripts/verify_offline.py) and [integer examples](INTEGER_DOMAIN.md) use only the Python standard library. Use `--tables-only` to skip plotting. Keep assertions enabled.

## Optional features

Pass the same `--extra` options to `uv sync --frozen` and `uv run --frozen`.

| Option | Purpose | Packages |
| --- | --- | --- |
| `--extra archive` | Read Parquet checkpoints | Polars 2.0.0 |
| `--extra symbolic` | Symb-SMT | z3-solver 5.3.1.0 |
| `--extra recent` | Additional [comparison adapters](RECENT_BASELINES.md) | NetworkX 3.6.1, OSQP 0.6.7.post3 |
| `--extra commercial` | Adaptive LP with a licensed Gurobi installation | gurobipy 14.0.0 |
| `--extra benchmark` | Fresh VLDB workload and both symbolic engines | Polars 2.0.0, z3-solver 5.3.1.0, cvc5 1.4.2 |
| `--extra figures` | [Figures 1–5](../evaluation/vldb/README.md#figures-and-tables) | Matplotlib 3.11.2 |
| `--extra test` | Run tests | pytest 9.1.1 |

`--extra all` combines `archive`, `symbolic`, `recent` and `figures`. The tests and the saved-results check do not require a Gurobi license.

```sh
uv sync --frozen --extra all --extra test
uv run --frozen --extra all --extra test python -m pytest -q
```

## Measurement environment

The paper reports measurements on an Apple M1 with 16 GiB of memory, CPython 3.11.15 and one thread per numerical library. The comparison runs used gurobipy 14.0.0 and cvc5 1.4.2. The [experiment guide](../evaluation/vldb/README.md) describes the complete and license-free profiles. The direct QP uses Clarabel. Sensor export runs under Python 3.14 in the separate PdMData environment.
