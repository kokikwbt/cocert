"""One worker per condition. Install a backend only in that worker process."""

import multiprocessing as mp
from fractions import Fraction as F
from time import perf_counter

from cocert.api import Engine
from cocert.backends import full
from cocert.baselines.recent.partial_id_tv.interval_search import search
from cocert.baselines.recent.tv_query_common import fractions, tv
from cocert.verification import verify

from . import direct_qp
from .common import EPS

LABELS = {
    "socp": "CoCert (SOCP)",
    "qp_clarabel": "Direct QP",
    "lp_highs": "Adaptive LP (HiGHS)",
    "lp_gurobi": "Adaptive LP (Gurobi)",
}
FIGURE = {
    "CoCert": "CoCert",
    "Adaptive LP (HiGHS)": "lp_highs",
    "Adaptive LP (Gurobi)": "lp_gurobi",
    "Symb-SMT (Z3)": "z3",
    "Symb-SMT (cvc5)": "cvc5",
}


def guard(ans, q, expected):
    status = ans["status"]
    assert status in ("positive", "negative", "undecided")
    if expected != "undecided" and status != "undecided":
        assert status == expected, (q["query_id"], status, expected)
    if ans.get("proof") is not None:
        assert verify(ans["proof"], q, epsilon=EPS) == (status == "positive")
    return status


def latency_worker(pipe, method):
    # Import and warm up the assigned engine before starting the wall clock.
    backend = FIGURE[method]
    if backend == "CoCert":
        engine = Engine()

        def answer(q):
            return engine.query(q, EPS)
    elif backend.startswith("lp_"):

        def answer(q):
            return search(
                q, EPS, backend=backend[3:], time_limit=None, max_calls=None, check_endpoints=True
            )
    elif backend == "z3":
        from cocert.baselines.symbolic import decide

        def answer(q):
            return decide(q, EPS, seed=20261115, timeout_ms=None)
    else:
        from .cvc5_model import decide

        def answer(q):
            return decide(q, EPS, seed=20261115)

    assert answer(WARM)["status"] == "negative"
    pipe.send("ready")
    for q in iter(pipe.recv, None):
        pipe.send(answer(q))


ORIGINAL = full.threshold_residual
# Keep a fifth randomization slot so the four reported engines run in the original order.
BACKENDS = ("socp", "qp_clarabel", "qp_highs", "lp_gurobi", "lp_highs")
METHODS = tuple(f"{mode}/{backend}" for mode in ("screen", "bare") for backend in BACKENDS)
WARM = dict(query_id="warm", A=[[3, 2], [4, 3]], B=[1, 1], C=[[2, 3], [3, 4]])
WALL = 10.0


class AdaptiveFallback(Exception):
    """Escape to the native interval search, including on a recovery retry."""


def worker(pipe, method):
    if method in FIGURE:
        return latency_worker(pipe, method)
    mode, backend = method.split("/")
    engine = Engine()

    # full.threshold_residual is shared by proposal, Screen and certificate retry.
    def propose(before, boundary, after, epsilon):
        if backend.startswith("lp_"):
            raise AdaptiveFallback
        start = perf_counter()
        calls.append(dict(engine=backend))
        if backend == "socp":
            raw = ORIGINAL(before, boundary, after, epsilon=epsilon)
        else:
            raw = direct_qp.solve(before, boundary, after, epsilon)
        calls[-1].update(
            candidate_ms=(perf_counter() - start) * 1000,
            solve_ms=raw["solve_seconds"] * 1000,
            iterations=raw["iterations"],
            state=raw["status"],
        )
        return raw

    full.threshold_residual = propose

    def answer(query, screened):
        calls.clear()
        try:
            result = engine.query(query, EPS, method="cocert" if screened else "full")
        except AdaptiveFallback:
            start = perf_counter()
            result = search(
                query,
                EPS,
                backend=backend[3:],
                time_limit=None,
                max_calls=None,
                check_endpoints=True,
            )
            calls.append(
                dict(
                    engine=backend,
                    candidate_ms=(perf_counter() - start) * 1000,
                    lp_calls=result["lp_calls"],
                    state=result["route"],
                )
            )
            result["stage"] = "adaptive"
        return dict(result, calls=calls.copy())

    calls = []
    # Warm both routes. The screened warm-up alone need not enter the solver.
    warm = answer(WARM, False)
    assert warm["calls"] and warm["status"] == "negative", warm
    assert answer(WARM, True)["status"] == "negative"
    pipe.send("ready")
    for query in iter(pipe.recv, None):
        pipe.send(answer(query, mode == "screen"))


class Worker:
    def __init__(self, method):
        self.method, self.process, self.pipe = method, None, None

    def start(self):
        context = mp.get_context("spawn")
        self.pipe, child = context.Pipe()
        self.process = context.Process(target=worker, args=(child, self.method), daemon=True)
        self.process.start()
        child.close()
        try:
            if not self.pipe.poll(90) or self.pipe.recv() != "ready":
                raise RuntimeError("Warm-up failed: " + self.method)
        except EOFError as exc:
            raise RuntimeError(
                f"Warm-up failed for {self.method}. Check dependencies and solver licensing."
            ) from exc

    def call(self, query):
        if self.process is None:
            self.start()
        start = perf_counter()
        self.pipe.send(query)
        if self.pipe.poll(max(0.0, WALL - (perf_counter() - start))):
            answer = self.pipe.recv()
            elapsed = perf_counter() - start
            if elapsed <= WALL:
                return answer, elapsed * 1000
        self.close()
        return dict(
            status="undecided", reason="wall_watchdog", stage="timeout", calls=[]
        ), WALL * 1000

    def close(self):
        if self.process is not None:
            self.process.kill()
            self.process.join()
            self.process.close()
            self.pipe.close()
            self.process = self.pipe = None


def check(answer, query, reference, method):
    """Parent only, outside timing. Check proof, route, and reference independently."""
    status = guard(answer, query, reference["expected"])
    stage, calls = answer["stage"], answer["calls"]
    screened, backend = method.split("/")
    if stage == "timeout":
        assert status == "undecided"
        return
    assert all(c["engine"] == backend for c in calls)
    should_call = reference["hard"] if screened == "screen" else not reference["empty"]
    assert bool(calls) == bool(should_call), (method, query["query_id"], stage, calls)
    assert (stage == "direct") == reference["empty"]
    if status == "undecided":
        assert not answer.get("proof")
        return
    if stage != "adaptive":
        assert answer.get("proof") is not None
        if not calls:
            assert stage == reference["stage"]
    elif status == "negative":
        a, b, c = fractions(query)
        x = list(map(F, answer["allocation"]))
        assert len(x) == len(b) and all(0 <= v <= w for v, w in zip(x, b))
        assert all(tv(u, b, v, x) <= F(EPS) for u, v in zip(a, c))
    else:
        assert answer["route"] == "verified_interval_cover" and F(answer["lower"]) > 0
