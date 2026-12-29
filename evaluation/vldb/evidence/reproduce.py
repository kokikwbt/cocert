"""Verify the Figure 1 certificate and aggregate the saved VLDB measurements."""

import argparse
from collections import Counter, defaultdict
import csv
from fractions import Fraction
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median, quantiles
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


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
    from cocert.io import indexed, replay, rows as records

    query = indexed(ROOT / "examples/metropt2.jsonl")
    proof = records(ROOT / "examples/metropt2-proof.jsonl")
    result = replay(proof, query, epsilon="1/100")
    assert result == dict(queries=1, positive=1, negative=0, undecided=0)
    return result


def recall(counts, positives):
    return {k: round(100 * n / positives, 2) for k, n in counts.items()}


def effectiveness(scenarios):
    """Tables 3–4 and Figure 3 count requests, including repeated inputs."""
    counts, gains = Counter(), Counter()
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
        entry = dict(info)
        positives = info["reference_positives"]
        if positives is not None:
            references += positives
            entry["recall_pct"] = recall(main, positives)
            if "with_total" in info:
                entry["recall_with_total_pct"] = recall(info["with_total"], positives)
        else:
            assert sum(main.values()) == 0
        for epsilon, point in curve.items():
            assert 0 <= point["separate"] <= point["cocert"] <= info["requests"]
            gains[epsilon] += int(point["cocert"] > point["separate"])
        # An ascending scan selects the first threshold in a tie.
        best = max(sorted(curve), key=lambda t: curve[t]["cocert"] - curve[t]["separate"])
        point = curve[best]
        entry["figure_3"] = dict(epsilon=float(best), **point,
                                 ratio=point["cocert"] / point["separate"])
        report[name] = entry

    n = sum(row["requests"] for row in scenarios.values())
    distinct = sum(row["distinct"] for row in scenarios.values())
    assert (n, distinct, references) == (310560, 304645, 112154)
    assert (len(scenarios), len(gains), sum(gains.values())) == (7, 85, 474)
    assert (counts["separate"], counts["cocert"]) == (26640, 37563)
    return dict(requests=n, distinct=distinct, reference_positives=references,
                certified=dict(counts), recall_pct=recall(counts, references),
                gain_pct=round(100 * (counts["cocert"] / counts["separate"] - 1), 1),
                thresholds_with_gain=sum(v > 0 for v in gains.values()),
                scenario_threshold_gains=sum(gains.values()), scenarios=report)


def verification(scenarios):
    """Table 5 uses one measurement per answered input and nearest-rank P95."""
    groups = defaultdict(list)
    seen = set()
    for row in rows("verification.csv.gz"):
        assert row["id"] not in seen
        seen.add(row["id"])
        ns, size = int(row["ns"]), int(row["bytes"])
        if row["group"] == "undecided":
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
        stats[name] = dict(inputs=n, median_ms=median(ns) / 1e6, p95_ms=ns[index] / 1e6,
                           median_KiB=median(sizes) / 1024, p95_KiB=sizes[index] / 1024)
    overall = stats["overall"]
    assert (overall["inputs"], round(overall["median_ms"], 2),
            round(overall["p95_ms"], 2)) == (304644, 1.07, 4.13)
    integer = Counter()
    for info in scenarios.values():
        integer.update(info.get("integer", {}))
    assert integer == dict(positive=36, negative=30138, undecided=54)
    return dict(table_5=stats, undecided=len(seen) - overall["inputs"], integer=dict(integer))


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
            stats[method] = dict(median_ms=median(values.values()),
                                 p95_ms=quantiles(values.values(), n=100, method="inclusive")[94])
        fastest = min(v["median_ms"] for k, v in stats.items() if k != "CoCert")
        report[name] = dict(inputs=len(ids), timings=stats,
                            speedup=fastest / stats["CoCert"]["median_ms"])
    ratios = [v["speedup"] for v in report.values()]
    limits = [round(min(ratios), 2), round(max(ratios), 2)]
    assert len(sample) == 888 and limits == [2.33, 6.04]
    return dict(inputs=len(sample), speedup_range=limits, timeouts=dict(timeouts),
                scenarios=report), sample


def ablation(sample):
    """Table 6 takes medians over three trials, then over inputs."""
    runs = defaultdict(dict)
    hard, empty = set(), set()
    for row in rows("ablation.csv.gz"):
        key = (row["scenario"], row["id"])
        assert key in sample
        if row["solver_subset"] == "1":
            hard.add(key)
        if row["empty"] == "1":
            empty.add(key)
        cell = runs[row["method"], row["screen"], key]
        assert row["rep"] not in cell
        cell[row["rep"]] = float(row["ms"])
    methods = sorted({method for method, _, _ in runs})
    assert len(methods) == 4 and len(hard) == 81 and len(empty) == 33
    assert len(runs) == 8 * len(sample) and hard.isdisjoint(empty)
    assert all(set(t) == {"1", "2", "3"} for t in runs.values())
    result = {}
    for name, subset in (("full_sample", sample), ("solver_subset", hard)):
        result[name] = {
            method: {mode: median(median(runs[method, mode, i].values()) for i in subset)
                     for mode in ("off", "on")} for method in methods
        }
    socp = result["full_sample"]["CoCert (SOCP)"]
    assert round(100 * (1 - socp["on"] / socp["off"]), 1) == 39.9
    return dict(solver_inputs=len(hard), empty_boundary=len(empty), median_ms=result)


def scaling():
    """Figure 5 retains stage times from the median-total trial per input."""
    runs = defaultdict(dict)
    for row in rows("scaling.csv.gz"):
        size = int(row["k"]), int(row["m"])
        key = (row["case"], size, int(row["seed"]))
        assert row["rep"] not in runs[key]
        runs[key][row["rep"]] = row
    assert len(runs) == 832 and all(set(r) == {"1", "2", "3"} for r in runs.values())
    shifts = defaultdict(list)
    for (case, size, _), trials in runs.items():
        if case == "joint_shift":
            ordered = sorted(trials.values(), key=lambda r: (float(r["total_ms"]), int(r["rep"])))
            shifts[size].append(ordered[1])
    assert len(shifts) == 13 and all(len(group) == 16 for group in shifts.values())
    result = []
    for (k, m), group in sorted(shifts.items()):
        item = dict(k=k, m=m)
        for column in ("total_ms", "input_ms", "screen_ms", "solver_ms", "proof_ms"):
            item[column] = median(float(r[column]) for r in group)
        if m == 32:
            item["positive_pairs"] = median(int(r["positive_pairs"]) for r in group)
        result.append(item)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write the detailed JSON report")
    parser.add_argument("--checker", type=Path, default=ROOT, help="CoCert checkout for Figure 1")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled")
    check_files()
    scenarios = json.loads((ROOT / "expected/main-input-inventory.json").read_text())["scenarios"]
    example = figure_one(args.checker)
    q1 = effectiveness(scenarios)
    q2 = verification(scenarios)
    timing, sample = latency(scenarios)
    no_solver = sum(row["without_solver"] for row in scenarios.values())
    assert no_solver == 295246
    q3 = dict(without_solver=no_solver, figure_4=timing, table_6=ablation(sample), figure_5=scaling())
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(dict(figure_1=example, q1=q1, q2=q2, q3=q3), indent=2) + "\n")
    print("Figure 1 certificate verified.")
    counts = q1["certified"]
    check = q2["table_5"]["overall"]
    lo, hi = timing["speedup_range"]
    print(f"Q1  {counts['cocert']:,} vs {counts['separate']:,} shifts (+{q1['gain_pct']:.1f}%) "
          f"on {q1['requests']:,} requests")
    print(f"Q2  {check['inputs']:,} answers, {check['median_ms']:.2f} ms median, "
          f"{check['p95_ms']:.2f} ms P95")
    print(f"Q3  {lo:.2f}x to {hi:.2f}x median speedup across {len(scenarios)} scenarios")


if __name__ == "__main__":
    main()
