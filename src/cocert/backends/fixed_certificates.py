"""Rational allocations and lower bounds for the known-total LP."""

from fractions import Fraction as F
from ..queries import rational_text


def window_totals(a, boundary_mass, c, total):
    """Both TV denominators stay fixed across allocations of the same total."""
    return sum(a) + total, sum(c) + boundary_mass - total


def tv(a, b, c, x, *, totals=None):
    left, right = totals if totals is not None else window_totals(a, sum(b), c, sum(x))
    return (
        sum(abs((u + v) / left - (w + z - v) / right) for u, z, w, v in zip(a, b, c, x))
        / 2
    )


def max_tv(A, b, C, x, totals):
    return max(
        tv(a, b, c, x, totals=pair) for a, c, pair in zip(A, C, totals, strict=True)
    )


def single_optimum(a, b, c, total, *, totals=None):
    if totals is None:
        totals = window_totals(a, sum(b), c, total)
    left, right = totals
    W = left + right
    theta = [left * (u + v + w) / W - u for u, v, w in zip(a, b, c)]
    clipped = [max(F(0), min(v, t)) for v, t in zip(b, theta)]
    x = repair(clipped, b, total)
    return tv(a, b, c, x, totals=totals), x


def repair(values, b, total):
    x = [max(F(0), min(cap, F(v))) for v, cap in zip(values, b)]
    gap = total - sum(x)
    for j in range(len(x)):
        d = min(gap, b[j] - x[j]) if gap >= 0 else -min(-gap, x[j])
        x[j] += d
        gap -= d
    assert gap == 0
    return x


def support_bound(A, b, C, total, weights, alpha, *, totals=None):
    if totals is None:
        boundary_mass = sum(b)
        totals = [window_totals(a, boundary_mass, c, total) for a, c in zip(A, C)]
    constant = F(0)
    gradient = [F(0)] * len(b)
    for a, c, w, al, (left, right) in zip(A, C, weights, alpha, totals, strict=True):
        constant += (
            w
            * sum(
                z * (u / left - (v + cap) / right) for u, v, cap, z in zip(a, c, b, al)
            )
            / 2
        )
        for j in range(len(b)):
            gradient[j] += w * al[j] * (1 / left + 1 / right) / 2
    remaining, bound = total, constant
    for j in sorted(range(len(b)), key=lambda j: gradient[j]):
        amount = min(b[j], remaining)
        remaining -= amount
        bound += amount * gradient[j]
    assert remaining == 0
    return bound


def rational_lp_candidates(A, b, C, total, solution, *, totals=None, boundary_mass=None):
    scale = sum(b) if boundary_mass is None else boundary_mass
    if totals is None:
        totals = [window_totals(a, scale, c, total) for a, c in zip(A, C)]
    primal = []
    for den in [10**7, 10**10, 10**13, 10**16]:
        x = repair(
            [
                F(float(v) / float(scale)).limit_denominator(den) * scale
                for v in solution["allocation"]
            ],
            b,
            total,
        )
        primal.append((max_tv(A, b, C, x, totals), x))
    upper, x = min(primal, key=lambda v: v[0])
    weights = [
        max(F(0), F(float(w)).limit_denominator(10**12)) for w in solution["weights"]
    ]
    assert sum(weights) > 0
    z = sum(weights)
    weights = [w / z for w in weights]
    alpha = [
        [max(F(-1), min(F(1), F(float(v)).limit_denominator(10**12))) for v in row]
        for row in solution["subgradients"]
    ]
    lower = support_bound(A, b, C, total, weights, alpha, totals=totals)
    assert lower <= upper
    return dict(
        lower=lower,
        upper=upper,
        allocation=list(map(rational_text, x)),
        weights=list(map(rational_text, weights)),
        alpha=[list(map(rational_text, row)) for row in alpha],
    )
