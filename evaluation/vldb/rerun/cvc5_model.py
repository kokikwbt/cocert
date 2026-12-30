"""Direct shared TV feasibility with cvc5 nonlinear real arithmetic."""

from fractions import Fraction
from time import perf_counter

import cvc5
from cvc5 import Kind

from cocert.baselines.recent.tv_query_common import fractions, thresholds
from cocert.baselines.symbolic import verify_allocation


def decide(query, epsilon, *, seed):
    """Keep the split total free and clear the positive denominators directly."""
    start = perf_counter()
    left_cores, boundary, right_cores = fractions(query)
    tolerances = thresholds(epsilon, len(left_cores))
    solver = cvc5.Solver()
    solver.setLogic("QF_NRA")
    solver.setOption("produce-models", "true")
    solver.setOption("seed", str(seed))
    real_sort = solver.getRealSort()
    term = solver.mkTerm
    constants = {}

    def number(value):
        if value not in constants:
            constants[value] = solver.mkReal(str(value))
        return constants[value]

    def sum_terms(terms):
        return term(Kind.ADD, *terms) if len(terms) > 1 else terms[0]

    allocation = [solver.mkConst(real_sort, f"x_{bin_index}") for bin_index in range(len(boundary))]
    total = solver.mkConst(real_sort, "split_total")
    solver.assertFormula(term(Kind.EQUAL, total, sum_terms(allocation)))
    for assigned, cap in zip(allocation, boundary):
        solver.assertFormula(term(Kind.GEQ, assigned, number(Fraction(0))))
        solver.assertFormula(term(Kind.LEQ, assigned, number(cap)))

    boundary_total = sum(boundary)
    for window, (left, right, tolerance) in enumerate(zip(left_cores, right_cores, tolerances)):
        left_total = term(Kind.ADD, number(sum(left)), total)
        right_total = term(Kind.SUB, number(sum(right) + boundary_total), total)
        absolute_bounds = []
        for bin_index, (a, b, c, assigned) in enumerate(zip(left, boundary, right, allocation)):
            left_bin = term(Kind.ADD, number(a), assigned)
            right_bin = term(Kind.SUB, number(c + b), assigned)
            residual = term(
                Kind.SUB,
                term(Kind.MULT, left_bin, right_total),
                term(Kind.MULT, right_bin, left_total),
            )
            bound = solver.mkConst(real_sort, f"abs_{window}_{bin_index}")
            solver.assertFormula(term(Kind.GEQ, bound, residual))
            solver.assertFormula(term(Kind.GEQ, bound, term(Kind.NEG, residual)))
            absolute_bounds.append(bound)
        limit = term(Kind.MULT, number(2 * tolerance), left_total, right_total)
        solver.assertFormula(term(Kind.LEQ, sum_terms(absolute_bounds), limit))

    solve_start = perf_counter()
    result = solver.checkSat()
    solve_seconds = perf_counter() - solve_start
    witness = None
    reason = None
    verified = False
    if result.isSat():
        status = "negative"
        values = solver.getValue(allocation)
        if all(value.isRealValue() for value in values):
            witness = [str(value.getRealValue()) for value in values]
            verified = verify_allocation(query, epsilon, witness)
            if not verified:
                raise ArithmeticError("cvc5 allocation fails the exact TV check")
        else:
            reason = "algebraic_model"
    elif result.isUnsat():
        status = "positive"
    else:
        status = "undecided"
        reason = str(result.getUnknownExplanation())
    return dict(
        status=status,
        smt_status=str(result),
        reason=reason,
        allocation=witness,
        rational_model_verified=verified,
        construction_seconds=solve_start - start,
        solve_seconds=solve_seconds,
    )
