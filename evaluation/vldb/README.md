# Run the VLDB experiments

All commands start in the CoCert repository root on macOS or Linux. Use Python 3.11. For plots or fresh measurements, install [uv](https://docs.astral.sh/uv/). Keep assertions enabled. The [fresh runner](run.py) computes answers, proofs and timings from source observations. The [saved-results check](#check-the-published-measurements) reads the published measurements separately.

## Figures and tables

To generate the tables from the bundled records, run the following command with Python 3.11. The standard library suffices. The renderer checks the hashes, verifies the examples and computes the numeric rows without a solver or a TeX installation.

```sh
python3 -I -S evaluation/vldb/render.py --tables-only --out runs/paper-tables
```

To include Figures 1–5, install Matplotlib and use a separate output directory.

```sh
uv sync --frozen --extra figures
.venv/bin/python evaluation/vldb/render.py --out runs/published
```

Use `--run runs/paper` to render a [fresh experiment](#all-six-datasets) instead. Each output directory contains `results.json`, an inventory with file hashes in `manifest.json`, and the following files.

| Paper | Files under `figures/` or `tables/` | Source |
| --- | --- | --- |
| Figure 1 | `event-archive.pdf`, `event-shared-regions.pdf` | [TP3 readings](evidence/metropt2.csv.gz) and the [exact TV calculation](publication/preview.py) |
| Figure 2 | `shared-completion-windows.pdf`, `shared-completion-allocation.pdf` | [Window geometry and execution stages](publication/method.py) |
| Figure 3 | `threshold-gains.pdf` | [Threshold counts](evidence/thresholds.csv) |
| Figure 4 | `query-latency-grid.pdf` | [Single-run engine timings](evidence/latency.csv.gz) |
| Figure 5 | `query-scaling.pdf` | [Repeated stage timings](evidence/scaling.csv.gz) |
| Tables 1–2 | `table-methods.tex`, `table-notation.tex` | [Method capabilities and notation](publication/tables.json) |
| Table 3 | `checkpoint-data` | [Request counts, distinct inputs and finer references](../../expected/main-input-inventory.json) |
| Table 4 | `grid-recall` | [Decisions with split totals withheld and supplied](../../expected/main-input-inventory.json) |
| Table 5 | `grid-evidence` | [Time and size per verified answer](evidence/verification.csv.gz) |
| Table 6 | `solver-ablation` | [Paired trials with and without Screen](evidence/ablation.csv.gz) |

Tables 1–2 describe the methods and notation. For each of Tables 3–6, open `tables/<name>.tex` for the typeset fragment and `tables/<name>.csv` for the numeric rows before display rounding. Missing values appear as dashes in LaTeX and empty CSV fields. Table 4 uses `separate_pct`, `cocert_pct` and `gain_pp` for the withheld condition and the same fields prefixed with `known_` for the supplied condition.

The fragments use the paper macros `\method` and `\Separate`, the included `notation.tex` and `table-references.bib`, and the packages `amsmath`, `amssymb` and `booktabs`. Table 6 refers to the Figure 4 label `fig:query-latency`. The [table tests](../../tests/test_vldb_publication.py) compare the four generated LaTeX files with the SHA-256 digests of the manuscript fragments.

For a new run, the renderer checks the file hashes and lists omitted figures in `manifest.json`. Figure 2 is always drawn when plotting is enabled. Figure 1 needs the MetroPT2 trace, Figure 3 a fully resolved threshold sweep, Figure 4 the Q3 engine timings and Figure 5 all 13 synthetic sizes. Figures 3–4 can show a subset of scenarios. Table 4 includes only scenarios with reference positives and is omitted if none qualify.

## A first run without credentials

The [source snapshot](calendar-counts.json.gz) contains Chicago daily counts and Eurostat weekly counts from 24 November 2026. The following commands construct all 648 reporting-date requests, solve two inputs per scenario, verify their certificates, time CoCert and the numerical baselines and exercise the synthetic sweeps.

```sh
uv sync --frozen --extra archive
.venv/bin/python evaluation/vldb/download_calendar.py data/calendar --snapshot
.venv/bin/python evaluation/vldb/run.py build --sources calendar --data data \
  --catalog runs/calendar --require-match
.venv/bin/python evaluation/vldb/run.py run --catalog runs/calendar \
  --out runs/trial --profile core --limit 2
```

Read `runs/trial/results.json`. The trial tests the pipeline. Its input count, method set and timing distributions differ from the full experiment. To solve and verify all 648 requests, run the following command.

```sh
.venv/bin/python evaluation/vldb/run.py run --catalog runs/calendar \
  --out runs/calendar-evaluation --tasks q1 q2
```

At TV 0.1, expect 86 certified shifts on Chicago Crimes versus 82 for Separate. Neither method certifies a shift on Eurostat at this threshold.

## All six datasets

### 1. Prepare the records

Use the calendar folder from the first run, or create it with `download_calendar.py data/calendar --snapshot`. For current provider data, see [live downloads](#live-downloads). The four sensor datasets occupy several gigabytes and remain on your machine. Allow room for downloads, extracted files, exports, the SQLite catalogs and proof records. Plan for hours on a laptop for all measurements.

Use [PdMData](https://github.com/kokikwbt/predictive-maintenance/tree/9a20d556d2f3af3b69155b32df5b666b0c34081c) in its own Python 3.14 environment. Configure [Kaggle authentication](https://www.kaggle.com/docs/api) for OYICD. If you already have a configured PdMData checkout and its source files, set `PDM` to its absolute path and run the export command only.

```sh
git clone https://github.com/kokikwbt/predictive-maintenance.git ../predictive-maintenance
PDM=$(cd ../predictive-maintenance && pwd)
git -C "$PDM" checkout --detach 9a20d556d2f3af3b69155b32df5b666b0c34081c
(
  set -e
  cd "$PDM"
  uv sync --locked --no-default-groups
  for source in hydsys metropt2 scania_x oyicd
  do
    uv run --locked --no-default-groups python scripts/download.py "$source"
  done
)
"$PDM/.venv/bin/python" evaluation/vldb/export_sensors.py data
```

[The exporter](export_sensors.py) reads the configured PdMData root, checks the source layout and records SHA-256 hashes of the original files and exports. It loads no fault labels. To use one sensor dataset, add, for example, `--sources hydsys` to the export and build commands. Each export requires an unused destination for that source.

### 2. Build and validate the workload

```sh
uv sync --frozen --extra archive
.venv/bin/python evaluation/vldb/run.py build --data data \
  --catalog runs/catalog --require-match
```

[The builder](rerun/catalog.py) reconstructs checkpoints, applies the [window rules](../../docs/DATA.md) and deduplicates the ordered histograms within each scenario. It stores the finer reference and the optional total separately from the query. The reference never enters the solver. `catalog.json` reports eligibility counts, bin edges and a [fingerprint](input-fingerprints.json) for each scenario covering source keys, window masks, exact counts, totals and reference values. Compare each scenario with the [workload inventory](../../docs/DATA.md).

This step also extracts the Figure 1 pressure trace (`metropt2.csv`) and reconstructs the two-bin query from MetroPT2 on 13 July 2022. The plot uses ten-minute checkpoints, while the main evaluation uses 750 readings per checkpoint. To run this example separately, use `.venv/bin/cocert solve runs/catalog/metropt2.jsonl --epsilon 1/100 --output runs/figure1.jsonl`.

### 3. Solve and measure

The complete comparison needs a working Gurobi license. Select the installation and profile together. The commands below run all five engines in Figure 4.

```sh
uv sync --frozen --extra benchmark --extra commercial --extra figures
.venv/bin/python evaluation/vldb/run.py run --catalog runs/catalog \
  --out runs/paper --profile paper --workers 3
.venv/bin/python evaluation/vldb/render.py --run runs/paper --out runs/paper-plots
```

| Profile | Options for `uv sync --frozen` | Q3 comparison |
| --- | --- | --- |
| `paper` | `--extra benchmark --extra commercial` | CoCert, Adaptive LP with HiGHS and Gurobi, Symb-SMT with Z3 and cvc5 |
| `open` | `--extra benchmark` | Same comparison except Gurobi |
| `core` | `--extra archive` | CoCert and Adaptive LP with HiGHS |

Add `--extra figures` to any profile to render plots. All profiles include the direct Clarabel QP in the screening experiment. A reduced profile changes the available competitors for the speedup calculation. Q1, Q2 and the synthetic sweeps need no commercial solver.

The full run includes all five tasks. To regenerate the four empirical tables from source observations without plotting, run Q1–Q3 after the catalog build. Q1 includes the integer experiment. The matched window comparison and synthetic sweep are separate tasks.

```sh
uv sync --frozen --extra benchmark --extra commercial
.venv/bin/python evaluation/vldb/run.py run --catalog runs/catalog \
  --tasks q1 q2 q3 --profile paper --out runs/measured
.venv/bin/python -I -S evaluation/vldb/render.py --run runs/measured \
  --tables-only --out runs/measured-tables
```

For a license-free trial, use `--extra archive` and `--profile core --limit 24`. This omits the Gurobi row and limits each scenario to 24 sampled inputs. Fresh timings and the number of inputs reaching Solve can differ from those in the paper.

To run individual comparisons, use the following commands.

```sh
# Q1. Compare three and nine pairs on the same eligible requests.
.venv/bin/python evaluation/vldb/run.py run --catalog runs/catalog \
  --out runs/windows --tasks windows --workers 3
# Q3. Time the full stratified sample for Figure 4 and Table 6.
.venv/bin/python evaluation/vldb/run.py run --catalog runs/catalog \
  --out runs/engines --tasks q3 --profile paper --limit 128
# Q3. Run all 832 synthetic inputs and plot the two size sweeps.
uv sync --frozen --extra figures
.venv/bin/python evaluation/vldb/run.py run --tasks scale --out runs/scale
.venv/bin/python evaluation/vldb/render.py --run runs/scale --out runs/scale-plots
```

- `--tasks q1 q2` solves and verifies real inputs. Add `windows` to reuse the nine-pair decisions in the extension comparison. Run `windows` alone to solve both selections independently of the threshold sweep. `--tasks q3` also computes Q1 to check the measured answers. `--tasks scale` generates the synthetic inputs and needs no catalog.
- `--limit N` takes the first `N` members of the seeded sample per scenario, up to 128 or the population size. It omits the remaining CoCert timings and runs one seed at three synthetic sizes. Omit this option for full experiments.
- Use a new output directory for each run. To resume an interrupted measurement, repeat the same command with `--resume`. The runner checks the catalog, code, settings and completed files. It resumes committed Q1 batches and restarts unfinished timing stages. Q1 and the matched window comparison use `--workers`. Timed calls run sequentially with one numerical thread per library.

### 4. Read the new results

`run.json` records the invocation, environment, source hashes, sample IDs and completed stages. `results.json` reports the computed metrics. Compare decisions and coverage before interpreting machine-dependent times. A single input can serve several requests.

| Paper result | Fresh files and scope |
| --- | --- |
| Tables 3–4, Figure 3 | `catalog.sqlite`, `decisions.sqlite` and `thresholds.csv`. Count requests. `cocert_upper` bounds the count if thresholds remain unresolved. |
| Q1, matched windows | `window-selection.csv` groups paired decisions by scenario and records both request and distinct input counts. |
| Q1, integer constraints | `decisions.sqlite` preserves the original decision, any auxiliary split and the integer result for each eligible input and total. |
| Table 5 | `verification.csv` records one isolated standard-library check per distinct answered input. |
| Figure 4 | `latency.csv` includes the common sample (`sample=1`) and the remaining CoCert calls (`sample=0`). A watchdog timeout contributes 10,000 ms. |
| Table 6 | `ablation.csv` contains all three repetitions per input, engine and screening mode. `solver_subset` identifies the inputs that reached Solve with Screen enabled. |
| Figure 5 | `fixtures.json` and `scaling.csv` record the synthetic queries by seed and digest, exact expected values and stage times. Use `backend=socp` and `case=joint_shift` for the plotted curves. |

## Live downloads

The [downloader](download_calendar.py) queries the Chicago and Eurostat APIs directly. Source corrections can change the counts while preserving the number of queries. Run this path in a separate directory. The builder reports differences from the dated inputs in `matches_paper`. Add `--require-match` to reject a mismatch.

```sh
.venv/bin/python evaluation/vldb/download_calendar.py data/live/calendar
.venv/bin/python evaluation/vldb/run.py build --sources calendar \
  --data data/live --catalog runs/live
```

To use the system TLS trust store, append `--curl` to the download command. Interrupted downloads reuse the files already present until the manifest is complete. Keep completed snapshots in separate directories.

## Check the published measurements

Run this command from the repository root with Python 3.11. It checks the [MetroPT2 certificate](../../examples/metropt2-proof.jsonl) and computes the numbers behind the main tables and plots using only the standard library.

```sh
python3 -I -S evaluation/vldb/evidence/reproduce.py --output runs/results.json
```

Read `q1.scenarios` for scenario counts and recall, `q2.table_5` for the three answer types and `q3.table_6` for the matched timings. Both the renderer and the standalone check use the recorded measurements.

### Q1 · Effectiveness

[Table 3](../../expected/main-input-inventory.json) counts a request once regardless of how many window pairs exceed TV 0.1. Requests with identical ordered histograms within a scenario share one distinct input. The last column counts requests whose finer records show a shift. Eurostat has no finer reference, so Table 4 omits it.

Table 4 divides the certified count for each method by the reference positives for the same scenario. The gain in percentage points is `100 * (CoCert - Separate) / reference_positives`. For example, on HydSys-PS6 the withheld gain is `100 * (7793 - 4872) / 18482 = 15.80` after rounding. Subtracting the displayed recalls would give 15.81. The same denominator applies when both methods receive the split total. The four scenarios with known totals are HydSys-PS6, MetroPT2, OYICD-FS and OYICD-LE.

With the total withheld, CoCert certified more shifts in six scenarios and tied on Eurostat. Recall gains ranged from 0.95 to 15.80 percentage points. Every remaining reference positive admits a common split within the threshold, including one OYICD-LE input checked separately at equality. The resulting per-scenario recall is the ceiling under fractional splits. Supplying the total yielded gains over Separate of 2.23–11.59 points on the four eligible scenarios.

[Figure 3](evidence/thresholds.csv) compares six methods at 85 TV thresholds. Each arrow marks the largest **count difference** within its scenario, breaking ties at the lowest threshold. Its label gives the ratio of the two counts at that threshold. At the Eurostat marker, 18 requests fall on weekly checkpoints and 102 fall between checkpoints. Separate certified 18 and two, respectively. CoCert certified all 120. The fresh report gives this breakdown under `q1.markers.Eurostat.by_time`.

The [matched window comparison](evidence/window-selection.csv) uses the requests in the *All nine pairs* column of Table 3. Each extension counts complete checkpoint intervals outside the boundary. For HydSys-PS6, the three pairs (1,1), (2,2) and (4,4) give 3,443 certifications versus 2,371 for Separate. The same requests with all nine pairs give 5,539 versus 3,381. Adding pairs changes which shifts qualify, so this comparison cannot isolate asymmetry. See [integer constraints](../../docs/INTEGER_DOMAIN.md) for the separate experiment on whole readings.

The [case studies](evidence/case-studies.json) retain the HydSys bin constraints and the OYICD-LE boundary example. The checker computes the TV excess of the numerical proposal and verifies the separate compatible split at equality. The original response remains `undecided`. The saved report checks these examples and the aggregate counts. A fresh Q1 run solves the individual queries.

### Q2 · Verifiability

[Table 5](evidence/verification.csv.gz) counts each answered input once. A shift belongs to the single-pair group if Separate also certifies it, regardless of the proof stored by CoCert. The joint group contains the remaining certified shifts. The third group contains compatible splits. The checker verifies the input digest and the rational proof after loading and decoding the record.

Within each group, compute the median and nearest-rank 95th percentile. Convert nanoseconds to milliseconds and divide JSON bytes by 1,024 for KiB. Sizes exclude the histograms and trailing newline. Median verification times were 0.72 ms when one pair sufficed, 0.96 ms when joint comparison was necessary and 1.11 ms for a compatible split.

The `positive_pairs` field counts nonzero certificate weights for shifts proved only jointly. The fresh checker drops zero-weight pairs and rechecks the reduced proof. Two pairs sufficed for 8,682 of 10,923 joint answers (79.5%).

### Q3 · Scalability

Across the individual scenarios, CoCert answered 74.53–99.17% of requests without a solver. On OYICD-LE, Screen accounted for 52 of the 961 additional certifications and Solve for 909.

- [Figure 4](evidence/latency.csv.gz) uses all 120 Eurostat inputs and 128 distinct inputs sampled without replacement in each other scenario (seed 20261222), giving 888 inputs per engine. CoCert uses Screen. The four baselines are Adaptive LP (HiGHS and Gurobi) and Symb-SMT (Z3 and cvc5), all without Screen. Count timeouts as 10,000 ms and interpolate the 95th percentile linearly. Divide the smallest baseline median by the CoCert median within each scenario. The ratios in Figure 4 range from 2.33× to 6.04×. This comparison includes the benefit of screening.
- [Table 6](evidence/ablation.csv.gz) uses the same inputs with Screen off and on. The switch covers InitialScreen, Refine and PairScreen (Algorithm 1, lines 6–8). Empty boundaries are handled directly in both modes. Take the median of three trials per input, then the median across inputs. Both modes use the same solver subset, defined by the 81 inputs that reached Solve **with Screen on**. The direct check resolved 33 inputs and Screen resolved 774. All four methods use the same screening procedure in the On columns. The SOCP and direct QP use Clarabel. With Screen on, compute the full-sample P95 by linear interpolation over input medians. For the 81 solver inputs, divide each Adaptive LP median by the CoCert median (20.6× with Gurobi, 26.5× with HiGHS). CoCert and direct QP took 4.07 and 3.99 ms at the median.
- [Figure 5](evidence/scaling.csv.gz) varies the number of window pairs at 32 bins and the number of bins at eight pairs. The sweeps overlap at (8, 32). Each size has four groups of 16 inputs, covering both decisions with and without a solver. For each input, select the trial with the median total time and retain its stage times. Plot the medians over 16 inputs per size for shifts that reached Solve (`joint_shift`). The `proof_ms` column combines recovery and verification. Multiply the median nonzero weight count (`positive_pairs`) by the bin count to obtain the number of weighted terms. The saved counts cover the pair sweep and both 4,096-cell endpoints. These endpoints involve 384 and 4,096 weighted terms. A fresh run records the counts for all joint shifts.
