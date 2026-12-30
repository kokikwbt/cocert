# CoCert

**Certifying Distribution Shifts Across Temporal Scales from Cumulative Histograms**

Can a distribution shift be established after the original timestamps have been discarded? CoCert (Common-split Certification) compares windows of different lengths around a time chosen by the user. Each checkpoint stores the running count in each bin. All comparisons must agree on how many readings in each bin precede the chosen time. CoCert can therefore certify a shift that independent comparisons miss.

## Try Figure 1

A MetroPT2 pressure trace contains 134 low readings and 471 other readings between 19:40 and 19:50. The two window pairs meet at 19:43. Each pair alone can explain the data with a difference of at most one percentage point in the fraction of low readings. No single split works for both pairs.

From the repository root, use Python 3.11 and [uv](https://docs.astral.sh/uv/) to solve this query and check its certificate.

```sh
uv sync --frozen
uv run --frozen cocert solve examples/metropt2.jsonl --epsilon 1/100 --output runs/metropt2.jsonl
uv run --frozen cocert verify examples/metropt2.jsonl runs/metropt2.jsonl --epsilon 1/100
```

Expect one `positive` answer. Use a new output path for each solve. To check the [bundled certificate](examples/metropt2-proof.jsonl) with Python alone, run the following command.

```sh
python3 -I -S scripts/verify_offline.py examples/metropt2.jsonl examples/metropt2-proof.jsonl --epsilon 1/100
```

## Reproduce the VLDB figures and tables

To rebuild **Figures 1–5 and Tables 1–6** from the bundled records, run the following commands in the repository root.

```sh
uv sync --frozen --extra figures
.venv/bin/python evaluation/vldb/render.py --out runs/published
```

Open `runs/published/figures/` for the seven PDF panels and `runs/published/tables/` for the LaTeX tables and numeric CSV files. The [evaluation guide](evaluation/vldb/README.md#figures-and-tables) maps each file to the paper. To verify the saved results with the Python standard library alone, run `python3 -I -S evaluation/vldb/evidence/reproduce.py --output runs/results.json`.

| Question | Published result |
| --- | --- |
| Q1 · Effectiveness | CoCert certified 37,563 shifts versus 26,640 for independent comparisons, a 41.0% increase. With three equal extensions the gain was 27.0% on the requests admitting all nine pairs. |
| Q2 · Verifiability | Checking 304,644 answers took 1.07 ms at the median and 4.13 ms at the 95th percentile. |
| Q3 · Scalability | CoCert answered 95.07% of requests without a solver. Under identical screening, P95 latency was 6.53 ms for CoCert and 60–77 ms for Adaptive LP. On the 81 inputs requiring a solver, the ratios of Adaptive LP to CoCert median times were 20.6× and 26.5×. |

The main comparison uses a total variation (TV) threshold of 0.1 and withholds the split total, the number of boundary readings before the comparison time. The speedups compare CoCert with Adaptive LP using Gurobi and HiGHS, respectively. Direct QP and CoCert had similar median times on the solver subset.

## Rerun from source data

The [complete workflow](evaluation/vldb/README.md#all-six-datasets) covers all six datasets, the matched window experiment, certificate checks, solver comparisons and independent sweeps of window pairs and bins. To try the pipeline offline after installation, build the Chicago and Eurostat workload from the dated source counts.

```sh
uv sync --frozen --extra archive --extra figures
.venv/bin/python evaluation/vldb/download_calendar.py data/calendar --snapshot
.venv/bin/python evaluation/vldb/run.py build --sources calendar --data data --catalog runs/calendar --require-match
.venv/bin/python evaluation/vldb/run.py run --catalog runs/calendar --out runs/trial --profile core --limit 2
.venv/bin/python evaluation/vldb/render.py --run runs/trial --out runs/trial-plots
```

This trial uses two inputs per scenario. The renderer reads only the selected run for empirical results and lists omitted plots in `manifest.json`. Use a new output directory for each command.

## Use CoCert

- [Query formats and answer semantics](docs/FORMATS.md)
- [Paper sections and source files](docs/PAPER_GUIDE.md)
- [Installation and tests](docs/DEPENDENCIES.md)
- [MIT license](LICENSE) and [data attribution](THIRD_PARTY.md)
