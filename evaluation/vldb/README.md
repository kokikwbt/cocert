# Run the VLDB experiments

All commands start in the CoCert repository root on macOS or Linux. Use Python 3.11 and [uv](https://docs.astral.sh/uv/). Keep assertions enabled. The [fresh runner](run.py) computes answers, proofs and timings from source observations. The [saved-results check](#check-the-published-measurements) reads the published measurements separately.

## Figures and tables

Use the bundled records to reproduce the paper on a machine without a commercial solver license. The renderer checks the record hashes, verifies the examples, computes the summaries and generates the plots in one command.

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
| Tables 3–4 | `checkpoint-data`, `grid-recall` | [Requests, references and decisions](../../expected/main-input-inventory.json) |
| Tables 5–6 | `grid-evidence`, `solver-ablation` | [Verification](evidence/verification.csv.gz) and [screening trials](evidence/ablation.csv.gz) |

Tables 1–2 describe the methods and symbols. Tables 3–6 are computed from records and exported as both CSV and LaTeX. The LaTeX fragments use the paper macros `\method` and `\Separate`, the included `notation.tex` and `table-references.bib`, and the packages `amsmath`, `amssymb` and `booktabs`. Table 6 refers to the Figure 4 label `fig:query-latency`. Generating the files requires no TeX installation.

A fresh render checks the completed run and its file hashes. A missing dataset, an unfinished threshold sweep or a reduced synthetic grid leaves the corresponding plot out of the output. The manifest gives the reason. A trial can use fewer engines or scenarios, and all numeric tables reflect that selection.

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

Expect 86 shifts versus 82 for Separate at TV 0.1. The two methods certify no shifts on Eurostat at this threshold.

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

[The builder](rerun/catalog.py) reconstructs checkpoints, applies the [window rules](../../docs/DATA.md) and deduplicates the ordered histograms within each scenario. It stores the finer reference and the optional total separately from the query. The reference never enters the solver. `catalog.json` reports eligibility counts, bin edges and a [fingerprint](input-fingerprints.json) for each scenario covering source keys, window masks, exact counts, totals and reference values. The complete paper workload has 310,560 requests and 304,645 distinct inputs.

This step also extracts the Figure 1 pressure trace (`metropt2.csv`) and reconstructs the two-bin query from MetroPT2 on 13 July 2022. The plot uses ten-minute checkpoints, while the main evaluation uses 750 readings per checkpoint. To run this example separately, use `.venv/bin/cocert solve runs/catalog/metropt2.jsonl --epsilon 1/100 --output runs/figure1.jsonl`.

### 3. Solve and measure

The complete comparison needs a working Gurobi license. Select the installation and profile together. The setup below runs all published methods.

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

The full run includes all five tasks. These commands isolate the additional experiments after the catalog build.

```sh
# Q1. Compare three and nine pairs on the same eligible requests.
.venv/bin/python evaluation/vldb/run.py run --catalog runs/catalog \
  --out runs/windows --tasks windows --workers 3
# Q3. Time the full stratified sample for Figure 4 and Table 6.
.venv/bin/python evaluation/vldb/run.py run --catalog runs/catalog \
  --out runs/engines --tasks q3 --profile paper --limit 128
# Q3. Run all 832 synthetic inputs and plot the two size sweeps.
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
| Table 5, integer checks | `verification.csv` records one isolated standard-library check per distinct answered input. `decisions.sqlite` preserves the original decision, any auxiliary split and the integer result for each eligible input and total. |
| Figure 4 | `latency.csv` includes the common sample (`sample=1`) and the remaining CoCert calls (`sample=0`). A watchdog timeout contributes 10,000 ms. |
| Table 6 | `ablation.csv` contains all three repetitions per input, engine and screening mode. `solver_subset` identifies the inputs that need Solve after screening. |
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

The JSON report contains scenario counts, recall, threshold gains, verification costs and latency statistics. The records preserve measured times. Running the command on a different machine checks the same measurements.

### Q1 · Effectiveness

[Tables 3 and 4](../../expected/main-input-inventory.json) count requests. At TV 0.1 with the split total withheld, CoCert certified 37,563 shifts versus 26,640 for Separate. Of 112,154 shifts observed on a finer grid, the certified fraction rose from 23.75% to 33.49%. Eurostat has no finer reference. Every remaining reference positive admits a split below or at the threshold, including one case resolved separately after the solver returned `undecided`. This makes 33.49% the recall limit for these histograms under real-valued splits.

[Figure 3](evidence/thresholds.csv) compares six methods at 85 TV thresholds. CoCert exceeded Separate in 474 of 595 scenario–threshold combinations. Each arrow marks the largest **count difference** within a scenario, breaking ties at the lowest threshold. Its label gives the ratio of the two counts at that threshold. At the Eurostat marker, 18 requests fall on weekly checkpoints and 102 fall between checkpoints. Separate certified 18 and two, respectively. CoCert certified all 120. The fresh report gives this breakdown under `q1.markers.Eurostat.by_time`.

The [matched window comparison](evidence/window-selection.csv) uses the 152,471 requests that admit all nine pairs. Each extension counts complete checkpoint intervals outside the boundary. At TV 0.1, with the split total withheld, the three choices (1,1), (2,2) and (4,4) yield 19,936 certifications versus 15,698 for Separate (+27.0%). On HydSys and OYICD these windows also have equal durations, and the counts are 7,007 versus 5,532 (+26.7%). All nine pairs yield 25,974 versus 18,140 (+43.2%). Adding pairs also changes the set of qualifying shifts, so the difference does not isolate asymmetry.

The [case studies](evidence/case-studies.json) retain the HydSys bin constraints and the OYICD-LE boundary example. The checker computes the TV excess of the numerical proposal and verifies the separate compatible split at equality. The original response remains `undecided`. The saved report checks these examples and the aggregate counts. A fresh Q1 run solves the individual queries.

### Q2 · Verifiability

[Table 5](evidence/verification.csv.gz) counts distinct inputs. The 310,560 requests reduce to 304,645 inputs and 304,644 verified answers. Two HydSys requests with certified shifts share one input. The checker verified each answer once, including the input digest and rational arithmetic, after loading and decoding the record.

The `positive_pairs` field counts nonzero certificate weights for shifts proved only jointly. The fresh checker drops zero-weight pairs and rechecks the reduced proof. Two pairs sufficed for 8,682 of 10,923 such answers. The file records nanoseconds and JSON bytes per input. Sizes exclude the histograms and trailing newline. Exclude the single undecided row, then compute the median and nearest-rank 95th percentile over all answers. Divide by 1,000,000 for milliseconds or 1,024 for KiB. The [integer experiment](../../docs/INTEGER_DOMAIN.md) uses a separate population.

### Q3 · Scalability

- [Figure 4](evidence/latency.csv.gz) uses all 120 Eurostat inputs and 128 distinct inputs sampled without replacement in each other scenario (seed 20261222), giving 888 inputs per engine. CoCert uses Screen. The four baselines are Adaptive LP (HiGHS and Gurobi) and Symb-SMT (Z3 and cvc5), all without Screen. Count timeouts as 10,000 ms and interpolate the 95th percentile linearly. Divide the smallest baseline median by the CoCert median within each scenario. The published ratios range from 2.33× to 6.04×. This comparison includes the benefit of screening.
- [Table 6](evidence/ablation.csv.gz) uses the same 888 inputs with Screen off and on. Take the median of three trials per input, then the median across inputs. Of the 888, 33 have an empty boundary, Screen resolves another 774 and 81 require a solver. All four methods use the same screening procedure in the On columns. The SOCP and direct QP use Clarabel. With Screen on, compute the full-sample P95 by linear interpolation over input medians. For the 81 solver inputs, divide each Adaptive LP median by the CoCert median (20.6× with Gurobi, 26.5× with HiGHS). CoCert and direct QP took 4.07 and 3.99 ms at the median.
- [Figure 5](evidence/scaling.csv.gz) varies the number of window pairs at 32 bins and the number of bins at eight pairs. The sweeps overlap at (8, 32). Each size has four groups of 16 inputs, covering both decisions with and without a solver. For each input, select the trial with the median total time and retain its stage times. Plot the medians over 16 inputs per size for shifts requiring Solve (`joint_shift`). The `proof_ms` column combines recovery and verification. Multiply the median nonzero weight count (`positive_pairs`) by the bin count to obtain the number of weighted terms. The saved counts cover the pair sweep and both 4,096-cell endpoints. These endpoints involve 384 and 4,096 weighted terms. A fresh run records the counts for all joint shifts.
