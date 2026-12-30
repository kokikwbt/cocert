"""Direct rank-one QP for the shared split decision (CoCert, Corollary 4).

Outputs are floating-point candidates. Only the caller's exact rational
verification can authorize an answer. Inputs here are numerical, not strings.
"""

from time import perf_counter

import clarabel
import numpy as np
from scipy import sparse


def matrices(before, boundary, after, epsilon):
    """Use the same normalization and row factors as the SOCP, with free eta."""
    A, B, C = (np.asarray(v, float) for v in (before, boundary, after))
    if A.ndim != 2 or A.shape != C.shape or B.shape != (A.shape[1],):
        raise ValueError("Common bins required")
    if any(not np.isfinite(v).all() or (v < 0).any() for v in (A, B, C)):
        raise ValueError("Nonnegative finite inputs required")
    if min(A.sum(1)) <= 0 or min(C.sum(1)) <= 0 or B.sum() <= 0 or not 0 <= epsilon < 1:
        raise ValueError("Positive cores, nonempty boundary and threshold in [0,1) required")
    scale = B.sum()
    A, B, C = A / scale, B / scale, C / scale
    K, M = A.shape
    N = K * M
    # Columns x, h, s, eta. Rows: s=sum(x), box, +/- inequalities, K epigraph rows.
    si, eta = M + N, M + N + 1
    n = eta + 1
    ac, cc, bc = A.sum(1), C.sum(1), B.sum()
    W, P = ac + bc + cc, A + B + C
    T = 1 / np.minimum(ac * (cc + bc), (ac + bc) * cc)
    kk, jj = np.repeat(np.arange(K), M), np.tile(np.arange(M), K)
    j = np.arange(M)
    h = M + np.arange(N)
    pos = 1 + 2 * M + np.arange(N)
    neg = pos + N
    groups = 1 + 2 * M + 2 * N + np.arange(K)
    rows = np.r_[
        np.zeros(M + 1, int),
        1 + j,
        1 + M + j,
        pos,
        pos,
        pos,
        neg,
        neg,
        neg,
        groups[kk],
        groups,
        groups,
    ]
    cols = np.r_[
        j,
        si,
        j,
        j,
        jj,
        np.full(N, si),
        h,
        jj,
        np.full(N, si),
        h,
        h,
        np.full(K, si),
        np.full(K, eta),
    ]
    # h >= |T m|; 0.5 sum h + epsilon T (ac - cc - bc) s - T eta <= epsilon T ac (cc+bc).
    values = np.r_[
        -np.ones(M),
        1.0,
        -np.ones(M),
        np.ones(M),
        T[kk] * W[kk],
        -T[kk] * P.ravel(),
        -np.ones(N),
        -T[kk] * W[kk],
        T[kk] * P.ravel(),
        -np.ones(N),
        np.full(N, 0.5),
        epsilon * T * (ac - cc - bc),
        -T,
    ]
    mat = sparse.csc_matrix((values, (rows, cols)), shape=(1 + 2 * M + 2 * N + K, n))
    mat.eliminate_zeros()
    nc = (T[:, None] * (A * (cc + bc)[:, None] - ac[:, None] * (C + B))).ravel()
    rhs = np.r_[0.0, np.zeros(M), B, -nc, nc, epsilon * T * ac * (cc + bc)]
    objective = np.zeros(n)
    objective[eta] = 1.0
    # Both APIs minimize 0.5 u^T H u + c^T u.
    H = sparse.csc_matrix(([2.0 * epsilon], ([si], [si])), shape=(n, n))
    return H, objective, mat, rhs, (scale, A, B, C, W, T, pos, neg, groups)


def clarabel_qp(H, objective, mat, rhs):
    cones = [clarabel.ZeroConeT(1), clarabel.NonnegativeConeT(len(rhs) - 1)]
    settings = clarabel.DefaultSettings()
    settings.verbose = False
    settings.max_threads = 1
    settings.tol_gap_abs = settings.tol_gap_rel = settings.tol_feas = 1e-10
    solver = clarabel.DefaultSolver(H, objective, mat, rhs, cones, settings)
    start = perf_counter()
    result = solver.solve()
    elapsed = perf_counter() - start
    if str(result.status) not in ("Solved", "AlmostSolved"):
        raise RuntimeError("Clarabel QP: " + str(result.status))
    return (
        np.asarray(result.x),
        np.asarray(result.z),
        result.obj_val,
        result.obj_val_dual,
        result.iterations,
        str(result.status),
        elapsed,
    )


def solve(before, boundary, after, epsilon=0.1):
    started = perf_counter()
    H, c, mat, rhs, data = matrices(before, boundary, after, epsilon)
    scale, A, B, C, W, T, pos, neg, groups = data
    K, M = A.shape
    assembled = perf_counter()
    primal, z, value, lower, iterations, status, elapsed = clarabel_qp(H, c, mat, rhs)
    returned = perf_counter()
    if not all(np.isfinite(v).all() for v in (primal, z, value, lower)):
        raise ArithmeticError("Nonfinite QP proposal")
    x = np.clip(primal[:M], 0, B)
    left, right = A.sum(1) + x.sum(), C.sum(1) + (B - x).sum()
    residual = (
        0.5 * np.abs((A + x) * right[:, None] - (C + B - x) * left[:, None]).sum(1)
        - epsilon * left * right
    )
    lam = np.maximum(z[groups], 0)
    alpha = np.divide(
        2 * (z[pos] - z[neg]).reshape(K, M),
        lam[:, None],
        out=np.zeros((K, M)),
        where=lam[:, None] > 1e-12,
    )
    # Gradients are with respect to the original, unscaled g_k.
    weights = lam * T * W**2
    if weights.sum() > 0:
        weights /= weights.sum()
    return dict(
        value=float(value),
        lower=float(lower),
        upper=float(residual.max()),
        allocation=x * scale,
        weights=weights,
        subgradients=np.clip(alpha, -1, 1),
        status=status,
        iterations=iterations,
        variables=len(c),
        constraints=len(rhs),
        nnz=mat.nnz,
        assembly_seconds=assembled - started,
        setup_seconds=returned - assembled - elapsed,
        solve_seconds=elapsed,
        seconds=perf_counter() - started,
    )
