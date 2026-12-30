"""Rebuild the independent K and M sweeps and time one query at a time."""

import csv
import hashlib
import json
import random
import zlib
from fractions import Fraction

from cocert import verify

from .common import EPS, write
from .fixtures import CFG, LEVELS, inputs
from .meter import Meter

STAGES = {
    "early_compatible": "midpoint",
    "early_shift": "tangent_single",
    "joint_compatible": "solver",
    "joint_shift": "solver",
}
COLUMNS = ("total", "input", "screen", "solver", "recover", "verify", "proof")


def schedule(entries):
    for rep, seed in enumerate(CFG["order_seeds"], 1):
        rng = random.Random(seed)
        order = sorted(entries)
        rng.shuffle(order)
        for key in order:
            ways = ["socp", "qp"] if entries[key]["case"].startswith("joint") else ["socp"]
            rng.shuffle(ways)
            yield rep, key, ways


def run(out, quick=False):
    seeds = CFG["fixture_seeds"][:1] if quick else CFG["fixture_seeds"]
    levels = [(2, 32), (8, 32), (8, 8)] if quick else LEVELS
    records = {}
    payloads = {}
    for q, meta in inputs(seeds, levels):
        key = q["query_id"]
        records[key] = meta
        payloads[key] = zlib.compress(json.dumps(q, separators=(",", ":")).encode(), 1)
    write(out / "fixtures.json", records)
    target = out / "scaling.csv"
    tmp = target.with_suffix(".tmp")
    with tmp.open("w", newline="") as stream, Meter().installed() as meter:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "seed",
                "case",
                "k",
                "m",
                "rep",
                "status",
                "exact_r",
                *(n + "_ms" for n in COLUMNS),
                "positive_pairs",
                "backend",
            ]
        )
        for q, meta in inputs([24000], [(8, 32)]):
            for method in ["socp", "qp"] if meta["case"].startswith("joint") else ["socp"]:
                ans, _ = meter.measure(q, method)
                assert ans["status"] == meta["expected"]
        for pos, (rep, key, ways) in enumerate(schedule(records), 1):
            raw = zlib.decompress(payloads[key])
            ref = records[key]
            assert hashlib.sha256(raw).hexdigest() == ref["sha256"]
            q = json.loads(raw)
            for backend in ways:
                ans, stats = meter.measure(q, backend)
                assert ans["status"] == ref["expected"] and ans["stage"] == STAGES[ref["case"]], key
                proof = ans["proof"]
                assert verify(proof, q, epsilon=EPS) == (ref["expected"] == "positive")
                weights = proof.get("weights")
                count = sum(Fraction(x) > 0 for x in weights) if weights else ""
                writer.writerow(
                    [
                        ref["seed"],
                        ref["case"],
                        ref["k"],
                        ref["m"],
                        rep,
                        ans["status"],
                        ref["r"],
                        *(stats[n] for n in COLUMNS),
                        count,
                        backend,
                    ]
                )
            if pos % 256 == 0:
                print("Scaling", pos, "/", 3 * len(records), flush=True)
    tmp.replace(target)
