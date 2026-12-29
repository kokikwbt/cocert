"""Coverage comparison under identical counts and split-total information."""

from ._split import minimum_exact
from .backends.fixed_certificates import single_optimum
from .baselines.audb import certify
from .baselines.density import query_bounds
from .queries import fraction_arrays, normalize, rational_text, split_total, threshold


def compare(query, epsilon="1/10", *, total=None):
    """Evaluate the six methods in Figure 3 on the same counts.

    Separate minimizes TV for each window pair independently. CoCert uses
    one split of the boundary histogram for every pair.
    """
    from .api import Engine

    query = normalize(query)
    epsilon = threshold(epsilon)
    total = split_total(total, query["B"])
    before, boundary, after = fraction_arrays(query)
    answer = Engine().query(query, epsilon, total=total)
    single_values = [
        (
            minimum_exact(a, boundary, c)["value"]
            if total is None
            else single_optimum(a, boundary, c, total)[0]
        )
        for a, c in zip(before, after)
    ]
    counts = dict(A=before, B=boundary, C=after)
    interval, band = query_bounds(counts, total)
    bounds = dict(
        interval=rational_text(interval),
        density_band=rational_text(band),
        separate=rational_text(max(single_values)),
    )
    decisions = dict(
        audb=certify(counts, epsilon, total),
        audb_plus=certify(counts, epsilon, total, tightened=True),
        interval=interval > epsilon,
        density_band=band > epsilon,
        separate=max(single_values) > epsilon,
        cocert=answer["status"] == "positive",
    )
    return dict(
        query_id=query["query_id"],
        epsilon=rational_text(epsilon),
        condition="unknown" if total is None else "known",
        bounds=bounds,
        certified=decisions,
        cocert_status=answer["status"],
    )
