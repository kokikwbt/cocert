"""Time the existing engine through process-local wrappers, without changing its decisions."""

from contextlib import contextmanager
from time import perf_counter_ns

from cocert import Engine, _certificate, _screen
from cocert.backends import full

from . import direct_qp
from .common import EPS

SCREEN = _screen.threshold
CERT = _certificate.certificate
VERIFY = _certificate.verify
SOCP = full.threshold_residual
COMPONENTS = ("input", "screen", "assembly", "setup", "optimize", "extract", "recover", "verify")


class Meter:
    def __init__(self):
        self.engine = Engine()
        self.depth = 0

    @contextmanager
    def installed(self):
        assert (
            _screen.threshold,
            _certificate.certificate,
            _certificate.verify,
            full.threshold_residual,
        ) == (SCREEN, CERT, VERIFY, SOCP)
        _screen.threshold = self.screen
        full.threshold_residual = self.solve
        _certificate.certificate = self.certificate
        _certificate.verify = self.verify
        try:
            yield self
        finally:
            _screen.threshold = SCREEN
            full.threshold_residual = SOCP
            _certificate.certificate = CERT
            _certificate.verify = VERIFY

    def screen(self, *args, **kwargs):
        t = perf_counter_ns()
        at = self.solver_ns
        try:
            return SCREEN(*args, **kwargs)
        finally:
            self.screen_ns += perf_counter_ns() - t - (self.solver_ns - at)

    def certificate(self, *args, **kwargs):
        # Include recursive repairs once and remove the cost of any solver retry.
        if self.depth:
            return CERT(*args, **kwargs)
        self.depth += 1
        at = self.solver_ns
        t = perf_counter_ns()
        try:
            return CERT(*args, **kwargs)
        finally:
            self.cert_ns += perf_counter_ns() - t - (self.solver_ns - at)
            self.depth -= 1

    def verify(self, *args, **kwargs):
        t = perf_counter_ns()
        try:
            return VERIFY(*args, **kwargs)
        finally:
            self.verify_ns += perf_counter_ns() - t

    def solve(self, *args, **kwargs):
        self.calls += 1
        t = perf_counter_ns()
        try:
            if self.backend == "socp":
                r = SOCP(*args, **kwargs)
            else:
                r = direct_qp.solve(*args, **kwargs)
        finally:
            self.solver_ns += perf_counter_ns() - t
        self.traces.append(
            {
                k: r[k]
                for k in (
                    "iterations",
                    "status",
                    "variables",
                    "constraints",
                    "nnz",
                    "assembly_seconds",
                    "setup_seconds",
                    "solve_seconds",
                )
            }
        )
        return r

    def measure(self, q, backend):
        assert backend in ("socp", "qp") and self.depth == 0
        self.backend = backend
        self.screen_ns = self.cert_ns = self.verify_ns = self.solver_ns = self.calls = 0
        self.traces = []
        t = perf_counter_ns()
        ans = self.engine.query(q, EPS)
        total = perf_counter_ns() - t
        assert self.screen_ns > 0 and min(self.solver_ns, self.cert_ns, self.verify_ns) >= 0
        assert self.cert_ns >= self.verify_ns
        assembly, setup, optimize = [
            sum(x[key] for x in self.traces) * 1000
            for key in ("assembly_seconds", "setup_seconds", "solve_seconds")
        ]
        solver = self.solver_ns / 1e6
        components = dict(
            input=(total - self.screen_ns - self.solver_ns - self.cert_ns) / 1e6,
            screen=self.screen_ns / 1e6,
            assembly=assembly,
            setup=setup,
            optimize=optimize,
            extract=solver - assembly - setup - optimize,
            recover=(self.cert_ns - self.verify_ns) / 1e6,
            verify=self.verify_ns / 1e6,
        )
        assert min(components.values()) >= 0 and abs(sum(components.values()) - total / 1e6) < 1e-7
        return ans, dict(
            **components,
            solver=solver,
            proof=self.cert_ns / 1e6,
            total=total / 1e6,
            calls=self.calls,
            iterations=sum(x["iterations"] for x in self.traces),
            backend=backend,
            status=ans["status"],
            stage=ans["stage"],
            trace=self.traces,
            error=ans.get("error", ""),
        )
