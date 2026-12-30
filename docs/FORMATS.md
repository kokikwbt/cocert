# Queries and certificates

## From checkpoints to counts

A cumulative histogram `H(t)` counts readings strictly before `t` in fixed value bins. Counts accumulate over time within each bin. Subtracting two snapshots gives the counts in a half-open time interval. If counters reset, first reconstruct the cumulative counts by summing complete, disjoint interval histograms with the same bin boundaries. Snapshots on opposite sides of an unrecorded reset do not determine the missing counts.

Let `t−` and `t+` bracket the comparison time `τ`. For every window pair `k` choose outer checkpoints `L[k]` and `R[k]`. Each line in a query file contains the following fields.

| Field | Meaning |
| --- | --- |
| `query_id` | Request identifier. The pair `(dataset, query_id)` must be unique. |
| `dataset` | Optional dataset identifier. |
| `A[k]` | Left counts before the boundary interval, `H(t−) − H(L[k])`. |
| `B` | Boundary counts shared by all pairs, `H(t+) − H(t−)`. |
| `C[k]` | Right counts after the boundary interval, `H(R[k]) − H(t+)`. |

`A` and `C` each have K rows for K window pairs. All rows and `B` have M entries for the same M bins. Counts must be nonnegative. Each row of `A` and `C` must have positive sum. Use JSON integers or rational strings such as `"1/4"` for exact inputs. JSON floating-point values preserve their binary value. The CLI reads JSONL and gzip-compressed JSONL.

At a checkpoint, set `t− = t+ = τ` and pass a zero vector for `B`. Readings at `τ` belong to the right window.

## One split for all pairs

A split `x` assigns boundary counts to the time before `τ`, with `0 ≤ x[j] ≤ B[j]`. For every pair the completed histograms are `A[k] + x` and `C[k] + B − x`. Normalize each histogram separately. Total variation (TV) is half the sum of the absolute differences between corresponding bin proportions.

The **split total** `s = sum(x)` counts only the readings in `[t−, τ)`. In Table 2 a star subscript denotes a sum over bins. The two window sizes are `sum(A[k]) + s` and `sum(C[k]) + sum(B) − s`.

Omit `--totals` when it is unknown. Otherwise supply a separate file containing the same identifiers and a `total` field for each request. The solver ignores totals and reference labels embedded in query records.

```sh
uv run --frozen cocert solve examples/toy.jsonl --totals examples/toy-totals.jsonl --output runs/known.jsonl
python3 -I -S scripts/verify_offline.py examples/toy.jsonl runs/known.jsonl --totals examples/toy-totals.jsonl
```

Use the same `--epsilon` and `--totals` for solving and verification. The default TV threshold is `1/10`. [Figure 1](../examples/metropt2.jsonl) uses `1/100`.

## Read an answer

| `status` | Interpretation |
| --- | --- |
| `positive` | Every feasible split forces TV **above** the threshold in at least one pair. |
| `negative` | The proof gives one split with TV **at most** the threshold in every pair. The actual readings could still have shifted. |
| `undecided` | The computation produced no verified certificate. The `proof` field is null. |

The default model allows fractional counts. See [integer splits](INTEGER_DOMAIN.md) when readings are indivisible. In Python, `verify(proof, query, epsilon=..., total=...)` returns `True` for a verified positive and `False` for a verified negative. An invalid proof raises an exception.

The `stage` field identifies the decision path. `seconds` includes proposal, recovery and exact checks after normalization. Each solve writes a companion manifest and requires a fresh output path. `cocert benchmark` retains the first answer and all repetition timings. For custom readers, `cocert.queries.parse_rational` decodes fraction strings, including hexadecimal ratios for large values.

## Parquet input

The [archive adapter](../scripts/construct_queries.py) constructs queries for times **strictly between** consecutive checkpoints. For an exact checkpoint, use the zero-boundary JSONL representation above.

```sh
uv run --frozen --extra archive python scripts/construct_queries.py archive.parquet metadata.json requests.jsonl --output runs/constructed.jsonl.gz
```

Supply a Parquet file with integer `series_id`, increasing `point_id` and `clock`, and nondecreasing cumulative columns `b0` through `b(M−1)` per series. Metadata maps each series ID string to an object with `bins`. Each request supplies `request_id`, `series_id`, `dataset`, `unit`, `feature`, `cut_clock` and `outer_ids`. Each pair of outer point IDs must enclose both inner checkpoints. The adapter emits counts with the split total withheld.
