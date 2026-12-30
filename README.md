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

To reproduce **Tables 3–6** from the bundled records, run this command from the repository root with Python 3.11. It uses only the standard library. If you ran `uv sync` above, you can use `.venv/bin/python` in place of `python3`.

```sh
python3 -I -S evaluation/vldb/render.py --tables-only --out runs/paper-tables
```

Open `runs/paper-tables/tables/` for the LaTeX and CSV files. Table 3 describes each archive scenario. Table 4 compares recall with the split total withheld and supplied. Table 5 groups verification costs by answer type. Table 6 compares query latency with and without screening on the same inputs.

To rebuild **Figures 1–5 and Tables 1–6** together, install the plotting dependencies and run the renderer in a new directory.

```sh
uv sync --frozen --extra figures
.venv/bin/python evaluation/vldb/render.py --out runs/published
```

The [evaluation guide](evaluation/vldb/README.md#figures-and-tables) maps each file in `runs/published/` to the paper and explains the calculations. Both commands use the recorded timings. To measure performance on your machine, [rerun the experiments](#rerun-from-source-data).

## Results

Each request compares several window pairs at one time. When that time falls between checkpoints, the **split total** is the number of readings from the preceding checkpoint up to, but excluding, the comparison time. The main experiments withhold this count, allow fractional splits and use a total variation (TV) threshold of 0.1.

| Question | Published result |
| --- | --- |
| Q1 · Effectiveness | CoCert certified more shifts than independent comparisons in six scenarios and tied in the seventh. Recall rose by 0.95–15.80 percentage points with the split total withheld and by 2.23–11.59 points in the four scenarios that supplied it. |
| Q2 · Verifiability | The independent checker verified every returned certificate without a solver. Median times were 0.72 ms for a shift proved by one pair, 0.96 ms for a joint proof and 1.11 ms for a compatible split. |
| Q3 · Scalability | Under identical screening, the 95th-percentile latency was 6.53 ms for CoCert and 60–77 ms for Adaptive LP. On the 81 inputs that required a solver, the Adaptive LP medians were 20.6× (Gurobi) and 26.5× (HiGHS) the CoCert median. Direct QP and CoCert had similar medians. |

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
