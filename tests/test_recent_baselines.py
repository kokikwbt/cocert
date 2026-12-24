"""Check comparison semantics of the optional comparison adapters."""

from fractions import Fraction
import importlib.util

import pytest

from cocert.baselines.recent import adaptive_lp, conditional_lp, eris_lp, minimum_tv_bounds, mmd_tv

QUERY = {'A': [[1, 0], [1, 2]], 'B': [1, 1], 'C': [[0, 1], [2, 1]]}


@pytest.mark.skipif(importlib.util.find_spec('networkx') is None, reason='Optional core-distance dependency')
def test_independent_cores_do_not_certify_shared_conflict():
    assert all(Fraction(v) == 0 for v in minimum_tv_bounds(QUERY)['bounds'])
    assert conditional_lp(QUERY)['status'] == 'positive'
    assert conditional_lp(QUERY, total=1)['status'] == 'positive'


@pytest.mark.skipif(importlib.util.find_spec('osqp') is None, reason='Optional OSQP dependency')
def test_linear_adapter_requires_a_known_total():
    assert eris_lp(QUERY)['status'] == 'not_applicable'
    assert eris_lp(QUERY, total=1)['status'] == 'positive'


@pytest.mark.parametrize('decide', (conditional_lp, adaptive_lp))
def test_conditional_search_checks_both_answers(decide):
    assert decide(QUERY)['status'] == 'positive'
    assert decide(QUERY, '3/2')['status'] == 'negative'


def test_mmd_tv_is_a_one_sided_certificate():
    query = {'A': [[20, 0]], 'B': [0, 0], 'C': [[0, 20]]}
    assert mmd_tv(query, total=0)['status'] == 'positive'
    assert mmd_tv(query, total=0, bandwidth='median')['status'] == 'positive'
    assert mmd_tv(QUERY)['status'] == 'not_applicable'


@pytest.mark.parametrize("tight_transport", [False, True])
def test_uncapped_lp_checks_the_extreme_allocations(tight_transport):
    query = {'A': [[0, 1]], 'B': [1, 0], 'C': [[1, 1]]}
    result = adaptive_lp(query, '0', time_limit=None, max_calls=None, check_endpoints=True,
                         tight_transport=tight_transport)
    assert result['status'] == 'negative'
    assert result['route'] == 'verified_endpoint'
    assert result['allocation'] == ['1', '0']
    assert result['lp_calls'] == 1


def test_uncapped_symbolic_solves_the_shared_predicate():
    pytest.importorskip('z3')
    from cocert.baselines.symbolic import decide

    assert decide(QUERY, '1/10', timeout_ms=None)['status'] == 'positive'
    assert decide(QUERY, '1/3', timeout_ms=None)['status'] == 'negative'


def test_transport_bound_preserves_a_shared_positive():
    result = adaptive_lp(QUERY, '1/10', time_limit=None, max_calls=None,
                         check_endpoints=True, tight_transport=True)
    assert result['status'] == 'positive'
