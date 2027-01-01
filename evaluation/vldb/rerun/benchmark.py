"""Matched, process-isolated latency and shared-screen comparisons."""

import csv
import importlib.util
import random
from contextlib import closing, contextmanager
from fractions import Fraction

from .common import query, readonly
from .engines import FIGURE, LABELS, METHODS, Worker, check, guard


def configuration(profile):
    omit = set()
    if profile != "paper":
        omit.add("lp_gurobi")
    if profile == "core":
        omit.update(("z3", "cvc5"))
    methods = [name for name, backend in FIGURE.items() if backend not in omit]
    conditions = [
        name for name in METHODS if name.split("/")[1] in LABELS and name.split("/")[1] not in omit
    ]
    return methods, conditions


def preflight(profile):
    required = {"paper": ["z3", "cvc5", "gurobipy"], "open": ["z3", "cvc5"], "core": []}
    for name in required[profile]:
        if importlib.util.find_spec(name) is None:
            raise RuntimeError(
                f"{name} missing. Install the documented extras or choose --profile core."
            )
    if profile == "paper":
        from cocert.baselines.recent.partial_id_tv.gurobi import environment

        environment()


@contextmanager
def workers(names):
    engines = {name: Worker(name) for name in names}
    try:
        for obj in engines.values():
            obj.start()
        yield engines
    finally:
        for obj in engines.values():
            obj.close()


def reference(answers, idx):
    status, stage, solver, aux = answers.execute(
        "SELECT status,stage,solver,auxiliary IS NOT NULL FROM decisions WHERE id=? AND known=-1",
        (idx,),
    ).fetchone()
    return dict(expected="negative" if aux else status, stage=stage, hard=solver)


def figure(db, answers, out, methods, sample, rest, names):
    # All selected engines share the sample. Only CoCert runs on the remaining inputs.
    path = out / "latency.csv"
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="") as stream, workers(methods) as engines:
        writer = csv.writer(stream)
        writer.writerow(["id", "scenario", "method", "status", "ms", "reason", "sample"])
        for sampled, ids in ((True, sample), (False, rest)):
            for pos, idx in enumerate(ids, 1):
                q = query(db, idx)
                expected = reference(answers, idx)["expected"]
                order = list(FIGURE)
                random.Random(20261115 * 10**9 + idx).shuffle(order)
                for name in order if sampled else ["CoCert"]:
                    if name not in engines:
                        continue
                    ans, ms = engines[name].call(q)
                    status = guard(ans, q, expected)
                    if name == "CoCert" and status != "undecided":
                        assert ans.get("proof")
                    writer.writerow(
                        [idx, names[idx], name, status, ms, ans.get("reason"), int(sampled)]
                    )
                if pos % (128 if sampled else 16384) == 0:
                    print("Latency", pos, "/", len(ids), flush=True)
    tmp.replace(path)


def table(db, answers, out, conditions, sample, names):
    path = out / "ablation.csv"
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="") as stream, workers(conditions) as engines:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "id",
                "scenario",
                "method",
                "screen",
                "rep",
                "status",
                "empty",
                "solver_subset",
                "solver_called",
                "lp_calls",
                "ms",
                "reason",
            ]
        )
        for rep, seed in enumerate((20261224, 20261225, 20261226), 1):
            rng = random.Random(seed)
            ids = sorted(sample)
            rng.shuffle(ids)
            for idx in ids:
                q = query(db, idx)
                ref = reference(answers, idx)
                ref["empty"] = not any(map(Fraction, q["B"]))
                order = list(METHODS)
                rng.shuffle(order)
                for name in order:
                    if name not in engines:
                        continue
                    ans, ms = engines[name].call(q)
                    check(ans, q, ref, name)
                    calls = ans["calls"]
                    mode, backend = name.split("/")
                    writer.writerow(
                        [
                            idx,
                            names[idx],
                            LABELS[backend],
                            "on" if mode == "screen" else "off",
                            rep,
                            ans["status"],
                            int(ref["empty"]),
                            ref["hard"],
                            int(bool(calls)),
                            sum(c.get("lp_calls", 0) for c in calls),
                            ms,
                            ans.get("reason"),
                        ]
                    )
            print("Ablation trial", rep, flush=True)
    tmp.replace(path)


def run(catalog, out, profile, sample, rest):
    methods, conditions = configuration(profile)
    with closing(readonly(catalog)) as db, closing(readonly(out / "decisions.sqlite")) as answers:
        names = dict(db.execute("SELECT id,scenario FROM inputs"))
        figure(db, answers, out, methods, sample, rest, names)
        table(db, answers, out, conditions, sample, names)
