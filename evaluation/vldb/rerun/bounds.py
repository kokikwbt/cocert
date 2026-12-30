"""Exact rational bounds for the comparison curves. No cross-run warm starts."""

from bisect import bisect_left
from fractions import Fraction as F
from math import lcm

import numpy as np

from cocert import Engine, verify
from cocert.backends.conic import solve
from cocert.queries import fraction_arrays

from .common import EPS

ENGINE = Engine()
GRID = tuple(
    sorted(
        {F(f"{t:.8f}") for t in np.geomspace(0.001, 1, 81)}
        | {F(t) for t in (".01", ".05", ".1", ".3")}
    )
)
assert len(GRID) == 85
PRIMARY = GRID.index(F(EPS))


def integer_arrays(q):
    if not any(isinstance(x, str) for row in q["A"] + [q["B"]] + q["C"] for x in row):
        return q["A"], q["B"], q["C"]
    a, b, c = fraction_arrays(q)
    d = lcm(*(x.denominator for row in a + [b] + c for x in row))

    def scale(row):
        return [x.numerator * (d // x.denominator) for x in row]

    return list(map(scale, a)), scale(b), list(map(scale, c))


def optimum(a, b, c, s=None):
    """Same crossing as minimum_exact, with integer residuals until division."""
    p = sum(a)
    z = sum(b)
    w = p + z + sum(c)
    mass = [u + v + t for u, v, t in zip(a, b, c)]
    if s is None:

        def diff(left):
            return sum(
                max(0, u * w - left * r) - max(0, left * r - (u + v) * w)
                for u, v, r in zip(a, b, mass)
            )

        if diff(p) <= 0:
            alpha = F(p, w)
        elif diff(p + z) >= 0:
            alpha = F(p + z, w)
        else:
            # f-g = intercept - alpha*slope. Each bin leaves f, then enters g.
            events = []
            intercept, slope = p, w
            for u, v, r in zip(a, b, mass):
                if r:
                    events.extend(((F(u, r), -u, -r), (F(u + v, r), u + v, r)))
            for edge, du, dr in sorted(events):
                if intercept * edge.denominator <= slope * edge.numerator:
                    assert slope > 0
                    alpha = F(intercept, slope)
                    break
                intercept += du
                slope += dr
            else:
                raise AssertionError("Missing crossing")
    else:
        alpha = F(p + s, w)
    n, d = alpha.numerator, alpha.denominator
    assert p * d <= w * n <= (p + z) * d
    f = g = 0
    x = []
    for u, v, r in zip(a, b, mass):
        y = n * r - d * u
        f += max(-y, 0)
        g += max(y - d * v, 0)
        x.append(max(0, min(v * d, y)))
    gap = n * w - p * d - sum(x)
    for i, v in enumerate(b):
        if gap == 0:
            break
        change = max(-x[i], min(gap, v * d - x[i]))
        gap -= change
        x[i] += change
    assert gap == 0
    return F(max(f, g) * d, w * n * (d - n)), x, d


def upper(a, b, c, x, d):
    v = F(0)
    for pre, post in zip(a, c):
        u = [z * d + t for z, t in zip(pre, x)]
        y = [(z + j) * d - t for z, j, t in zip(post, b, x)]
        p, q = sum(u), sum(y)
        v = max(v, F(sum(abs(i * q - j * p) for i, j in zip(u, y)), 2 * p * q))
    return v


def controls(a, b, c):
    # Evaluate the same positive-denominator intervals as the release adapters.
    z = sum(b)
    band = interval = tight = raw = F(0)
    for pre, post in zip(a, c):
        p, q = sum(pre), sum(post)
        pos = neg = low = high = F(0)
        vanilla = clipped = 0
        for u, v, r in zip(pre, b, post):
            if not (u or v or r):
                continue
            l, h = F(u, p + z - v), F(u + v, p + v)
            j, k = F(r, q + z - v), F(r + v, q + v)
            pos += max(l - k, 0)
            neg += max(j - h, 0)
            low += max(l, j)
            high += min(h, k)
            left = u * q - (r + v) * (p + z)
            right = (u + v) * (q + z) - r * p
            vanilla += left if left >= 0 else -right if right < 0 else min(left, -right)
            clipped += max(0, left, -right)
        interval = max(interval, (pos + neg) / 2)
        band = max(band, pos, neg, low - 1, 1 - high)
        tight = max(tight, F(clipped, 2 * (p + z) * (q + z)))
        raw = max(raw, F(vanilla, 2 * (p + z) * (q + z)))
    return band, interval, tight, raw


def checked(q, eps, total=None):
    ans = ENGINE.query(q, eps, total=total)
    if ans["status"] != "undecided":
        assert verify(ans["proof"], q, epsilon=eps, total=total) == (ans["status"] == "positive")
    return ans


def compatible(q, e):
    # A guessed total can supply a witness, never evidence of a shift.
    candidate = sum(map(F, q["B"])) / 2
    fixed = checked(q, e, total=candidate)
    if fixed["status"] != "negative":
        return None
    proof = dict(
        q, found=False, kind="feasible", epsilon=str(e), allocation=fixed["proof"]["allocation"]
    )
    assert verify(proof, q, epsilon=e, total=None) is False
    return proof


D = 1 << 40


def affine(a, b, c, x, weights, gradients):
    """Exact tangent to a nonnegative mixture of *unnormalized* excesses.

    For row k write p=sum(A), W=sum(P), P=A+B+C. The excess at e is
    |W(A+x)-(p+s)P|_1/2 - e*(p+s)*(W-p-s). Use an alpha in [-1,1]
    for the absolute value and the tangent to e*s^2 at sum(x)/D.
    Any nonnegative weights suffice. The returned coefficients have
    common positive factor 2*D^2; normalization of weights is unnecessary.
    """
    totals = [sum(l) + sum(b) + sum(r) for l, r in zip(a, c, strict=True)]
    raw = [max(0.0, float(v)) / w**2 for v, w in zip(weights, totals, strict=True)]
    largest = max(raw)
    if largest == 0:
        return None
    s = sum(x)
    independent = linear = slope = 0
    coeff = [0] * len(b)
    for l, r, w, v, al in zip(a, c, totals, raw, gradients, strict=True):
        weight = round(D * (v / largest))
        if not weight:
            continue
        alpha = [min(D, max(-D, round(float(t) * D))) for t in al]
        p = sum(l)
        dot = sum(t * (u + y + z) for t, u, y, z in zip(alpha, l, b, r, strict=True))
        independent += weight * (w * sum(t * u for t, u in zip(alpha, l, strict=True)) - p * dot)
        linear += weight * ((p * p - p * w) * D * D - s * s)
        slope += weight * ((2 * p - w) * D + 2 * s)
        for j, t in enumerate(alpha):
            coeff[j] += weight * (w * t - dot)
    return independent * D, 2 * linear, [t * D for t in coeff], 2 * slope * D


def certified(tangent, b, idx):
    constant, linear, coeff, slope = tangent
    e = GRID[idx]
    n, d = e.numerator, e.denominator
    offset = n * slope
    return (
        d * constant
        + n * linear
        + sum(v * min(0, d * u + offset) for v, u in zip(b, coeff, strict=True))
        > 0
    )


def bracket(q, a, b, c, lo, hi):
    """Narrow an existing bracket. Grid indices below lo are positive, >=hi negative."""
    calls = fallback = 0
    if lo < hi:
        hi = min(hi, bisect_left(GRID, upper(a, b, c, b, 2)))
    assert lo <= hi
    if lo < hi:
        assert sum(b) > 0
        for attempt in range(3):
            if hi == lo:
                break
            idx = (lo + hi) // 2 if not attempt else hi - 1
            calls += 1
            try:
                proposal = solve(a, b, c, float(GRID[idx]))
                x = [
                    min(D * limit, max(0, round(D * float(v))))
                    for limit, v in zip(b, proposal["allocation"], strict=True)
                ]
                tangent = affine(a, b, c, x, proposal["weights"], proposal["subgradients"])
            except (RuntimeError, ArithmeticError, ValueError):
                break
            previous = lo, hi
            hi = min(hi, bisect_left(GRID, upper(a, b, c, x, D)))
            assert lo <= hi
            if lo == hi:
                break
            if tangent is not None:
                if certified(tangent, b, hi - 1):
                    lo = hi
                    break
                left, right = lo, hi - 1
                while left < right:
                    probe = (left + right) // 2
                    if certified(tangent, b, probe):
                        left = probe + 1
                    else:
                        right = probe
                lo = left
            if (lo, hi) == previous and attempt:
                break
    while lo < hi:
        idx = (lo + hi) // 2
        ans = checked(q, GRID[idx])
        fallback += 1
        if ans["status"] == "undecided":
            ans = ENGINE.query(q, GRID[idx], method="full")
            if ans["status"] == "undecided":
                if compatible(q, GRID[idx]) is not None:
                    hi = idx
                    continue
                break
            assert verify(ans["proof"], q, epsilon=GRID[idx]) == (ans["status"] == "positive")
        if ans["status"] == "positive":
            lo = idx + 1
        else:
            hi = idx
    return lo, hi, calls, fallback
