"""Time the exact checker in an isolated standard-library interpreter."""

import csv
import sys
import zlib
from contextlib import closing
from fractions import Fraction
from itertools import islice
from pathlib import Path
from time import perf_counter_ns

if __name__ == "__main__":
    if not (sys.flags.isolated and sys.flags.no_site and __debug__):
        raise SystemExit("Use python -I -S with assertions enabled")
    sys.path[:0] = [
        str(Path(__file__).resolve().parent),
        str(Path(__file__).resolve().parents[2] / "src"),
    ]

from rerun.common import EPS, readonly, unpack
from rerun.packet import check

from cocert.verification import verify


def check_support(q, proof):
    """Verify that the positively weighted window pairs suffice on their own."""
    weights = list(map(Fraction, proof["weights"]))
    keep = [i for i, v in enumerate(weights) if v > 0]
    reduced = dict(q, **{k: [q[k][i] for i in keep] for k in ("A", "C")})
    subset = {k: [proof[k][i] for i in keep] for k in ("weights", "alpha")}
    assert verify(dict(reduced, **{**proof, **subset}), reduced, epsilon=EPS) is True
    return len(keep)


def main(catalog, out):
    sql = """SELECT i.id,i.scenario,i.q,d.sep,d.status,d.packet
           FROM inputs i JOIN ans.decisions d ON i.id=d.id AND d.known=-1 ORDER BY i.id"""
    target = out / "verification.csv"
    tmp = target.with_suffix(".tmp")
    with closing(readonly(catalog)) as db, tmp.open("w", newline="") as stream:
        db.execute("ATTACH DATABASE ? AS ans", ((out / "decisions.sqlite").as_uri() + "?mode=ro",))
        writer = csv.writer(stream)
        writer.writerow(["id", "group", "kind", "bytes", "ns", "positive_pairs"])
        for idx, name, blob, _, status, packet in islice(db.execute(sql), 64):
            if status != "undecided":
                check(dict(unpack(blob), dataset=name, query_id=idx), unpack(packet))
        for idx, name, blob, sep, status, payload in db.execute(sql):
            q = dict(unpack(blob), dataset=name, query_id=idx)
            packet = unpack(payload)
            assert packet["status"] == status
            if status == "undecided":
                assert packet["proof"] is None
                writer.writerow([idx, status, "none", 0, 0, ""])
                continue
            size = len(zlib.decompress(payload))
            group = "one" if sep else "shared" if status == "positive" else "compatible"
            start = perf_counter_ns()
            check(q, packet)
            elapsed = perf_counter_ns() - start
            proof = packet["proof"]
            count = check_support(q, proof) if group == "shared" else ""
            writer.writerow([idx, group, proof["kind"], size, elapsed, count])
    tmp.replace(target)
    assert not {"numpy", "scipy", "polars", "clarabel"}.intersection(sys.modules)


if __name__ == "__main__":
    main(*(Path(p).resolve() for p in sys.argv[1:]))
