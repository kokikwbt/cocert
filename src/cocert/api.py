"""Execute the shared-split query in Algorithm 1.

Every resolved answer carries a verified rational certificate. If recovery
fails after retries, the engine returns undecided.
"""

from fractions import Fraction
import time
import numpy as np
from . import _certificate, _facets, _screen
from ._histogram import minimum_unrecorded_cut
from ._split import minimum_exact
from .backends import decision, fixed, full, simple
from .backends.fixed_certificates import (
    max_tv,
    rational_lp_candidates,
    single_optimum,
    window_totals,
)
from .configuration import METHODS, SCREENED_KNOWN_METHODS
from .queries import (
    fraction_arrays, normalize, numeric_arrays, parse_rational, rational_text,
    split_total, threshold,
)
from .verification import tv, verify


def _direct_certificate(query, epsilon, total):
    """Handle a fully recorded boundary or the universal TV upper bound 1."""
    before, boundary, after = fraction_arrays(query)
    boundary_mass = sum(boundary)
    if total is None:
        allocation = [value / 2 for value in boundary]
    else:
        allocation = (
            [value * total / boundary_mass for value in boundary]
            if boundary_mass
            else boundary
        )
    changed = (
        max(tv(a, boundary, c, allocation) for a, c in zip(before, after)) > epsilon
    )
    proof = dict(
        query,
        epsilon=rational_text(epsilon),
        kind="direct" if boundary_mass == 0 else "feasible",
        allocation=list(map(rational_text, allocation)),
        found=changed,
        stage="direct",
    )
    if total is not None:
        proof["total"] = rational_text(total)
    return proof


def _exact_screen(query, epsilon):
    """Recover a proof from the original counts when floats lose a core."""
    before, boundary, after = fraction_arrays(query)
    proof = dict(query, epsilon=rational_text(epsilon), stage="exact_screen")

    def feasible(x):
        if any(tv(u, boundary, v, x) > epsilon for u, v in zip(before, after)):
            return False
        proof.update(kind="feasible", found=False, allocation=list(map(rational_text, x)))
        verify(proof, query, epsilon=epsilon)
        return True

    # Preserve shared proportional witnesses when each pair has a different
    # optimum. All comparisons here use the input fractions, including ties.
    for f in (Fraction(1, 2), 0, Fraction(1, 4), Fraction(3, 4), 1):
        if feasible([b * f for b in boundary]):
            return proof
    for k, (a, c) in enumerate(zip(before, after)):
        single = minimum_exact(a, boundary, c)
        if single["value"] > epsilon:
            proof.update(
                kind="single",
                found=True,
                scale_index=k,
                value=rational_text(single["value"]),
                allocation=list(map(rational_text, single["allocation"])),
            )
            verify(proof, query, epsilon=epsilon)
            return proof
        if feasible(single["allocation"]):
            return proof
    raise ArithmeticError("No common split or single-pair proof in exact screening")


def _known_proposal(before, boundary, after, total, boundary_mass, totals, epsilon):
    """Propose an index only. Reconstruct its allocation from the original counts."""
    with np.errstate(all="raise"):
        a, b, c = (np.asarray(v, dtype=float) for v in (before, boundary, after))
        left, right = np.asarray(totals, dtype=float).T
        mass, s, eps = float(boundary_mass), float(total), float(epsilon)
        if not (mass > 0 and left.min() > 0 and right.min() > 0):
            return None
        width = left + right
        # Near an ill-conditioned comparison, use the exact screen in its
        # original order. This margin never decides whether a proof is valid.
        ratio = width.max() / min(left.min(), right.min())
        tol = max(1e-10, 64 * np.finfo(float).eps * (len(b) + 1) ** 2 * ratio)
        if not np.isfinite(tol) or tol > 1e-5:
            return None
        theta = (left / width)[:, None] * (a + b + c) - a
        clipped = np.clip(theta, 0, b)
        gap = s - clipped.sum(axis=1)
        factor = 0.5 * (1 / left + 1 / right)
        # The box projection and the correction to the supplied sum give
        # the same minimum as single_optimum, without constructing every x.
        minima = factor * (np.abs(theta - clipped).sum(axis=1) + np.abs(gap))
        best = minima.max()
        if best > eps + tol:
            # Re-evaluate close contenders exactly, preserving first-index ties.
            return "single", np.flatnonzero(minima >= best - 2 * tol).tolist()
        if best >= eps - tol:
            return None

        # Use the same ascending bin order as the repair step. Test one allocation against
        # all pairs at a time so memory stays linear in the input size.
        room = np.where(gap[:, None] >= 0, b - clipped, clipped)
        prior = np.cumsum(room, axis=1) - room
        step = np.clip(np.abs(gap[:, None]) - prior, 0, room)
        allocations = clipped + np.sign(gap[:, None]) * step
        for k in range(len(a) + 1):
            x = allocations[k] if k < len(a) else b * (s / mass)
            worst = (factor * np.abs(theta - x).sum(axis=1)).max()
            if worst < eps - tol:
                return "feasible", k
            if worst <= eps + tol:
                return None
        return "lp", None


def _known_certificate(query, epsilon, total, *, screened, boundary_mass, exact=False):
    """Use numerical screening only to select a proof to recover and verify."""
    before, boundary, after = fraction_arrays(query)
    proof = dict(query, total=rational_text(total), epsilon=rational_text(epsilon))
    totals = [window_totals(a, boundary_mass, c, total) for a, c in zip(before, after)]

    def optimum(k):
        return single_optimum(before[k], boundary, after[k], total, totals=totals[k])

    proposal = None
    if screened and not exact:
        try:
            proposal = _known_proposal(
                before, boundary, after, total, boundary_mass, totals, epsilon
            )
        except (FloatingPointError, OverflowError):
            # Exact counts may be outside the range of a floating-point array.
            pass
    if screened and (proposal is None or proposal[0] == "single"):
        indices = range(len(before)) if proposal is None else proposal[1]
        singles = [(k, *optimum(k)) for k in indices]
        strongest, value, allocation = max(singles, key=lambda item: item[1])
        if value > epsilon:
            proof.update(
                kind="single", found=True, scale_index=strongest,
                value=rational_text(value), allocation=list(map(rational_text, allocation)),
            )
            return proof, "known_single"
        if proposal is not None:
            raise ArithmeticError("Numerical single-pair bound did not certify change")
        # Exact fallback retains the original candidate order, including ties.
        candidates = [x for _, _, x in singles]
        candidates.append([v * total / boundary_mass for v in boundary])
        for allocation in candidates:
            if max_tv(before, boundary, after, allocation, totals) <= epsilon:
                proof.update(kind="feasible", found=False, allocation=list(map(rational_text, allocation)))
                return proof, "known_feasible"
    elif proposal is not None and proposal[0] == "feasible":
        k = proposal[1]
        allocation = (
            optimum(k)[1] if k < len(before)
            else [v * total / boundary_mass for v in boundary]
        )
        proof.update(kind="feasible", found=False, allocation=list(map(rational_text, allocation)))
        return proof, "known_feasible"
    with np.errstate(all="raise"):
        arrays = numeric_arrays(query)
        # The exact total was validated before conversion. Its rounded value
        # can exceed the sum of the rounded bins. Only clip the LP proposal.
        numeric_total = min(float(total), arrays[1].sum())
        solution = fixed.minimum_shared_tv(*arrays, numeric_total)
    # At a zero optimum the objective can carry the whole dual weight.
    if sum(solution["weights"]) == 0:
        solution = dict(
            solution,
            weights=[1.0] + [0.0] * (len(before) - 1),
            subgradients=[[0.0] * len(boundary) for _ in before],
        )
    candidate = rational_lp_candidates(
        before,
        boundary,
        after,
        total,
        solution,
        totals=totals,
        boundary_mass=boundary_mass,
    )
    if candidate["upper"] <= epsilon:
        proof.update(kind="feasible", found=False, allocation=candidate["allocation"])
    elif candidate["lower"] > epsilon:
        proof.update(
            kind="support",
            found=True,
            lower=rational_text(candidate["lower"]),
            weights=candidate["weights"],
            alpha=candidate["alpha"],
        )
    else:
        raise RuntimeError("No exact fixed-total witness recovered")
    return proof, "known_solver"


class Engine:
    """Answer a histogram query with an exact certificate, otherwise undecided.

    total=None leaves the split total unknown. A known total must be supplied
    separately from the count-only query dictionary.
    """

    def __init__(self, *, master_iterations=8, pair_scales=5):
        if not isinstance(master_iterations, int) or master_iterations < 1:
            raise ValueError("Positive master-iteration budget required")
        self.master_iterations = master_iterations
        if type(pair_scales) is not int or pair_scales < 0 or pair_scales == 1:
            raise ValueError(
                "Pair screening requires zero or at least two candidate scales"
            )
        self.pair_scales = pair_scales

    def propose(self, before, boundary, after, epsilon, method):
        """Select a numerical path; the returned candidate is not a certificate."""
        if method in ("cocert", "cocert-facets"):
            return _screen.threshold(
                before,
                boundary,
                after,
                epsilon=epsilon,
                solver="facets" if method == "cocert-facets" else "socp",
                max_iterations=self.master_iterations,
                pair_scales=self.pair_scales,
            )
        if method == "simple-filter":
            return simple.simple_two_sided(
                before,
                boundary,
                after,
                epsilon,
                minimum_unrecorded_cut,
                full.threshold_residual,
            )
        if method == "sharp-filter":
            values = [
                minimum_unrecorded_cut(a, boundary, c)["value"]
                for a, c in zip(before, after)
            ]
            strongest = int(np.argmax(values))
            if values[strongest] > epsilon + 1e-8:
                return dict(
                    found=True,
                    kind="single",
                    stage="sharp_single",
                    scale_index=strongest,
                )
        backend = decision if method == "decision" else full
        options = dict(epsilon=epsilon)
        if method == "facets":
            backend = _facets
            options["max_iterations"] = self.master_iterations
        candidate = backend.threshold_residual(before, boundary, after, **options)
        changed = candidate["lower"] > 1e-8
        return dict(
            candidate,
            found=changed,
            kind="support" if changed else "feasible",
            stage="solver",
        )

    def query(self, query, epsilon="1/10", *, method="cocert", total=None):
        """Validate one query, propose a decision, and recover an exact proof."""
        if method not in METHODS:
            raise ValueError(f"Unknown method: {method}")
        query = normalize(query)
        epsilon = threshold(epsilon)
        total = split_total(total, query["B"])
        boundary_mass = sum(map(parse_rational, query["B"]))
        started = time.perf_counter()
        proposal_seconds = 0.0
        stage = "proposal"
        try:
            if boundary_mass == 0 or epsilon >= 1:
                proof = _direct_certificate(query, epsilon, total)
                verify(proof, query, total=total, epsilon=epsilon)
                stage = "direct"
            elif total is not None:
                screened = method in SCREENED_KNOWN_METHODS
                # A bad numerical proposal must not turn an exact answer into
                # an undecided one. Solver-only controls never use the screen.
                for exact in (False, True):
                    try:
                        proof, stage = _known_certificate(
                            query, epsilon, total, screened=screened,
                            boundary_mass=boundary_mass, exact=exact,
                        )
                        proof["stage"] = stage
                        verify(proof, query, total=total, epsilon=epsilon)
                        break
                    except (AssertionError, ArithmeticError, RuntimeError):
                        if exact or not screened:
                            raise
            else:
                try:
                    with np.errstate(all="raise"):
                        candidate = self.propose(
                            *numeric_arrays(query), float(epsilon), method
                        )
                except (FloatingPointError, OverflowError):
                    # Solver-only controls must not gain an extra screening step.
                    if method not in SCREENED_KNOWN_METHODS:
                        raise
                    stage = "exact_screen"
                    proposal_seconds = time.perf_counter() - started
                    proof = _exact_screen(query, epsilon)
                else:
                    proposal_seconds = time.perf_counter() - started
                    stage = candidate["stage"]
                    proof = _certificate.certificate(query, epsilon, candidate=candidate)
            status = "positive" if proof["found"] else "negative"
            error = None
        except (AssertionError, ArithmeticError, RuntimeError) as failure:
            status, proof = "undecided", None
            error = f"{type(failure).__name__}: {failure}"
        elapsed = time.perf_counter() - started
        answer = dict(
            query_id=query["query_id"],
            status=status,
            stage=stage,
            proof=proof,
            seconds=elapsed,
            proposal_seconds=proposal_seconds,
            proof_seconds=elapsed - proposal_seconds,
        )
        if error is not None:
            answer["error"] = error
        return answer


def query(query, epsilon="1/10", *, method="cocert", total=None):
    """Convenience wrapper for a single Engine query."""
    return Engine().query(query, epsilon, method=method, total=total)


def compare(query, epsilon="1/10", *, total=None):
    """Compare the six certification strategies in the main coverage table."""
    from .comparison import compare as compare_strategies

    return compare_strategies(query, epsilon, total=total)
