"""Evaluate TV at one candidate split for use as a diagnostic."""

from ..queries import fraction_arrays, normalize
from ..verification import tv


def midpoint_tv(query):
    """Return the maximum TV across pairs for an equal split in every bin."""
    before, boundary, after = fraction_arrays(normalize(query))
    allocation = [mass / 2 for mass in boundary]
    return max(tv(a, boundary, c, allocation) for a, c in zip(before, after))
