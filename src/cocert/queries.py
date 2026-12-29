"""Count-only queries using the A, B and C histograms from Problem 1.

Split totals are supplied separately. Hidden fields such as ``fine`` and
``total`` inside a query never become information available to the solver.
"""

from collections.abc import Iterable
from decimal import Decimal, ROUND_CEILING, localcontext
from fractions import Fraction
import re


def rational_text(value):
    """Keep ordinary records unchanged and represent oversized ratios exactly."""
    try:
        return str(value)
    except ValueError:
        # Decimal formatting can fail after summing many small fractions.
        # Hexadecimal conversion is linear and needs no process-wide override.
        if not isinstance(value, (int, Fraction)):
            raise
        return f"{value.numerator:#x}/{value.denominator:#x}"


def parse_rational(value):
    """Decode a rational field, including the signed hexadecimal fallback."""
    try:
        return Fraction(value)
    except ValueError:
        if not isinstance(value, str) or not re.fullmatch(r"-?0x[0-9a-f]+/0x[0-9a-f]+", value):
            raise
        numerator, denominator = value.split("/")
        return Fraction(int(numerator, 16), int(denominator, 16))


def fraction_arrays(query):
    """Return exact rational left cores A, boundary B, and right cores C."""
    before = [[parse_rational(value) for value in row] for row in query["A"]]
    boundary = [parse_rational(value) for value in query["B"]]
    after = [[parse_rational(value) for value in row] for row in query["C"]]
    return before, boundary, after


def normalize(query):
    """Validate the counts and copy only public query fields."""
    before, boundary, after = fraction_arrays(query)
    if not boundary or not before or len(before) != len(after):
        raise ValueError("Nonempty arrays and matching scales required")
    if min(boundary) < 0 or any(
        len(row) != len(boundary) or min(row) < 0 or sum(row) <= 0
        for row in before + after
    ):
        raise ValueError("Common bins, nonnegative mass, and positive cores required")
    result = {name: query[name] for name in ("query_id", "dataset") if name in query}
    result.setdefault("query_id", 0)
    result.update(
        A=[list(map(rational_text, row)) for row in before],
        B=list(map(rational_text, boundary)),
        C=[list(map(rational_text, row)) for row in after],
    )
    return result


def numeric_arrays(query):
    """Convert validated counts for numerical proposals, never for checking."""
    import numpy as np

    exact = fraction_arrays(query)
    arrays = tuple(np.array(values, dtype=float) for values in exact)
    if any(not np.isfinite(array).all() for array in arrays):
        raise FloatingPointError("Counts outside the floating-point proposal range")
    # Retain a genuinely empty boundary. Only a positive mass disappearing
    # during conversion constitutes a numerical failure.
    A, B, C = arrays
    if (not B.any() and any(exact[1])) or not A.any(1).all() or not C.any(1).all():
        raise FloatingPointError("Histogram mass lost in floating-point conversion")
    return arrays


def threshold(value):
    """Parse a nonnegative exact TV threshold."""
    epsilon = parse_rational(value)
    if epsilon < 0:
        raise ValueError("Nonnegative threshold required")
    return epsilon


def split_total(value, boundary):
    """Validate an explicitly supplied total; None means unknown."""
    if value is None:
        return None
    total = parse_rational(value)
    if not 0 <= total <= sum(map(parse_rational, boundary)):
        raise ValueError("Supplied total outside boundary mass")
    return total


def thresholds(value, windows):
    """Validate a scalar threshold or one threshold per window pair."""
    if isinstance(value, (str, bytes)) or not isinstance(value, Iterable):
        values = [threshold(value)] * windows
    else:
        values = [threshold(item) for item in value]
    if windows < 1 or len(values) != windows:
        raise ValueError("One nonnegative threshold per window required")
    return values


def calibration_inputs(query, effect, alpha, total, denominator):
    """Require observation counts and a valid sampling-threshold contract."""
    before, boundary, after = fraction_arrays(normalize(query))
    if any(
        value.denominator != 1 for row in before + [boundary] + after for value in row
    ):
        raise ValueError("Calibration requires integral observation counts")
    total = split_total(total, boundary)
    if total is not None and total.denominator != 1:
        raise ValueError("Calibration requires an integral split count")
    effect, alpha = threshold(effect), Fraction(alpha)
    if not 0 < alpha < 1:
        raise ValueError("Error probability must lie strictly between zero and one")
    if (
        isinstance(denominator, bool)
        or not isinstance(denominator, int)
        or denominator < 1
    ):
        raise ValueError("Positive integer grid denominator required")
    return before, boundary, after, effect, alpha, total


def rounded_threshold(effect, radius, denominator):
    """Round effect plus a decimal radius upward on the rational grid."""
    base = effect * denominator
    whole = base.numerator // base.denominator
    remainder = base - whole
    if isinstance(radius, int) and radius == 0:
        return Fraction(whole + bool(remainder), denominator)
    with localcontext() as context:
        context.prec = 80
        value = radius * denominator + Decimal(remainder.numerator) / Decimal(
            remainder.denominator
        )
        ticks = whole + int(value.to_integral_value(rounding=ROUND_CEILING)) + 1
    return Fraction(ticks, denominator)
