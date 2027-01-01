# From the paper to the code

A query asks whether **every** split of the boundary counts makes total variation (TV) exceed the threshold in **at least one** window pair. The pair that exceeds the threshold can depend on the split. The user chooses the comparison time. CoCert certifies an empirical shift and does not diagnose a fault.

## Query execution

The [Figure 1 example](../examples/metropt2.jsonl) compares two pairs of windows. The [input format](FORMATS.md) maps Problem 1 to [`Engine.query`](../src/cocert/api.py). Figure 2 and Algorithm 1 organize the computation into three stages.

| Stage | What it does | Implementation |
| --- | --- | --- |
| Screen | For an unknown split total, InitialScreen tests common splits and tangent bounds. Refine checks each pair separately. PairScreen looks for conflicting requirements between pairs. | [InitialScreen and PairScreen](../src/cocert/_screen.py), [Refine](../src/cocert/_histogram.py), [exact single-pair checks](../src/cocert/_split.py) |
| Solve | For unresolved queries, use one three-dimensional second-order cone for all pairs. A supplied split total fixes the denominators and gives a linear program. | [SOCP in Theorem 2](../src/cocert/backends/conic.py), [fixed-total LP](../src/cocert/backends/fixed.py) |
| Verify | Recover a rational split or a lower bound and check it against the original counts. An unresolved recovery returns `undecided`. | [Recovery](../src/cocert/_certificate.py), [fixed-total certificates](../src/cocert/backends/fixed_certificates.py), [verification in Theorem 3](../src/cocert/verification.py) |

An empty boundary fixes the split. A threshold of at least one admits every split. Otherwise, the engine follows the [execution policy](../execution-policy.json) below. Tolerances guide the search for candidates. Only an exact check can establish an answer.

### Screening in Algorithm 1

For a supplied split total, FixedScreen checks the individual minima, their minimizing splits and a proportional split before invoking the LP. For an unknown total, [Screen](../src/cocert/_screen.py) runs the following tests, stopping at the first candidate.

1. **InitialScreen, line 6.** Try the midpoint `B/2`. Use the same point to form a tangent for each pair in Equation (7), with unit weight on that pair, `s0 = sum(B)/2` and the sign of each residual as its slope (`+1` at zero). Check the largest lower bound. Then try `0`, `B/4`, `3B/4` and `B`.
2. **Refine, line 7.** Visit pairs in decreasing order of their midpoint bounds, breaking ties by input order. A large minimum TV yields a candidate for a shift. Otherwise, test the minimizing split against all pairs.
3. **PairScreen, line 8.** Combine the midpoint tangents of the five highest-ranked pairs, using all pairs if fewer are available. Test at most ten combinations in lexicographic rank order. Failure to find a positive bound leaves the joint query open.

The unknown-total screen uses a margin of `1e-8`. For a split, the largest TV must fall below `epsilon - 1e-8`. For a shift, a single-pair minimum must exceed `epsilon + 1e-8`, or a tangent bound must exceed `1e-8` in scaled-excess units. The checker uses the original threshold, including equality for a compatible split.

### Scaling and certificate recovery

The [SOCP backend](../src/cocert/backends/conic.py) divides all counts by the boundary total to assemble the problem and restores the original units for the proposed split. A very unequal pair of window sizes can make the scaled excess in Equation (5) small despite a substantial TV difference. For pair $k$, let $A$, $B$ and $C$ denote the sums of the known left, boundary and known right counts, and let $W=A+B+C$. The minimum of the concave product of the two window fractions occurs at an endpoint. We therefore divide the scaled excess by

$$
\mu_k=\min_{0\le s\le B}a_k(s)(1-a_k(s))
     =\frac{\min\{A(C+B),(A+B)C\}}{W^2}>0.
$$

Each row preserves the sign of its excess. The scaled problem can have a different optimum, but the threshold decision is unchanged. Clarabel uses one thread and absolute gap, relative gap and feasibility tolerances of `1e-10`.

Let $y_k$ be the nonnegative part of the multiplier of the upper bound on the scaled excess, and let $z^+_{kj}$ and $z^-_{kj}$ be the multipliers of the two absolute-value inequalities. To obtain the coefficients of Theorem 3, the backend normalizes the weights $y_k/\mu_k$ to sum to one when their sum is positive. It computes the slopes as $2(z^+_{kj}-z^-_{kj})/y_k$ for $y_k>10^{-12}$, sets the remaining slopes to zero and clips the results to $[-1,1]$.

[Recovery](../src/cocert/_certificate.py) converts these candidates to rational numbers. The [checker](../src/cocert/verification.py) verifies the split or recomputes the bound from the original counts. If recovery and the permitted retries fail, the result is `undecided`. For the OYICD-LE example in Section 6.3.2, [the saved query and witness](../evaluation/vldb/evidence/case-studies.json) give the separate exact check for input 44667. The split $(23,17,20,4,5,12,14,33)/2$ attains TV $1/10$ in two pairs and less in the other seven. This check leaves the timed answer unchanged.

## Why sharing matters

Run the nested example from Proposition 1 in the repository root.

```sh
uv run --frozen cocert compare examples/sharing-gap.jsonl --output runs/comparison.jsonl
cat runs/comparison.jsonl
```

Each pair separately admits TV zero, so `bounds.separate` is `"0"`. The two pairs require incompatible splits. At the default threshold of 0.1, `certified.separate` is `false` and `certified.cocert` is `true`.

## Experiment outputs

The [table renderer](../evaluation/vldb/publication/tables.py) uses the same calculations for saved records and new measurements. [Table 3](DATA.md) defines the workload. In Q1, Table 4 compares independent decisions and common splits under both split-total conditions. Q1 also tests [matched window selections](../evaluation/vldb/rerun/windows.py) and [integer splits](INTEGER_DOMAIN.md). Q2 [checks certificates](../evaluation/vldb/check_packets.py) using exact arithmetic and reports costs by answer type in Table 5. Q3 compares [engines under identical screening](../evaluation/vldb/rerun/benchmark.py) in Table 6 and measures [scaling in the two input dimensions](../evaluation/vldb/rerun/scaling.py) in Figure 5.

## Further reading

- [Rerun Q1–Q3 or check saved results](../evaluation/vldb/README.md) · [Comparison methods](RECENT_BASELINES.md)
- [Integer splits and Proposition 5](INTEGER_DOMAIN.md) · [Optional pair-specific thresholds](SAMPLING.md)
- [File index](../paper-map.json) · [Implementation tests](../tests/)
