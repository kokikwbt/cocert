"""Build a fresh query catalog from the six data sources, in paper order."""

import csv
import hashlib
import sqlite3
import zlib
from collections import Counter, defaultdict
from contextlib import closing
from fractions import Fraction as F
from functools import lru_cache

import numpy as np
import polars as pl
from download_calendar import COUNTRIES, DISTRICTS

from .calendar_data import (
    CHICAGO_ORIGIN,
    bracket,
    chicago_counts,
    cuts,
    eurostat_counts,
    prefix,
    read_sources,
)
from .common import SCENARIOS, digest, encode, fingerprint, read, write

OFFSETS = (1, 2, 4)
FIRST = ((1, 1), (2, 2), (4, 4), (1, 4), (4, 1))
PAIRS = FIRST + tuple((l, r) for l in OFFSETS for r in OFFSETS if (l, r) not in FIRST)
HISTS = {"167": 10, "272": 10, "291": 11, "158": 10, "459": 20, "397": 36}


def delta(a, b):
    return tuple(v - u for u, v in zip(a, b, strict=True))


def max_tv(a, b, c, x):
    """Exact fine-grid TV on integer (possibly rescaled dyadic) masses."""
    result = F(0)
    y = delta(x, b)
    assert min(x) >= 0 and min(y) >= 0
    for row, col in zip(a, c, strict=True):
        u = [r + s for r, s in zip(row, x, strict=True)]
        v = [r + s for r, s in zip(col, y, strict=True)]
        p, q = sum(u), sum(v)
        result = max(result, F(sum(abs(i * q - j * p) for i, j in zip(u, v)), 2 * p * q))
    return result


def dyadic(v, scale):
    if v % scale == 0:
        return v // scale
    common = v & -v
    return f"{v // common}/{scale // common}"


class Catalog:
    def __init__(self, db):
        self.db = db
        db.executescript("""
        CREATE TABLE inputs(id INTEGER PRIMARY KEY, scenario TEXT, sig BLOB, q BLOB, UNIQUE(scenario,sig));
        CREATE TABLE requests(id INTEGER PRIMARY KEY, scenario TEXT, unit TEXT, feature TEXT, cut TEXT,
             input_id INTEGER REFERENCES inputs(id), total INTEGER, fine TEXT, reference INTEGER,
             UNIQUE(scenario,unit,feature,cut));
        CREATE TABLE geometry(id INTEGER PRIMARY KEY REFERENCES requests(id),mask INTEGER,n INTEGER);
        """)
        self.stats = defaultdict(Counter)
        self.edges = {}
        self.num = 0

    def add(self, name, unit, feature, cut, a, b, c, x, total, scale=1):
        assert len(a) == len(c) >= 2 and min(b) >= 0
        assert all(min(z) >= 0 and sum(z) > 0 for z in a + c)
        assert total is None or (sum(x) == total and scale == 1)
        fine = max_tv(a, b, c, x) if x is not None else None

        def convert(row):
            return row if scale == 1 else [dyadic(v, scale) for v in row]

        q = encode(dict(A=list(map(convert, a)), B=convert(b), C=list(map(convert, c))))
        sig = hashlib.sha256(q).digest()
        self.db.execute(
            "insert or ignore into inputs(scenario,sig,q) values(?,?,?)",
            (name, sig, zlib.compress(q, 1)),
        )
        (key,) = self.db.execute(
            "select id from inputs where scenario=? and sig=?", (name, sig)
        ).fetchone()
        self.db.execute(
            "insert into requests(scenario,unit,feature,cut,input_id,total,fine,reference) values(?,?,?,?,?,?,?,?)",
            (
                name,
                str(unit),
                feature,
                str(cut),
                key,
                total,
                None if fine is None else str(fine),
                None if fine is None else int(fine > F(1, 10)),
            ),
        )
        self.stats[name]["accepted"] += 1
        self.num += 1
        if self.num % 10000 == 0:
            self.db.commit()
            print("catalog", self.num, name, flush=True)

    def emit(self, name, unit, feature, t, pre, b, post, obs, total, scale=1):
        entries = [
            (i, pre[l], post[r])
            for i, (l, r) in enumerate(PAIRS)
            if l in pre and r in post and any(pre[l]) and any(post[r])
        ]
        if len(entries) < 2:
            self.stats[name]["few_pairs"] += 1
            return
        idx, a, c = map(list, zip(*entries))
        self.add(name, unit, feature, t, a, b, c, obs, total, scale)
        self.db.execute(
            "INSERT INTO geometry VALUES (?,?,?)", (self.num, sum(1 << i for i in idx), len(idx))
        )

    def sensor(self, name, unit, feature, h, cuts, k, step=None, breaks=None):
        # Window extensions count complete intervals on each side of the boundary.
        stats = self.stats[name]
        if name == "Scania":
            # Integer subtraction at a common power of two preserves fractional readouts exactly.
            ratios = [[float(v).as_integer_ratio() for v in row] for row in h]
            scale = max(d for row in ratios for _, d in row)

            @lru_cache(None)
            def at(i):
                return tuple(u * (scale // d) for u, d in ratios[i])
        else:
            scale = 1

            @lru_cache(None)
            def at(i):
                return tuple(h[i].tolist())

        for t in map(int, cuts):
            stats["candidate"] += 1
            l = t // k * k
            r = l + k
            if t == l:
                stats["at_checkpoint"] += 1
                continue
            if r >= len(h) or at(r) == at(l):
                stats["absent_or_empty_boundary"] += 1
                continue
            if breaks is not None and breaks[r] != breaks[l]:
                stats["interrupted_boundary"] += 1
                continue
            pre = {
                j: delta(at(l - j * k), at(l))
                for j in OFFSETS
                if l >= j * k and (breaks is None or breaks[l - j * k] == breaks[l])
            }
            post = {
                j: delta(at(r), at(r + j * k))
                for j in OFFSETS
                if r + j * k < len(h) and (breaks is None or breaks[r + j * k] == breaks[r])
            }
            b = delta(at(l), at(r))
            if step is not None:
                assert sum(b) == step * k
            self.emit(
                name,
                unit,
                feature,
                t,
                pre,
                b,
                post,
                delta(at(l), at(t)),
                None if step is None else step * (t - l),
                scale,
            )
        at.cache_clear()

    def calendar(self, name, unit, feature, date, h, bad, l, r, k, t=None):
        self.stats[name]["candidate"] += 1
        if not bad.isdisjoint(range(l, r)):
            self.stats[name]["missing_boundary"] += 1
            return

        def sub(i, j):
            return (h[j] - h[i]).tolist()

        pre = {
            j: sub(l - j * k, l)
            for j in OFFSETS
            if l >= j * k and bad.isdisjoint(range(l - j * k, l))
        }
        post = {
            j: sub(r, r + j * k)
            for j in OFFSETS
            if r + j * k < len(h) and bad.isdisjoint(range(r, r + j * k))
        }
        self.emit(
            name, unit, feature, date, pre, sub(l, r), post, None if t is None else sub(l, t), None
        )

    def public(self, folder):
        files, _ = read_sources(folder)
        start, _, hist, _ = chicago_counts(files)
        origin = (CHICAGO_ORIGIN - start).days
        for unit, series in zip(DISTRICTS, hist, strict=True):
            h = prefix(series)
            for date in cuts([2016], [1, 15]):
                t = (date - start).days
                l, r = (origin + v for v in bracket(t - origin, 8))
                self.calendar("Chicago Crimes", unit, "Chicago", date, h, set(), l, r, 8, t)
        for country in COUNTRIES:
            start, _, hist, bad, _ = eurostat_counts(
                files["eurostat-" + country + ".json"], country
            )
            h = prefix(hist)
            for date in cuts(range(2020, 2025), [1]):
                week, day = divmod((date - start).days, 7)
                self.calendar(
                    "Eurostat", country, "Eurostat", date, h, bad, week, week + bool(day), 1
                )

    def quantile(self, name, v):
        edges = np.unique(np.quantile(v, np.arange(1, 8) / 8))
        self.edges[name] = edges.tolist()
        return edges

    def fixed(self, name, signal, records, units, step, k):
        edges = self.quantile(name, records)
        for unit, v in zip(units, records, strict=True):
            codes = np.searchsorted(edges, v, side="right")
            h = np.stack(
                [np.r_[0, np.cumsum(codes == j)][::step] for j in range(len(edges) + 1)], axis=1
            )
            self.sensor(name, unit, signal, h, range(k // 2, len(h) - 1, k), k, step)

    def metro(self, d, out):
        with np.load(d / "metro.npz") as f:
            t, x = f["t"], f["x"]
        # Figure 1 uses time checkpoints and two pressure bins, unlike the main workload.
        edges = np.datetime64("2022-07-13T19:20:00", "us") + np.arange(6) * np.timedelta64(10, "m")
        idx = t.searchsorted(edges.astype("int64"))

        with (out / "metropt2.csv").open("w", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(("time_us", "pressure"))
            for j in range(idx[0], idx[-1]):
                writer.writerow((int(t[j]), float(x[j, 0])))

        def pressure(i, j):
            readings = x[idx[i] : idx[j], 0]
            low = int((readings < 7).sum())
            return [low, len(readings) - low]

        example = dict(
            dataset="MetroPT2",
            query_id="figure-1",
            A=[pressure(1, 2), pressure(0, 2)],
            B=pressure(2, 3),
            C=[pressure(3, 5), pressure(3, 4)],
        )
        (out / "metropt2.jsonl").write_bytes(encode(example) + b"\n")
        seconds = (t - t[0]) / 1e6
        fine = np.arange(9, len(t), 10)
        clock = seconds[fine]
        cuts = np.unique(np.searchsorted(clock, np.arange(0, seconds[-1], 3600.0)))
        cuts = cuts[cuts < len(fine)]
        gaps = np.r_[0, np.cumsum(np.diff(t) > 2e6)][fine]
        for j, signal in enumerate(("TP3", "Motor_current", "Oil_temperature")):
            v = x[:, j]
            valid = np.isfinite(v)
            edges = self.quantile("MetroPT2/" + signal, v[valid])
            codes = np.searchsorted(edges, v, side="right")
            h = np.stack(
                [
                    np.cumsum(valid & (codes == m), dtype=np.int64)[fine]
                    for m in range(len(edges) + 1)
                ],
                axis=1,
            )
            self.sensor(
                "MetroPT2", "compressor", signal, h, cuts, 75, 10, gaps + np.cumsum(~valid)[fine]
            )

    def scania(self, d):
        ids = set()
        for part in ("train", "validation", "test"):
            p = d / (part + ".parquet")
            m = pl.read_parquet(p, columns=["vehicle_id", "time_step"])
            vehicles = m["vehicle_id"].to_numpy()
            times = m["time_step"].to_numpy()
            units, starts = np.unique(vehicles, return_index=True)
            assert np.all(vehicles[:-1] <= vehicles[1:])
            assert ids.isdisjoint(units)
            ids.update(units)
            ends = np.r_[starts[1:], len(vehicles)]
            for feature, size in HISTS.items():
                values = pl.read_parquet(
                    p, columns=[f"{feature}_{j}" for j in range(size)]
                ).to_numpy()
                mask = np.isfinite(values).all(1) & (values >= 0).all(1)
                for unit, lo, hi in zip(units, starts, ends, strict=True):
                    keep = mask[lo:hi]
                    t = times[lo:hi][keep]
                    h = values[lo:hi][keep]
                    stats = self.stats["Scania"]
                    stats["series"] += 1
                    if len(h) < 9 or np.any(np.diff(h, axis=0) < 0) or np.any(np.diff(t) <= 0):
                        stats["invalid_series"] += 1
                        continue
                    cuts = [int((len(h) - 1) * q) for q in (0.5, 0.75)]
                    self.sensor("Scania", unit, feature, h, cuts, 4)
                print(part, feature, self.stats["Scania"], flush=True)
        assert len(ids) == 33641


def build(data, out, sources):
    target = out / "catalog.sqlite"
    if target.exists() or (out / "catalog.json").exists():
        raise FileExistsError("Use a fresh catalog directory")
    out.mkdir(parents=True, exist_ok=True)
    manifests = {}
    for dataset in sources:
        folder = data / dataset
        record = folder / "manifest.json"
        if not record.is_file():
            raise FileNotFoundError(f"{record}: prepare {dataset} first or specify --sources")
        manifests[dataset] = digest(record)
        if dataset != "calendar":
            manifest = read(record)
            if manifest["source"] != dataset or not manifest["files"]:
                raise ValueError(record)
            for file, sha in manifest["files"].items():
                if digest(folder / file) != sha:
                    raise ValueError(f"Changed sensor export: {file}")
    tmp = out / "catalog.tmp.sqlite"
    if tmp.exists():
        raise FileExistsError(f"Incomplete build at {tmp}. Select a fresh directory.")
    with closing(sqlite3.connect(tmp)) as db:
        cat = Catalog(db)
        if "calendar" in sources:
            cat.public(data / "calendar")
        if "hydsys" in sources:
            cat.fixed(
                "HydSys-PS6",
                "PS6",
                np.load(data / "hydsys/hydsys.npy", mmap_mode="r"),
                range(1, 2206),
                10,
                30,
            )
        if "oyicd" in sources:
            with np.load(data / "oyicd/oyicd.npz") as batch:
                x = batch["x"]
                for j, sig in enumerate(("FS", "LE")):
                    cat.fixed("OYICD-" + sig, sig, x[:, :, j], batch["ids"], 4, 32)
        if "metropt2" in sources:
            cat.metro(data / "metropt2", out)
        if "scania_x" in sources:
            cat.scania(data / "scania_x")
        db.executescript(
            "CREATE INDEX rid ON requests(input_id); CREATE INDEX scenario ON inputs(scenario);"
        )
        counts = {}
        for name in SCENARIOS:
            if name not in cat.stats:
                continue
            row = db.execute(
                """SELECT count(*),count(distinct unit),count(distinct input_id),
                                sum(reference),sum(n=9) FROM requests JOIN geometry USING(id)
                                WHERE scenario=?""",
                (name,),
            ).fetchone()
            if not row[0]:
                raise ValueError(f"No eligible requests for {name}")
            counts[name] = dict(
                zip(("requests", "units", "distinct", "reference_positives", "nine_pairs"), row)
            )
        assert sum(c["requests"] for c in counts.values()) == cat.num
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        hashes = fingerprint(db)
    tmp.replace(target)
    write(
        out / "catalog.json",
        dict(
            stats=cat.stats,
            counts=counts,
            edges=cat.edges,
            sha256=digest(target),
            inputs=hashes,
            preview={p.name: digest(p) for p in sorted(out.glob("metropt2.*"))},
            source_manifests=manifests,
        ),
    )
    print(counts, flush=True)
