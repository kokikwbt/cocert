"""Execution options for the same distribution shift query.

Algorithm 1 uses screening and a sparse SOCP for unknown totals, or a
fixed-total LP for known totals. The other options isolate solver and
screening components for local comparisons.
"""

METHODS = (
    "cocert",
    "cocert-facets",
    "facets",
    "full",
    "decision",
    "simple-filter",
    "sharp-filter",
)
SCREENED_KNOWN_METHODS = frozenset(
    {"cocert", "cocert-facets", "simple-filter", "sharp-filter"}
)
