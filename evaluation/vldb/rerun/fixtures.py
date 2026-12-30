"""Deterministic, distinct and strictly nested integer histogram queries."""

import hashlib
import json
from fractions import Fraction as F

import numpy as np

CFG = {
    "fixture_seeds": [
        24101,
        24102,
        24103,
        24104,
        24105,
        24106,
        24107,
        24108,
        24109,
        24110,
        24111,
        24112,
        24113,
        24114,
        24115,
        24116,
    ],
    "order_seeds": [2026122401, 2026122402, 2026122403],
    "k_levels": [2, 4, 8, 16, 32, 64, 128],
    "m_levels": [8, 16, 32, 64, 128, 256, 512],
    "fixed_k": 8,
    "fixed_m": 32,
    "cases": {
        "early_compatible": [100, 360],
        "early_shift": [1900, 3380],
        "joint_compatible": [780, 1800],
        "joint_shift": [780, 2200],
    },
    "threshold": "1/10",
}
LEVELS = [(k, CFG["fixed_m"]) for k in CFG["k_levels"]] + [
    (CFG["fixed_k"], m) for m in CFG["m_levels"] if m != CFG["fixed_m"]
]
BOUNDARY = 4096 * 10000
ORDER = np.array([int(f"{i:06b}"[::-1], 2) for i in range(64)])


def base(seed, kind):
    rng = np.random.default_rng(seed)
    a = rng.integers(4, 13, size=(2, 128))
    weights = rng.permuted(np.concatenate([a, 16 - a], axis=1), axis=1).reshape(512)
    d1, d2 = (int(x) for x in np.array(CFG["cases"][kind]) + rng.integers(-10, 11, 2))
    i = np.arange(64)
    lengths = np.r_[4000 + 10 * i, 9000 - 10 * i[::-1]]
    shifts = np.r_[d1 + i, d2 - i[::-1]]
    group_sign = np.repeat([1, -1], 256)
    # Each independent perturbation has zero sum within each of the two groups.
    e = rng.integers(-12, 13, size=(2, 128, 2, 128))
    noise = rng.permuted(np.concatenate([e, -e], axis=-1), axis=-1).reshape(2, 128, 512)
    b = 10000 * weights
    a = weights * (lengths[:, None] - 2 * shifts[:, None] * group_sign) + noise[0]
    c = weights * (lengths[:, None] + 2 * shifts[:, None] * group_sign) + noise[1]
    return a, b, c


def resize(arrays, k, m):
    a, b, c = arrays
    h = ORDER[: k // 2]
    keep = np.sort(np.r_[h, 127 - h])
    return (
        a[keep].reshape(k, m, -1).sum(axis=2),
        b.reshape(m, -1).sum(axis=1),
        c[keep].reshape(k, m, -1).sum(axis=2),
    )


def oracle(a, b, c):
    """Endpoint lower bound and exact matching primal witness, without CoCert."""
    k, m = a.shape
    g = m // 2
    z = int(b.sum())
    assert z == BOUNDARY and 2 * int(b[:g].sum()) == z
    assert min(a.min(), b.min(), c.min()) > 0
    assert np.diff(a, axis=0).min() > 0 and np.diff(c, axis=0).min() > 0
    totals = a.sum(1)
    assert np.array_equal(totals, c.sum(1))
    assert int(totals.sum()) * 20 == 13 * k * z
    assert np.all(a[:, :g].sum(1) + c[:, :g].sum(1) == totals)
    d1, d2 = [F(int(c[i, :g].sum() - a[i, :g].sum()), 2 * z) for i in (0, -1)]
    assert F(int(totals[0]), z) == F(2, 5) and F(int(totals[-1]), z) == F(9, 10)
    lower = 2 * (d2 - d1) / F(23, 10)
    y = d1 + F(9, 20) * lower
    assert 0 < y < F(1, 4)
    # At s=1/2 the two window denominators agree. Use exact integer arithmetic.
    p, q = (4 * y).as_integer_ratio()
    assert q <= 230000
    num = (a - c) * q + p * np.r_[b[:g], -b[g:]]
    raw = np.abs(num).sum(1)
    values = [F(int(n), q * (2 * int(t) + z)) for n, t in zip(raw, totals)]
    assert values[0] == values[-1] == max(values) == lower
    assert all(v < lower for v in values[1:-1])
    return lower


def inputs(seeds, levels=LEVELS):
    for seed in seeds:
        for kind in CFG["cases"]:
            arrays = base(seed, kind)
            prior = None
            for k, m in levels:
                a, b, c = resize(arrays, k, m)
                value = oracle(a, b, c)
                assert prior is None or value == prior
                prior = value
                expected = "positive" if value > F(CFG["threshold"]) else "negative"
                assert (expected == "positive") == kind.endswith("_shift")
                key = f"{seed}-{kind}-{k}-{m}"
                q = dict(query_id=key, A=a.tolist(), B=b.tolist(), C=c.tolist())
                checksum = hashlib.sha256(json.dumps(q, separators=(",", ":")).encode()).hexdigest()
                yield (
                    q,
                    dict(
                        seed=seed,
                        case=kind,
                        k=k,
                        m=m,
                        r=str(value),
                        expected=expected,
                        sha256=checksum,
                    ),
                )
