"""Summarize the measurements in one run, without loading published scores."""

import csv
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date
from itertools import groupby
from statistics import median, quantiles

from .common import read, readonly


def rows(path):
    with path.open(newline="") as stream:
        yield from csv.DictReader(stream)


def ratio(n, d):
    return n / d if d else None


def metrics(c):
    counts = dict(c)
    for key in (
        "requests",
        "distinct",
        "separate",
        "cocert",
        "reference_positives",
        "undecided",
        "with_auxiliary_split",
        "shared_screened",
        "shared_solved",
        "without_solver",
    ):
        counts.setdefault(key, 0)
    counts["relative_gain_pct"] = ratio(100 * (c["cocert"] - c["separate"]), c["separate"])
    n = c["reference_positives"]
    if not c["requests_with_reference"]:
        counts["reference_positives"] = None
    counts["recall_pct"] = {k: ratio(100 * c[k + "_hits"], n) for k in ("separate", "cocert")}
    counts["gain_pp"] = ratio(100 * (c["cocert_hits"] - c["separate_hits"]), n)
    upper = n - c["compatible_reference_positives"]
    counts["recall_ceiling_pct"] = ratio(100 * upper, n) if upper == c["cocert_hits"] else None
    counts["without_solver_pct"] = ratio(100 * c["without_solver"], c["requests"])
    return counts


def update(counter, sep, cc, solver, unknown, aux, reference):
    if reference is not None:
        assert not (sep or cc) or reference
        counter["requests_with_reference"] += 1
        counter["reference_positives"] += reference
        counter["separate_hits"] += sep
        counter["cocert_hits"] += cc
        counter["compatible_reference_positives"] += int(
            reference and not cc and (not unknown or aux)
        )
    counter.update(
        requests=1,
        separate=sep,
        cocert=cc,
        without_solver=int(not solver and not unknown),
        undecided=unknown,
        with_auxiliary_split=aux,
        shared_screened=int(cc and not sep and not solver),
        shared_solved=int(cc and not sep and solver),
    )


def effectiveness(catalog, out):
    """Weight threshold counts by request multiplicity. Count integer trials per (input,total)."""
    from .bounds import GRID, PRIMARY

    withheld = defaultdict(Counter)
    known = defaultdict(Counter)
    paired = Counter()
    whole = defaultdict(Counter)
    units = defaultdict(set)
    curves = {}
    weekly = []
    fields = (
        "separate",
        "cocert",
        "density_band",
        "interval_tv",
        "audb_plus",
        "audb",
        "cocert_upper",
    )
    with closing(readonly(catalog)) as db:
        db.execute(
            "ATTACH DATABASE ? AS ans",
            ((out / "decisions.sqlite").resolve().as_uri() + "?mode=ro",),
        )
        sql = """SELECT r.scenario,unit,reference,total,d.sep,d.status,d.solver,d.auxiliary IS NOT NULL,
               k.sep,k.status,k.solver
               FROM requests r JOIN ans.decisions d ON d.id=r.input_id AND d.known=-1
               LEFT JOIN ans.decisions k ON k.id=r.input_id AND k.known=r.total"""
        for sc, unit, ref, s, sep, status, solver, aux, ksep, kstatus, ksolver in db.execute(sql):
            cc = status == "positive"
            update(withheld[sc], sep, cc, solver, status == "undecided", aux, ref)
            units[sc, "all"].add(unit)
            if sep:
                units[sc, "separate"].add(unit)
            if cc:
                units[sc, "cocert"].add(unit)
            if s is not None:
                assert kstatus is not None
                fixed = kstatus == "positive"
                update(known[sc], ksep, fixed, ksolver, kstatus == "undecided", False, ref)
                update(paired, sep, cc, solver, status == "undecided", aux, ref)
                known[sc]["requires_total_and_sharing"] += int(
                    fixed and status == "negative" and not ksep
                )
        for sc, count in db.execute(
            """SELECT scenario,sum(g.n=9) FROM requests r JOIN geometry g ON r.id=g.id
               JOIN ans.bounds b ON r.input_id=b.id GROUP BY scenario"""
        ):
            withheld[sc]["nine_pairs"] = count
        for sc, count in db.execute(
            "SELECT scenario,count(*) FROM inputs JOIN ans.bounds USING(id) GROUP BY scenario"
        ):
            withheld[sc]["distinct"] = count
        for sc, count in db.execute(
            "SELECT scenario,count(*) FROM inputs JOIN ans.decisions USING(id) WHERE known>=0 GROUP BY scenario"
        ):
            known[sc]["distinct"] = count
        for sc, status, count in db.execute("""SELECT scenario,whole,count(*) FROM inputs
                                          JOIN ans.decisions USING(id) WHERE whole IS NOT NULL GROUP BY 1,2"""):
            whole[sc][status] = count
        for sc, c in withheld.items():
            for key in ("all", "separate", "cocert"):
                c[key + "_units"] = len(units[sc, key])
            c["new_units"] = len(units[sc, "cocert"] - units[sc, "separate"])
            if sc in known:
                paired["distinct"] += c["distinct"]
            bins = [Counter() for _ in fields]
            for *values, w in db.execute(
                """SELECT b.sep,b.cc,b.band,b.interval,b.tight,b.raw,b.hi,count(*)
                    FROM requests r JOIN ans.bounds b ON r.input_id=b.id
                    WHERE r.scenario=? GROUP BY 1,2,3,4,5,6,7""",
                (sc,),
            ):
                for hist, index in zip(bins, values, strict=True):
                    hist[index] += w
            assert all(h.total() == c["requests"] for h in bins)
            curve = [
                {
                    label: sum(v for j, v in h.items() if j > i)
                    for label, h in zip(fields, bins, strict=True)
                }
                for i in range(len(GRID))
            ]
            assert curve[PRIMARY]["separate"] == c["separate"]
            assert c["cocert"] <= curve[PRIMARY]["cocert"] <= c["cocert"] + c["undecided"]
            curves[sc] = curve
        if "Eurostat" in curves:
            weekly = list(
                db.execute("""
                SELECT r.cut, b.sep, b.cc FROM requests r JOIN ans.bounds b ON b.id=r.input_id
                WHERE r.scenario='Eurostat'""")
            )
    gains = [
        sum(c[i]["cocert"] > c[i]["separate"] for c in curves.values()) for i in range(len(GRID))
    ]
    markers = {}
    with (out / "thresholds.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["scenario", "epsilon", *fields])
        writer.writeheader()
        for sc, curve in curves.items():
            for e, point in zip(GRID, curve, strict=True):
                writer.writerow(dict(scenario=sc, epsilon=str(e), **point))
            index = max(range(len(GRID)), key=lambda i: curve[i]["cocert"] - curve[i]["separate"])
            best = curve[index]
            markers[sc] = dict(
                epsilon=str(GRID[index]), **best, ratio=ratio(best["cocert"], best["separate"])
            )
            if sc == "Eurostat":
                split = {"at_checkpoint": Counter(), "between_checkpoints": Counter()}
                for cut, sep, cc in weekly:
                    key = (
                        "at_checkpoint"
                        if date.fromisoformat(cut).weekday() == 0
                        else "between_checkpoints"
                    )
                    split[key].update(requests=1, separate=int(sep > index), cocert=int(cc > index))
                markers[sc]["by_time"] = split
    overall = metrics(sum(withheld.values(), Counter()))
    reference = overall["reference_positives"]
    upper = (reference or 0) - overall.get("compatible_reference_positives", 0)
    achieved = overall.get("cocert_hits", 0)
    assert 0 <= achieved <= upper
    return dict(
        without_total=overall,
        counts_at_threshold={key: sum(c[PRIMARY][key] for c in curves.values()) for key in fields},
        recall_upper_bound_pct=ratio(100 * upper, reference),
        recall_ceiling_pct=ratio(100 * upper, reference) if achieved == upper else None,
        scenarios={sc: metrics(c) for sc, c in withheld.items()},
        schedule_matched_without_total=metrics(paired),
        with_total=metrics(sum(known.values(), Counter())),
        known_by_scenario={sc: metrics(c) for sc, c in known.items()},
        threshold_gains=sum(x > 0 for x in gains),
        scenario_threshold_gains=sum(gains),
        longest_all_scenario_streak=max(
            (
                sum(1 for _ in chunk)
                for full, chunk in groupby(gains, lambda x: x == len(curves))
                if full
            ),
            default=0,
        ),
        unresolved_curve_cells=sum(
            r["cocert"] != r["cocert_upper"] for c in curves.values() for r in c
        ),
        markers=markers,
        integer=dict(sum(whole.values(), Counter())),
        integer_by_scenario=whole,
    )


def verification(out, n):
    return summarize_verification(rows(out / "verification.csv"), n)


def summarize_verification(records, n):
    """Table 5 counts one answer per input and uses nearest-rank P95 within each group."""
    groups = defaultdict(list)
    seen, unresolved = set(), []
    two = 0
    for row in records:
        idx, group = int(row["id"]), row["group"]
        assert idx not in seen
        seen.add(idx)
        pair = int(row["ns"]), int(row["bytes"])
        if group == "undecided":
            assert pair == (0, 0)
            unresolved.append(idx)
            continue
        assert group in ("one", "shared", "compatible") and min(pair) > 0
        groups[group].append(pair)
        if group == "shared":
            support = int(row["positive_pairs"])
            assert support >= 2
            two += support == 2
    assert len(seen) == n
    table = {}
    for key, records in groups.items():
        index = (95 * len(records) + 99) // 100 - 1
        ns, sizes = map(sorted, zip(*records))
        table[key] = dict(
            inputs=len(ns),
            median_ms=median(ns) / 1e6,
            p95_ms=ns[index] / 1e6,
            median_KiB=median(sizes) / 1024,
            p95_KiB=sizes[index] / 1024,
        )
    return dict(
        table_5=table,
        verified_inputs=n - len(unresolved),
        undecided=len(unresolved),
        unresolved_inputs=unresolved,
        two_pair_proofs=two,
    )


def latency_stats(values):
    values = list(values)
    return dict(
        n=len(values),
        median_ms=median(values),
        p95_ms=quantiles(values, n=100, method="inclusive")[94] if len(values) > 1 else values[0],
    )


def timings(out, sample, n):
    all_times = {}
    times = defaultdict(lambda: defaultdict(dict))
    timeouts = Counter()
    undecided = Counter()
    for r in rows(out / "latency.csv"):
        idx, method, ms = int(r["id"]), r["method"], float(r["ms"])
        if method == "CoCert":
            assert idx not in all_times
            all_times[idx] = ms
        if r["sample"] == "1":
            group = times[r["scenario"]][method]
            assert idx not in group
            group[idx] = ms
            if r["reason"] == "wall_watchdog":
                assert ms == 10000 and r["status"] == "undecided"
                timeouts[method] += 1
            if r["status"] == "undecided":
                undecided[method] += 1
    assert len(all_times) == n and sample.keys() == times.keys()
    result = {}
    for sc, methods in times.items():
        assert all(set(values) == set(sample[sc]) for values in methods.values())
        stats = {k: latency_stats(v.values()) for k, v in methods.items()}
        fastest = min(v["median_ms"] for k, v in stats.items() if k != "CoCert")
        result[sc] = dict(timings=stats, speedup=fastest / stats["CoCert"]["median_ms"])
    return dict(
        scenarios=result,
        timeouts=timeouts,
        undecided=undecided,
        all_cocert=latency_stats(all_times.values()),
    )


def ablation(out, sample):
    ids = {(sc, int(idx)) for sc, chosen in sample.items() for idx in chosen}
    return summarize_ablation(rows(out / "ablation.csv"), ids)


def summarize_ablation(records, ids):
    """Reduce three repetitions per input before computing percentiles and speedups."""
    trials = defaultdict(dict)
    hard = set()
    empty = set()
    unknown = Counter()
    flags = {}
    for r in records:
        idx = (r["scenario"], int(r["id"]))
        assert idx in ids and r["screen"] in {"on", "off"}
        pair = (r["solver_subset"], r["empty"])
        assert flags.setdefault(idx, pair) == pair
        if r["solver_subset"] == "1":
            hard.add(idx)
        if r["empty"] == "1":
            empty.add(idx)
        if r["status"] == "undecided":
            unknown[r["method"] + " " + r["screen"]] += 1
        cell = trials[r["method"], r["screen"], idx]
        assert r["rep"] not in cell
        cell[r["rep"]] = float(r["ms"]), int(r["lp_calls"])
    assert not hard & empty and all(set(t) == {"1", "2", "3"} for t in trials.values())
    methods = sorted({name for name, _, _ in trials})
    assert len(trials) == len(methods) * 2 * len(ids)
    result = {}
    for name, subset in (("sample", ids), ("solver_subset", hard)):
        table = {}
        if subset:
            for method in methods:
                table[method] = {}
                for mode in ("off", "on"):
                    values = [trials[method, mode, i].values() for i in subset]
                    stats = latency_stats(median(t for t, _ in x) for x in values)
                    stats["median_lp_calls"] = median(median(n for _, n in x) for x in values)
                    table[method][mode] = stats
        result[name] = table
    socp = result["sample"]["CoCert (SOCP)"]

    def elapsed(method, idx):
        return median(t for t, _ in trials[method, "on", idx].values())

    matched = {}
    for method in methods:
        if hard and method.startswith("Adaptive LP"):
            ref = "CoCert (SOCP)"
            timings = result["solver_subset"]
            matched[method] = dict(
                median_ratio=timings[method]["on"]["median_ms"] / timings[ref]["on"]["median_ms"],
                cocert_faster=sum(elapsed(ref, i) < elapsed(method, i) for i in hard),
            )
    return dict(
        screened_inputs=len(ids - hard - empty),
        matched_screen=matched,
        empty_boundary=len(empty),
        solver_inputs=len(hard),
        undecided_trials=unknown,
        screen_reduction_pct=100 * (1 - socp["on"]["median_ms"] / socp["off"]["median_ms"]),
        timings=result,
    )


def scaling(out):
    return summarize_scaling(rows(out / "scaling.csv"), len(read(out / "fixtures.json")))


def summarize_scaling(records, expected):
    cells = defaultdict(dict)
    for r in records:
        if r.get("backend", "socp") != "socp":
            continue
        cell = cells[r["case"], int(r["k"]), int(r["m"]), r["seed"]]
        assert r["rep"] not in cell
        cell[r["rep"]] = r
    assert len(cells) == expected
    groups = defaultdict(list)
    for (case, k, m, _), trials in cells.items():
        assert set(trials) == {"1", "2", "3"}
        groups[case, k, m].append(
            sorted(trials.values(), key=lambda v: (float(v["total_ms"]), int(v["rep"])))[1]
        )
    result = []
    for (case, k, m), group in sorted(groups.items()):
        stats = {
            key: median(float(r[key]) for r in group) for key in group[0] if key.endswith("_ms")
        }
        if case == "joint_shift" and all(r["positive_pairs"] for r in group):
            stats["positive_pairs"] = median(int(r["positive_pairs"]) for r in group)
            stats["weighted_terms"] = m * stats["positive_pairs"]
        result.append(dict(case=case, k=k, m=m, n=len(group), **stats))
    return result
