"""Q1 decisions, proof packets, all six threshold curves and whole-reading checks."""

import sqlite3
import zlib
from bisect import bisect_left
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from fractions import Fraction as F
from itertools import islice

from cocert.integer import decide
from cocert.verify_integer import verify as check_integer

from .bounds import (
    GRID,
    PRIMARY,
    bracket,
    checked,
    compatible,
    controls,
    integer_arrays,
    optimum,
)
from .common import EPS, encode, readonly, unpack
from .packet import portable


def pack(obj):
    return zlib.compress(encode(obj), 1)


def evaluate(task):
    idx, name, blob, known = task
    q = dict(unpack(blob), query_id=idx)
    a, b, c = integer_arrays(q)
    decisions = []
    for total in (None, *known):
        # Integral rescaling is only needed for Scania, whose total is withheld.
        assert total is None or all(type(x) == int for x in q["B"])
        sep = max(optimum(left, b, right, total)[0] for left, right in zip(a, c, strict=True))
        answer = checked(q, EPS, total=total)
        status = answer["status"]
        proof = answer.get("proof") or {}
        solver = (
            answer["stage"] in ("solver", "known_solver")
            or proof.get("stage") in ("solver", "scaled_refinement")
            or bool(proof.get("scaled_refinement"))
        )
        if status == "negative" and sep > F(EPS):
            raise ArithmeticError(f"Decision disagrees with Separate on {idx}")
        if total is None:
            aux = compatible(q, EPS) if status == "undecided" else None
            # Count the algorithm's original status, including undecided, in the primary results.
            lo = max(bisect_left(GRID, sep), PRIMARY + 1 if status == "positive" else 0)
            hi = PRIMARY if status == "negative" or aux else len(GRID) - 1
            lo, hi, *_ = bracket(q, a, b, c, lo, hi)
            values = controls(a, b, c)
            assert 0 <= min(values) <= max(values) <= sep
            bounds = (idx, lo, hi, bisect_left(GRID, sep), *(bisect_left(GRID, v) for v in values))
            payload = portable(dict(q, dataset=name), answer)
        else:
            aux = None
            payload = proof
        integer = record = None
        if (
            status == "negative"
            and name != "Scania"
            and (total is not None or name in ("Chicago Crimes", "Eurostat"))
        ):
            whole = decide(
                q,
                F(EPS),
                total=total,
                candidate=proof["allocation"],
                max_nodes=2048,
                max_total_slices=1024,
            )
            integer = whole["status"]
            if integer != "undecided":
                assert check_integer(q, whole["proof"], epsilon=F(EPS), total=total) == (
                    integer == "positive"
                )
            record = pack(whole)
        decisions.append(
            (
                idx,
                -1 if total is None else total,
                str(sep),
                int(sep > F(EPS)),
                status,
                answer["stage"],
                int(solver),
                pack(payload),
                pack(aux) if aux else None,
                integer,
                record,
            )
        )
    return decisions, bounds


def run(catalog, out, selection, workers):
    with (
        closing(readonly(catalog)) as src,
        closing(sqlite3.connect(out / "decisions.sqlite")) as db,
    ):
        db.executescript("""
        CREATE TABLE IF NOT EXISTS decisions(
          id INTEGER, known INTEGER, minimum TEXT, sep INTEGER, status TEXT, stage TEXT,
          solver INTEGER, packet BLOB, auxiliary BLOB, whole TEXT, integer_proof BLOB, PRIMARY KEY(id,known));
        CREATE TABLE IF NOT EXISTS bounds(
          id INTEGER PRIMARY KEY, cc INTEGER, hi INTEGER, sep INTEGER, band INTEGER,
          interval INTEGER, tight INTEGER, raw INTEGER);
        """)
        done = {i for (i,) in db.execute("select id from bounds")}

        def tasks():
            sql = """SELECT i.id,i.scenario,i.q,group_concat(DISTINCT r.total)
               FROM inputs i JOIN requests r ON i.id=r.input_id GROUP BY i.id ORDER BY i.id"""
            for idx, name, blob, totals in src.execute(sql):
                if idx in selection and idx not in done:
                    yield (
                        idx,
                        name,
                        blob,
                        [] if totals is None else sorted(map(int, totals.split(","))),
                    )

        generator = tasks()
        with ProcessPoolExecutor(max_workers=workers) as pool:
            while batch := list(islice(generator, 384)):
                with db:
                    for rows, values in pool.map(evaluate, batch, chunksize=8):
                        db.executemany("INSERT INTO decisions VALUES(?,?,?,?,?,?,?,?,?,?,?)", rows)
                        db.execute("INSERT INTO bounds VALUES(?,?,?,?,?,?,?,?)", values)
                        done.add(values[0])
                if len(done) % 3072 == 0 or len(done) == len(selection):
                    print("Q1 distinct inputs", len(done), "/", len(selection), flush=True)
        assert done == selection
