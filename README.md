# CoCert

**Certifying Distribution Shifts Across Temporal Scales from Cumulative Histograms**

Can a distribution shift be established after the original timestamps have been discarded? CoCert (Common-split Certification) compares windows of different lengths around a time chosen by the user. Every comparison must split the same interval of counts at that time. CoCert can therefore certify a shift that independent comparisons miss.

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

## Check the paper results

```sh
python3 -I -S evaluation/vldb/evidence/reproduce.py --output runs/results.json
```

This command verifies the Figure 1 certificate and recomputes the main results from saved counts and timings. It needs no solver or raw data.

| Question | Result |
| --- | --- |
| Q1 · Effectiveness | CoCert certified 37,563 shifts versus 26,640 for independent comparisons, a 41.0% increase. |
| Q2 · Verifiability | Checking 304,644 certificates took 1.07 ms at the median and 4.13 ms at the 95th percentile. |
| Q3 · Scalability | Across seven scenarios, median speedups over the fastest of four baselines ranged from 2.33× to 6.04× when only CoCert used screening. |

The main evaluation uses a total variation (TV) threshold of 0.1 and withholds the number of boundary readings before the comparison time. See the [evaluation guide](evaluation/vldb/README.md) for the records behind each figure and table, and the [data guide](docs/DATA.md) for the inputs required to repeat the measurements.

## Use CoCert

- [Query formats and answer semantics](docs/FORMATS.md)
- [Paper sections and source files](docs/PAPER_GUIDE.md)
- [Installation and tests](docs/DEPENDENCIES.md)
- [MIT license](LICENSE) and [data attribution](THIRD_PARTY.md)
