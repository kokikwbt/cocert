"""Compare three equal extensions with all nine pairs on the same requests."""

import csv
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from fractions import Fraction
from itertools import islice

from .common import EPS, readonly, unpack

FIELDS = ("scenario", "separate3", "cocert3", "separate9", "cocert9", "requests", "inputs")
EQUAL_DURATION = {"HydSys-PS6", "OYICD-FS", "OYICD-LE"}


def compute(task):
    from .bounds import checked, integer_arrays, optimum
    from .catalog import PAIRS

    idx, scenario, count, blob, sep9, status9 = task
    full = dict(unpack(blob), query_id=idx)
    assert len(full["A"]) == len(full["C"]) == len(PAIRS) == 9
    equal = [i for i, (left, right) in enumerate(PAIRS) if left == right]
    assert [PAIRS[i] for i in equal] == [(1, 1), (2, 2), (4, 4)]
    short = dict(full, **{s: [full[s][i] for i in equal] for s in ("A", "C")})

    def decide(q):
        a, b, c = integer_arrays(q)
        sep = any(
            optimum(left, b, right)[0] > Fraction(EPS) for left, right in zip(a, c, strict=True)
        )
        return int(sep), checked(q, EPS)["status"]

    sep3, status3 = decide(short)
    if status9 is None:
        sep9, status9 = decide(full)
    return (scenario, sep3, status3, sep9, status9), count


def run(catalog, out, selected, workers, reuse):
    """Solve each distinct input once, preserving its request multiplicity."""
    cells = defaultdict(Counter)
    with closing(readonly(catalog)) as db:
        sql = """SELECT i.id,i.scenario,count(*),i.q,{answers}
                 FROM geometry g JOIN requests r ON r.id=g.id JOIN inputs i ON i.id=r.input_id
                 {join} WHERE g.n=9 AND g.mask=511 GROUP BY i.id ORDER BY i.id"""
        if reuse:
            db.execute(
                "ATTACH DATABASE ? AS ans", ((out / "decisions.sqlite").as_uri() + "?mode=ro",)
            )
            sql = sql.format(
                answers="d.sep,d.status", join="JOIN ans.decisions d ON d.id=i.id AND d.known=-1"
            )
        else:
            sql = sql.format(answers="NULL,NULL", join="")
        source = (r for r in db.execute(sql) if r[0] in selected)
        with ProcessPoolExecutor(max_workers=workers) as pool:
            while batch := list(islice(source, 4096)):
                for key, count in pool.map(compute, batch, chunksize=32):
                    cells[key].update(requests=count, inputs=1)
                print("Matched requests", sum(c["requests"] for c in cells.values()), flush=True)
    with (out / "window-selection.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(FIELDS)
        for key, counts in sorted(cells.items()):
            writer.writerow((*key, counts["requests"], counts["inputs"]))


def summarize(rows):
    counts = defaultdict(Counter)
    seen = set()
    for row in rows:
        key = tuple(row[f] for f in FIELDS[:5])
        assert key not in seen
        seen.add(key)
        name, s3, c3, s9, c9 = key
        w, n = int(row["requests"]), int(row["inputs"])
        assert w >= n > 0 and 0 <= int(s3) <= int(s9) <= 1
        assert not (c3 == "positive" and c9 == "negative")
        c = counts[name]
        c.update(requests=w, inputs=n)
        for k, sep, cc in ((3, s3, c3), (9, s9, c9)):
            assert cc in {"positive", "negative", "undecided"}
            assert not (int(sep) and cc == "negative")
            c[f"separate{k}"] += w * int(sep)
            c[f"cocert{k}"] += w * (cc == "positive")
            c[f"undecided{k}"] += w * (cc == "undecided")

    def totals(names):
        result = Counter()
        for sc in names:
            result.update(counts[sc])
        out = dict(result)
        for k in (3, 9):
            base = result[f"separate{k}"]
            gain = result[f"cocert{k}"] - base
            out[f"gain{k}_pct"] = 100 * gain / base if base else None
        return out

    return dict(
        overall=totals(counts),
        equal_duration=totals(EQUAL_DURATION & counts.keys()),
        scenarios=dict(counts),
    )
