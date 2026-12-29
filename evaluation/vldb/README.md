# Check the VLDB results

Run this command from the repository root with Python 3.11. It checks the [MetroPT2 certificate](../../examples/metropt2-proof.jsonl) and computes the numbers behind the main tables and plots using only the standard library.

```sh
python3 -I -S evaluation/vldb/evidence/reproduce.py --output runs/results.json
```

The JSON report contains scenario counts, recall, threshold gains, verification costs and latency statistics. The records preserve measured times. Running the command on a different machine checks the same measurements.

## Q1 · Effectiveness

[Tables 3 and 4](../../expected/main-input-inventory.json) count requests. At TV 0.1 with the split total withheld, CoCert certified 37,563 shifts versus 26,640 for Separate. Of 112,154 shifts observed on a finer grid, the certified fraction rose from 23.75% to 33.49%. Eurostat has no finer reference. Every remaining reference positive admits a split below or at the threshold, including one case resolved separately after the solver returned `undecided`. This makes 33.49% the recall limit for these histograms under real-valued splits.

[Figure 3](evidence/thresholds.csv) compares six methods at 85 TV thresholds. CoCert exceeded Separate in 474 of 595 scenario–threshold combinations. Each arrow marks the largest **count difference** within a scenario, breaking ties at the lowest threshold. Its label gives the ratio of the two counts at that threshold.

## Q2 · Verifiability

[Table 5](evidence/verification.csv.gz) counts distinct inputs. The 310,560 requests reduce to 304,645 inputs and 304,644 verified answers. Two HydSys requests with certified shifts share one input. The checker verified each answer once, including the input digest and rational arithmetic, after loading and decoding the record.

The file records nanoseconds and JSON bytes per input. Sizes exclude the histograms and trailing newline. Exclude the single undecided row, then compute the median and nearest-rank 95th percentile over all answers. Divide by 1,000,000 for milliseconds or 1,024 for KiB. The [integer experiment](../../docs/INTEGER_DOMAIN.md) uses a separate population.

## Q3 · Scalability

- [Figure 4](evidence/latency.csv.gz) uses all 120 Eurostat inputs and 128 distinct inputs sampled without replacement in each other scenario (seed 20261222), giving 888 inputs per engine. CoCert uses Screen. The four baselines are Adaptive LP (HiGHS and Gurobi) and Symb-SMT (Z3 and cvc5), all without Screen. Count timeouts as 10,000 ms and interpolate the 95th percentile linearly. Divide the smallest baseline median by the CoCert median within each scenario.
- [Table 6](evidence/ablation.csv.gz) uses the same 888 inputs with Screen off and on. Take the median of three trials per input, then the median across inputs. Of the 888, 33 have an empty boundary, Screen resolves another 774 and 81 require a solver. All four methods use the same screening procedure in the On columns. The SOCP and direct QP use Clarabel.
- [Figure 5](evidence/scaling.csv.gz) varies the number of window pairs at 32 bins and the number of bins at eight pairs. The sweeps overlap at (8, 32). Each size has four groups of 16 inputs, covering both decisions with and without a solver. For each input, select the trial with the median total time and retain its stage times. Plot the medians over 16 inputs per size for shifts requiring Solve (`joint_shift`). The `proof_ms` column combines recovery and verification. The `positive_pairs` column counts nonzero weights in the first sweep.

## Scope of the replay

The package includes the query engine, example certificates, scenario summaries and timing records. The command checks the reported aggregates. It does not solve all 310,560 requests or repeat the timing runs. To run new queries, see [input construction](../../docs/FORMATS.md). Repeating the complete experiments requires the [source datasets and schedules](../../docs/DATA.md), full query and reference records, and the measurement drivers for cvc5, direct QP, shared screening and synthetic scaling.
