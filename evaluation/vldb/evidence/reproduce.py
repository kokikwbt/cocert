"""Verify the Figure 1 certificate and aggregate the saved VLDB measurements."""

import argparse
import csv
import gzip
import hashlib
import json
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import groupby
from pathlib import Path
from statistics import median, quantiles

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
from rerun import report, windows  # noqa: E402


def rows(name):
    path = HERE / name
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


def check_files():
    for name, digest in json.loads((HERE / "checksums.json").read_text()).items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Record checksum mismatch: {name}")


def figure_one(checker):
    sys.path.insert(0, str(checker.resolve() / "src"))
    from cocert.io import indexed, replay
    from cocert.io import rows as records

    query = indexed(ROOT / "examples/metropt2.jsonl")
    proof = records(ROOT / "examples/metropt2-proof.jsonl")
    result = replay(proof, query, epsilon="1/100")
    assert result == dict(queries=1, positive=1, negative=0, undecided=0)
    return result


def recall(counts, positives):
    return {k: round(100 * n / positives, 2) for k, n in counts.items()}


def effectiveness(scenarios):
    """Tables 3–4 and Figure 3 count requests, including repeated inputs."""
    counts, gains, at_threshold = Counter(), Counter(), Counter()
    reference_status = Counter()
    references = 0
    curves = defaultdict(dict)
    for row in rows("thresholds.csv"):
        name = row.pop("scenario")
        epsilon = Fraction(row.pop("epsilon"))
        assert name in scenarios and epsilon not in curves[name]
        curves[name][epsilon] = {k: int(v) for k, v in row.items()}

    report = {}
    for name, info in scenarios.items():
        curve = curves[name]
        assert len(curve) == 85
        main = info["without_total"]
        assert all(curve[Fraction(1, 10)][k] == v for k, v in main.items())
        counts.update(main)
        at_threshold.update(curve[Fraction(1, 10)])
        entry = dict(info)
        positives = info["reference_positives"]
        if positives is not None:
            statuses = Counter(info["reference_status"])
            assert statuses.total() == positives and statuses["positive"] == main["cocert"]
            reference_status.update(statuses)
            references += positives
            entry["recall_pct"] = recall(main, positives)
            if "with_total" in info:
                entry["recall_with_total_pct"] = recall(info["with_total"], positives)
        else:
            assert sum(main.values()) == 0
        for epsilon, point in curve.items():
            assert 0 <= point["separate"] <= point["cocert"] <= info["requests"]
            assert all(
                point[k] <= point["separate"]
                for k in ("audb", "audb_plus", "density_band", "interval_tv")
            )
            gains[epsilon] += int(point["cocert"] > point["separate"])
        # An ascending scan selects the first threshold in a tie.
        best = max(sorted(curve), key=lambda t: curve[t]["cocert"] - curve[t]["separate"])
        point = curve[best]
        entry["figure_3"] = dict(
            epsilon=float(best), **point, ratio=point["cocert"] / point["separate"]
        )
        if name == "Eurostat":
            dates = info["marker_by_time"]
            assert Fraction(dates["epsilon"]) == best
            at, inside = dates["at_checkpoint"], dates["between_checkpoints"]
            assert at["requests"] + inside["requests"] == info["requests"]
            assert all(at[k] + inside[k] == point[k] for k in ("separate", "cocert"))
        report[name] = entry

    n = sum(row["requests"] for row in scenarios.values())
    distinct = sum(row["distinct"] for row in scenarios.values())
    assert (n, distinct, references) == (310560, 304645, 112154)
    assert (len(scenarios), len(gains), sum(gains.values())) == (7, 85, 474)
    assert (counts["separate"], counts["cocert"]) == (26640, 37563)
    matched = windows.summarize(rows("window-selection.csv"))
    assert {k: r["requests"] for k, r in matched["scenarios"].items()} == {
        k: r["nine_pairs"] for k, r in scenarios.items()
    }
    m = matched["overall"]
    assert (m["requests"], m["separate3"], m["cocert3"], m["separate9"], m["cocert9"]) == (
        152471,
        15698,
        19936,
        18140,
        25974,
    )
    duration = matched["equal_duration"]
    assert (duration["separate3"], duration["cocert3"]) == (5532, 7007)
    scheduled = [r for r in scenarios.values() if "with_total" in r]
    reference = sum(r["reference_positives"] for r in scheduled)
    supplied = sum((Counter(r["with_total"]) for r in scheduled), Counter())
    withheld = sum((Counter(r["without_total"]) for r in scheduled), Counter())
    schedule = dict(
        reference_positives=reference,
        with_total=recall(supplied, reference),
        without_total=recall(withheld, reference),
        requires_total_and_sharing=sum(r["requires_total_and_sharing"] for r in scheduled),
    )
    assert reference == 38142 and schedule["requires_total_and_sharing"] == 297
    streak = max(
        sum(1 for _ in chunk)
        for full, chunk in groupby(sorted(gains), lambda e: gains[e] == len(scenarios))
        if full
    )
    assert streak == 39 and sum(v > 0 for v in gains.values()) == 82
    assert (at_threshold["audb"], at_threshold["audb_plus"]) == (4677, 10500)
    assert reference_status == dict(positive=37563, negative=74590, undecided=1)
    schedule["additional_shifts"] = supplied["cocert"] - supplied["separate"]
    return dict(
        requests=n,
        distinct=distinct,
        reference_positives=references,
        longest_all_scenario_streak=streak,
        window_selection=matched,
        schedule=schedule,
        reference_status=dict(reference_status),
        counts_at_threshold=dict(at_threshold),
        certified=dict(counts),
        recall_pct=recall(counts, references),
        gain_pct=round(100 * (counts["cocert"] / counts["separate"] - 1), 1),
        thresholds_with_gain=sum(v > 0 for v in gains.values()),
        scenario_threshold_gains=sum(gains.values()),
        scenarios=report,
    )


def verification(scenarios):
    """Table 5 uses one measurement per answered input and nearest-rank P95."""
    groups = defaultdict(list)
    seen = set()
    pairs = Counter()
    unresolved = []
    for row in rows("verification.csv.gz"):
        if row["group"] == "shared":
            pairs[int(row["positive_pairs"])] += 1
        assert row["id"] not in seen
        seen.add(row["id"])
        ns, size = int(row["ns"]), int(row["bytes"])
        if row["group"] == "undecided":
            unresolved.append(int(row["id"]))
            assert ns == size == 0
            continue
        assert min(ns, size) > 0
        groups[row["group"]].append((ns, size))
        groups["overall"].append((ns, size))

    assert len(seen) == sum(x["distinct"] for x in scenarios.values())
    stats = {}
    for name, values in groups.items():
        n = len(values)
        index = (95 * n + 99) // 100 - 1
        ns = sorted(r[0] for r in values)
        sizes = sorted(r[1] for r in values)
        stats[name] = dict(
            inputs=n,
            median_ms=median(ns) / 1e6,
            p95_ms=ns[index] / 1e6,
            median_KiB=median(sizes) / 1024,
            p95_KiB=sizes[index] / 1024,
        )
    overall = stats["overall"]
    assert (overall["inputs"], round(overall["median_ms"], 2), round(overall["p95_ms"], 2)) == (
        304644,
        1.07,
        4.13,
    )
    integer = Counter()
    for info in scenarios.values():
        integer.update(info.get("integer", {}))
    assert integer == dict(positive=36, negative=30138, undecided=54)
    assert min(pairs) == 2 and pairs[2] == 8682 and sum(pairs.values()) == stats["shared"]["inputs"]
    return dict(
        table_5=stats,
        two_pair_proofs=pairs[2],
        unresolved_inputs=unresolved,
        undecided=len(seen) - overall["inputs"],
        integer=dict(integer),
    )


def latency(scenarios):
    """Figure 4 compares medians on identical inputs within each scenario."""
    groups = defaultdict(lambda: defaultdict(dict))
    timeouts = Counter()
    for row in rows("latency.csv.gz"):
        method = row["method"]
        group = groups[row["scenario"]][method]
        assert row["id"] not in group
        group[row["id"]] = float(row["ms"])
        if row["status"] == "undecided":
            assert group[row["id"]] == 10000
            timeouts[method] += 1

    sample = set()
    report = {}
    assert set(groups) == set(scenarios)
    for name, methods in groups.items():
        ids = methods["CoCert"].keys()
        assert len(methods) == 5 and len(ids) == min(128, scenarios[name]["distinct"])
        sample.update((name, i) for i in ids)
        stats = {}
        for method, values in methods.items():
            assert values.keys() == ids
            stats[method] = dict(
                median_ms=median(values.values()),
                p95_ms=quantiles(values.values(), n=100, method="inclusive")[94],
            )
        fastest = min(v["median_ms"] for k, v in stats.items() if k != "CoCert")
        report[name] = dict(
            inputs=len(ids), timings=stats, speedup=fastest / stats["CoCert"]["median_ms"]
        )
    ratios = [v["speedup"] for v in report.values()]
    limits = [round(min(ratios), 2), round(max(ratios), 2)]
    assert len(sample) == 888 and limits == [2.33, 6.04]
    return dict(
        inputs=len(sample), speedup_range=limits, timeouts=dict(timeouts), scenarios=report
    ), sample


def ablation(sample):
    ids = {(sc, int(i)) for sc, i in sample}
    stats = report.summarize_ablation(rows("ablation.csv.gz"), ids)
    assert (stats["solver_inputs"], stats["empty_boundary"], stats["screened_inputs"]) == (
        81,
        33,
        774,
    )
    assert round(stats["screen_reduction_pct"], 1) == 39.9
    for engine, expected in (("Gurobi", 20.6), ("HiGHS", 26.5)):
        key = f"Adaptive LP ({engine})"
        comparison = stats["matched_screen"][key]
        assert round(comparison["median_ratio"], 1) == expected
        assert comparison["cocert_faster"] == 81
        assert stats["timings"]["solver_subset"][key]["on"]["median_lp_calls"] == 33
    stats["median_ms"] = {
        ("full_sample" if group == "sample" else group): {
            method: {mode: val["median_ms"] for mode, val in modes.items()}
            for method, modes in table.items()
        }
        for group, table in stats["timings"].items()
    }
    return stats


def scaling():
    results = report.summarize_scaling(rows("scaling.csv.gz"), 832)
    assert len(results) == 52 and all(r["n"] == 16 for r in results)
    shifts = [r for r in results if r["case"] == "joint_shift"]
    terms = {(r["k"], r["m"]): r.get("weighted_terms") for r in shifts}
    assert len(shifts) == 13 and (terms[128, 32], terms[8, 512]) == (384, 4096)
    return shifts


def examples():
    """Recompute the HydSys bin bounds and the OYICD equality witness."""
    from cocert.verification import verify

    data = json.loads((HERE / "case-studies.json").read_text())
    ex = data["hydsys"]
    assert (ex["scenario"], ex["unit"], ex["cut"]) == ("HydSys-PS6", "8", "255")
    assert ex["status"] == "positive" and Fraction(ex["separate"]) < Fraction(59, 1000)
    proof = ex["proof"]
    assert verify(proof, epsilon="1/10") is True
    assert sum(map(int, proof["B"])) == 300 and int(proof["B"][4]) == 93
    assert len(ex["order"]) == 9 and proof["stage"] == "tangent_pair"

    def limit(pair, sign, s):
        k = ex["order"].index(pair)
        a, c = (list(map(int, ex["proof"][key][k])) for key in ("A", "C"))
        left, right = sum(a) + s, sum(c) + 300 - s
        assert sum(a) == pair[0] * 300 and sum(c) == pair[1] * 300
        return Fraction(
            (c[4] + 93) * left - a[4] * right + sign * Fraction(left * right, 10), left + right
        )

    # Each limit is a quadratic with constant denominator, so three points suffice.
    for s in (0, 150, 300):
        lo = limit([2, 4], -1, s)
        hi = limit([4, 2], 1, s)
        assert lo - hi == (3900 + 53 * s + Fraction(s * s, 5)) / 2100 > 0
        if s == 150:
            assert lo >= Fraction("87.07") and hi <= Fraction("79.29")
    boundary = data["equality"]
    proof = boundary["proof"]
    assert verify(proof, epsilon="1/10") is False
    x, b = (list(map(Fraction, proof[key])) for key in ("allocation", "B"))
    assert sum(x) == 64 and sum(b) == 128 and all(0 <= y <= m for y, m in zip(x, b, strict=True))

    def tvs(split):
        for a, c in zip(proof["A"], proof["C"], strict=True):
            left = [Fraction(t) + y for t, y in zip(a, split, strict=True)]
            right = [Fraction(t) + m - y for t, m, y in zip(c, b, split, strict=True)]
            n, m = sum(left), sum(right)
            yield sum(abs(u / n - v / m) for u, v in zip(left, right, strict=True)) / 2

    exact = list(tvs(x))
    assert exact == list(map(Fraction, boundary["checked_tv"])) and max(exact) == Fraction(1, 10)
    candidate = data["proposal"]
    assert candidate["query"] == boundary["id"] == 44667
    z = list(map(Fraction, candidate["proposal"]))
    assert all(0 <= value <= cap for value, cap in zip(z, b, strict=True))
    excess = [value - Fraction(1, 10) for value in tvs(z)]
    assert sum(d > 0 for d in excess) == 1
    assert max(excess) == Fraction(candidate["excess"])
    assert round(max(excess) * 10**12, 1) == Fraction(6, 5)
    assert boundary["checked_tv"].count("1/10") == 2 and Fraction(boundary["fine"]) == Fraction(
        13, 48
    )
    return dict(
        hydsys_lower=str(limit([2, 4], -1, 150)),
        hydsys_upper=str(limit([4, 2], 1, 150)),
        undecided_input=boundary["id"],
        proposal_excess=str(max(excess)),
        verified_tv=boundary["checked_tv"],
        reference_tv=boundary["fine"],
    )


def published(checker=ROOT):
    check_files()
    scenarios = json.loads((ROOT / "expected/main-input-inventory.json").read_text())["scenarios"]
    example = figure_one(checker)
    q1 = effectiveness(scenarios)
    q2 = verification(scenarios)
    q2["examples"] = examples()
    assert q2["unresolved_inputs"] == [q2["examples"]["undecided_input"]]
    # The original undecided answer stays in the count. Its separately checked
    # split at equality supplies the last counterexample for the recall bound.
    answers = q1["reference_status"]
    assert answers["undecided"] == q2["undecided"] == 1
    remaining = answers["negative"] + 1
    ceiling = q1["reference_positives"] - remaining
    assert ceiling == answers["positive"] == q1["certified"]["cocert"]
    q1.update(
        compatible_reference_positives=remaining,
        recall_ceiling_pct=round(100 * ceiling / q1["reference_positives"], 2),
    )
    timing, sample = latency(scenarios)
    no_solver = sum(row["without_solver"] for row in scenarios.values())
    screened = sum(row["shared_screened"] for row in scenarios.values())
    assert no_solver == 295246 and screened == 3083
    q3 = dict(
        without_solver=no_solver,
        shared_screened=screened,
        shared_solved=q1["certified"]["cocert"] - q1["certified"]["separate"] - screened,
        figure_4=timing,
        table_6=ablation(sample),
        figure_5=scaling(),
    )
    return dict(figure_1=example, q1=q1, q2=q2, q3=q3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write the detailed JSON report")
    parser.add_argument("--checker", type=Path, default=ROOT, help="CoCert checkout for Figure 1")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled")
    results = published(args.checker)
    q1, q2, q3 = (results[k] for k in ("q1", "q2", "q3"))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(results, indent=2) + "\n")
    print("Figure 1 certificate verified.")
    counts = q1["certified"]
    check = q2["table_5"]["overall"]
    matched = q3["table_6"]["matched_screen"]
    print(
        f"Q1  {counts['cocert']:,} vs {counts['separate']:,} shifts (+{q1['gain_pct']:.1f}%) "
        f"on {q1['requests']:,} requests"
    )
    print(
        f"Q2  {check['inputs']:,} answers, {check['median_ms']:.2f} ms median, "
        f"{check['p95_ms']:.2f} ms P95"
    )
    for engine, case in matched.items():
        print(
            f"Q3  {case['median_ratio']:.1f}x vs {engine} on 81 solver inputs with the same Screen"
        )


if __name__ == "__main__":
    main()
