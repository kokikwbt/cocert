"""Independent input/proof contracts and cross-solver consistency."""

import copy
from fractions import Fraction as F
from pathlib import Path
import random
import subprocess
import sys
import pytest
from cocert.api import Engine, compare
from cocert.io import rows, indexed, replay
from cocert.verification import verify

ROOT = Path(__file__).resolve().parents[1]
TOY = list(rows(ROOT / "examples/toy.jsonl"))


def test_shared_completion_adds_a_certificate():
    r = compare(TOY[0])
    assert r["cocert_status"] == "positive"
    assert not any(v for k, v in r["certified"].items() if k != "cocert")


@pytest.mark.parametrize("q", TOY)
@pytest.mark.parametrize("epsilon", ("0", "1/10", "1"))
def test_matched_methods_and_fractional_counts(q, epsilon):
    engine = Engine()
    answers = [
        engine.query(q, epsilon, method=m)
        for m in (
            "cocert",
            "cocert-facets",
            "facets",
            "full",
            "decision",
            "simple-filter",
            "sharp-filter",
        )
    ]
    assert len({a["status"] for a in answers}) == 1
    assert answers[0]["status"] != "undecided"
    for answer in answers:
        assert verify(answer["proof"], q, epsilon=epsilon) == (
            answer["status"] == "positive"
        )


def test_random_nested_counts_agree_with_full_solver():
    rng = random.Random(20261021)
    engine = Engine()
    for i in range(40):
        a, c = [[rng.randint(1, 10) for _ in range(4)] for _ in range(2)]
        q = dict(
            query_id=i,
            A=[a, [v + rng.randint(0, 25) for v in a]],
            B=[rng.randint(0, 10) for _ in a],
            C=[c, [v + rng.randint(0, 25) for v in c]],
        )
        answers = [
            engine.query(q, method=m) for m in ("cocert", "full", "decision", "facets")
        ]
        assert len({a["status"] for a in answers}) == 1
        assert answers[0]["status"] != "undecided"


def test_exact_input_threshold_and_condition_binding():
    q = TOY[0]
    engine = Engine()
    p = engine.query(q)["proof"]
    changed = copy.deepcopy(q)
    changed["B"][0] += 1
    with pytest.raises(AssertionError):
        verify(p, changed, epsilon="1/10")
    with pytest.raises(AssertionError):
        verify(p, q, epsilon="3/10")
    known = engine.query(q, total=13)["proof"]
    assert verify(known, q, total=13, epsilon="1/10") is True
    with pytest.raises(AssertionError):
        verify(known, q, total=12)
    with pytest.raises(AssertionError):
        verify(known, q)
    assert engine.query(dict(q, total=0, fine=[0] * 3))["proof"] == p


@pytest.mark.parametrize(
    "boundary,total,epsilon,stage,kind,allocation",
    [
        ([1, 1], 0, "1/10", "known_single", "single", ["0", "0"]),
        ([1, 1], 2, "1/10", "known_single", "single", ["1", "1"]),
        ([2, 2], 2, "1/3", "known_feasible", "feasible", ["1", "1"]),
        ([1, 1], 1, "1/3", "known_solver", "feasible", ["1/3", "2/3"]),
        ([1, 1], 1, "1/10", "known_solver", "support", None),
        (["1/3", "1/5"], "1/3", "1/10", "known_single", "single", ["2/15", "1/5"]),
    ],
)
def test_fixed_totals_are_reused(
    monkeypatch, boundary, total, epsilon, stage, kind, allocation
):
    from cocert import api
    from cocert.backends import fixed_certificates

    q = dict(A=[[1, 0], [1, 2]], B=boundary, C=[[0, 1], [2, 1]])
    a, b, c = api.fraction_arrays(q)
    # Count only the histograms passed to the solver. The independent checker
    # must still reconstruct and validate its own denominators.
    calls = {id(row): 0 for row in [*a, b, *c]}

    def counted_sum(values):
        if id(values) in calls:
            calls[id(values)] += 1
        return sum(values)

    monkeypatch.setattr(api, "fraction_arrays", lambda _: (a, b, c))
    for module in (api, fixed_certificates):
        monkeypatch.setattr(module, "sum", counted_sum, raising=False)
    result = Engine().query(q, epsilon, total=total)
    proof = result["proof"]
    assert result["stage"] == stage
    assert proof["kind"] == kind and proof.get("allocation") == allocation
    assert verify(proof, q, total=total, epsilon=epsilon) == (kind != "feasible")
    assert all(calls[id(row)] == 1 for row in a + c)
    assert calls[id(b)] == 0  # Engine.query already computed the boundary mass.


def test_tampered_witness_is_rejected():
    p = Engine().query(TOY[0])["proof"]
    if p["kind"] == "support":
        p["bound"] = str(F(p["bound"]) + 1)
    else:
        p["value"] = "100"
    with pytest.raises(AssertionError):
        verify(p)


@pytest.mark.skipif(not hasattr(sys, "set_int_max_str_digits"), reason="Integer encoding limit unavailable")
def test_large_support_is_recovered_with_a_common_denominator(monkeypatch):
    from cocert import _certificate

    bins = 256
    query = dict(query_id="large-support", A=[[10] * (bins // 2) + [0] * (bins // 2)],
                 B=[1] * bins, C=[[0] * (bins // 2) + [10] * (bins // 2)])
    rng = random.Random(2811)
    support = [(.75 + rng.random() * .24) * (1 if j < bins // 2 else -1) for j in range(bins)]
    proposal = dict(kind="support", found=True, stage="solver", weights=[1], subgradients=[support])
    engine = Engine()
    monkeypatch.setattr(engine, "propose", lambda *args: proposal)
    searches = []
    original = _certificate.minimizing_total

    def track(boundary, gradient, curvature):
        searches.append(max(v.denominator.bit_length() for v in gradient))
        return original(boundary, gradient, curvature)

    monkeypatch.setattr(_certificate, "minimizing_total", track)
    previous_limit = sys.get_int_max_str_digits()
    try:
        sys.set_int_max_str_digits(640)
        result = engine.query(query)
        assert result["proof"]["compact_support"]
        assert len(searches) == 1 and searches[0] < 128
        assert verify(result["proof"], query, epsilon="1/10")
    finally:
        sys.set_int_max_str_digits(previous_limit)


def test_denominator_guard_counts_only_active_distinct_factors(monkeypatch):
    from cocert import _certificate

    rng = random.Random(2811)
    row = [F(rng.random()).limit_denominator(10**9) for _ in range(256)]
    shared = [F(1, 3)] * len(row)
    monkeypatch.setattr(sys, "get_int_max_str_digits", lambda: 640)
    assert not _certificate._prefer_compact([1, 0], [shared, row])
    assert _certificate._prefer_compact([0, 1], [shared, row])
    monkeypatch.setattr(sys, "get_int_max_str_digits", lambda: 0)
    assert not _certificate._prefer_compact([1], [row])


def test_compact_rounding_loses_margin_then_original_proof_succeeds(monkeypatch):
    from cocert import _certificate

    q = dict(query_id="narrow", A=[[10, 0]], B=[1, 1], C=[[0, 10]])
    # The exact 1/3 slope has a positive margin. Rounding to 44 bits loses it.
    proposal = dict(kind="support", found=True, stage="solver", weights=[1],
                    subgradients=[[1 / 3, -1 / 3]])
    epsilon = F(3, 11) - F(1, 10**15)
    monkeypatch.setattr(_certificate, "_prefer_compact", lambda *_: True)
    monkeypatch.setattr(_certificate.full, "threshold_residual",
                        lambda *a, **kw: pytest.fail("unexpected solve"))
    with pytest.raises(AssertionError):
        _certificate.certificate(q, epsilon, candidate=proposal, _compact=True, _probe=True)
    proof = _certificate.certificate(q, epsilon, candidate=proposal)
    assert "compact_support" not in proof
    assert F(proof["bound"]) == F(1, 4 * 10**15)
    assert verify(proof, q, epsilon=epsilon)


@pytest.mark.parametrize("total,expected", [(1, "negative"), (None, "positive")])
def test_large_derived_rationals_survive_json_and_offline_checks(total, expected, tmp_path):
    # Each input fits in 91 decimal digits. Their sum has a 19,240-bit denominator.
    from math import factorial
    from cocert.io import write_rows

    limit = sys.get_int_max_str_digits()
    tail = [F(1, 1 + i * factorial(64)) for i in range(1, 65)]
    if total is None:
        t = list(map(str, tail))
        q = dict(query_id=1, A=[[1, 0, *t], [1, 1, *t]], B=[5, 1] + [0] * 64,
                 C=[[0, 8, *t], [4, 8, *t]])
    else:
        cores = [[1] * 64, [2] * 64]
        q = dict(query_id=1, A=cores, B=[str(1 + v) for v in tail], C=cores)

    record = Engine().query(q, total=total)
    assert record["status"] == expected
    queries, results = tmp_path / "queries.jsonl", tmp_path / "results.jsonl"
    write_rows(queries, [q])
    write_rows(results, [record])
    command = [sys.executable, "-I", "-S", str(ROOT / "scripts/verify_offline.py"),
               str(queries), str(results)]
    if total is not None:
        totals = tmp_path / "totals.jsonl"
        write_rows(totals, [dict(query_id=1, total=total)])
        command.extend(["--totals", str(totals)])
    subprocess.run(command, check=True, capture_output=True, text=True)
    proof = next(rows(results))["proof"]
    assert verify(proof, q, epsilon="1/10", total=total) == (expected == "positive")
    if total is None:
        proof["value"] = "0x0/0x1"
    else:
        proof["allocation"][0] = "0x2/0x1"
    with pytest.raises(AssertionError):
        verify(proof, q, epsilon="1/10", total=total)
    assert sys.get_int_max_str_digits() == limit


def test_rational_codec_keeps_sign_and_rejects_invalid_input():
    from cocert.queries import parse_rational, rational_text

    assert rational_text(F(-2, 3)) == "-2/3"
    for v in (10**5000, F(-1, 10**5000), F(10**5000 + 1, 3)):
        encoded = rational_text(v)
        assert parse_rational(encoded) == v
        if 0 < sys.get_int_max_str_digits() <= 5000:
            n, d = encoded.split("/")
            assert F(int(n, 16), int(d, 16)) == v
    for bad in ("0x3/", "0x3/-0x2", "3/0x2", "0x2/0x1junk", "not a number"):
        with pytest.raises(ValueError):
            parse_rational(bad)
    with pytest.raises(ZeroDivisionError):
        parse_rational("0x1/0x0")
    with pytest.raises(ValueError, match="nonnegative mass"):
        Engine().query(dict(A=[[1]], B=["-0x1/0x2"], C=[[1]]))


@pytest.mark.parametrize("total", [None, 1])
def test_large_exact_threshold_preserves_support_and_input_binding(total):
    from cocert.queries import parse_rational

    q = dict(A=[[1, 0], [1, 2]], B=[1, 1], C=[[0, 1], [2, 1]])
    epsilon = F(1, 10**5000)
    result = Engine().query(q, epsilon, total=total)
    proof = result["proof"]
    assert result["status"] == "positive" and proof["kind"] == "support"
    assert parse_rational(proof["epsilon"]) == epsilon
    assert verify(proof, q, epsilon=epsilon, total=total)
    with pytest.raises(AssertionError, match="threshold mismatch"):
        verify(proof, q, epsilon=0, total=total)


def test_replay_requires_complete_unique_results():
    queries = indexed(ROOT / "examples/toy.jsonl")
    results = [dict(Engine().query(q), dataset=q["dataset"]) for q in queries.values()]
    assert replay(results, queries, epsilon="1/10")["queries"] == 4
    with pytest.raises(ValueError):
        replay(results[:-1], queries, epsilon="1/10")
    with pytest.raises(ValueError):
        replay(results + results[:1], queries, epsilon="1/10")


@pytest.mark.parametrize("fixture", ("toy", "real-small"))
def test_cli_comparisons_match_expected(fixture, tmp_path):
    output = tmp_path / "comparison.jsonl"
    call = subprocess.run(
        [
            sys.executable,
            "-m",
            "cocert.cli",
            "compare",
            str(ROOT / "examples" / f"{fixture}.jsonl"),
            "--output",
            str(output),
        ],
        capture_output=True,
        text=True,
    )
    assert call.returncode == 0, call.stderr
    assert list(rows(output)) == list(
        rows(ROOT / "expected" / f"{fixture}-comparison.jsonl")
    )


def test_cli_reports_malformed_json_with_its_line(tmp_path):
    bad_input = tmp_path / "queries.jsonl"
    bad_input.write_text('{"query_id": "valid"}\n{invalid}\n')
    call = subprocess.run(
        [sys.executable, "-m", "cocert.cli", "verify", str(bad_input), "unused.jsonl"],
        capture_output=True,
        text=True,
    )
    assert call.returncode == 2
    assert f"{bad_input}:2:2:" in call.stderr


def test_cli_rejects_a_saved_proof_under_a_different_threshold():
    call = subprocess.run(
        [
            sys.executable, "-m", "cocert.cli", "verify",
            str(ROOT / "examples/toy.jsonl"), str(ROOT / "examples/toy-proofs.jsonl"),
            "--epsilon", "3/10",
        ],
        capture_output=True,
        text=True,
    )
    assert call.returncode == 2
    assert "Proof/threshold mismatch" in call.stderr


def test_offline_verifier_works_without_site_packages():
    unknown = subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            str(ROOT / "scripts/verify_offline.py"),
            str(ROOT / "examples/toy.jsonl"),
            str(ROOT / "examples/toy-proofs.jsonl"),
        ],
        capture_output=True,
        text=True,
    )
    assert unknown.returncode == 0, unknown.stderr
    optimized = subprocess.run(
        [
            sys.executable,
            "-O",
            "-I",
            "-S",
            str(ROOT / "scripts/verify_offline.py"),
            str(ROOT / "examples/toy.jsonl"),
            str(ROOT / "examples/toy-proofs.jsonl"),
        ],
        capture_output=True,
        text=True,
    )
    assert optimized.returncode != 0 and "without -O" in optimized.stderr


def test_retained_archive_subtraction(tmp_path):
    pl = pytest.importorskip("polars")
    from cocert.archive import load_archive, construct

    path = tmp_path / "archive.parquet"
    pl.DataFrame(
        dict(
            series_id=[0] * 4,
            point_id=[0, 1, 2, 3],
            clock=[0.0, 10.0, 20.0, 30.0],
            b0=[0, 2, 5, 9],
            b1=[0, 3, 7, 12],
        )
    ).write_parquet(path)
    archive = load_archive(path, {"0": {"bins": 2}})
    q = construct(
        dict(
            series_id=0,
            cut_clock=15,
            outer_ids=[[0, 3]],
            request_id=0,
            dataset="test",
            unit="0",
            feature="test",
        ),
        archive,
    )
    assert q["A"] == [["2", "3"]] and q["B"] == ["3", "4"] and q["C"] == [["4", "5"]]


@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_known_screen_preserves_strict_threshold_and_first_tie(offset):
    q = dict(A=[[1, 0], [1, 0]], B=[1, 1], C=[[0, 1], [0, 1]])
    eps = F(4, 15) + F(offset, 10**20)
    result = Engine().query(q, eps, total=F(1, 2))
    assert result["status"] == ("positive" if offset < 0 else "negative")
    proof = result["proof"]
    assert proof["allocation"] == ["0", "1/2"]
    if offset < 0:
        assert proof["scale_index"] == 0
    assert verify(proof, q, total="1/2", epsilon=eps) == (offset < 0)


def test_known_screen_separates_candidates_rounded_to_the_same_float():
    q = dict(A=[[1, 0], [1 + F(1, 10**20), 0]], B=[1, 1], C=[[0, 1], [0, 1]])
    for eps in (F(4, 15), F(1, 10)):
        proof = Engine().query(q, eps, total=F(1, 2))["proof"]
        assert proof["scale_index"] == 1
        assert verify(proof, q, total="1/2", epsilon=eps)


def test_known_screen_retries_invalid_numerical_proposals(monkeypatch):
    from cocert import api

    q = dict(A=[[1, 0], [1, 2]], B=[1, 1], C=[[0, 1], [2, 1]])
    expected = Engine().query(q, "1/10", total=1)
    assert expected["stage"] == "known_solver"
    for hint in [("feasible", 0), ("single", [0])]:
        monkeypatch.setattr(api, "_known_proposal", lambda *args: hint)
        actual = Engine().query(q, "1/10", total=1)
        assert actual["proof"] == expected["proof"]
        assert actual["status"] == expected["status"]


def test_known_screen_falls_back_when_counts_exceed_float_range():
    q = dict(A=[[10**400, 0]], B=[1, 1], C=[[0, 10**400]])
    result = Engine().query(q, "1/10", total=1)
    assert result["stage"] == "known_single"
    assert verify(result["proof"], q, total=1, epsilon="1/10")


def test_known_screen_recovers_only_the_selected_exact_optimum(monkeypatch):
    from cocert import api

    original = api.single_optimum
    calls = []

    def counted(*args, **kwargs):
        calls.append(args)
        return original(*args, **kwargs)

    monkeypatch.setattr(api, "single_optimum", counted)
    q = dict(A=[[5, 5]] * 9, B=[2, 2], C=[[5, 5]] * 9)
    result = Engine().query(q, "1/10", total=2)
    assert len(calls) == 1
    assert result["stage"] == "known_feasible"
    assert verify(result["proof"], q, total=2, epsilon="1/10") is False


@pytest.mark.parametrize(
    "total,allocation", [(1, ["0", "6/11", "5/11"]), (2, ["5/11", "1", "6/11"])]
)
def test_known_screen_repairs_both_signs_in_bin_order(total, allocation):
    q = dict(A=[[4, 0, 0]], B=[1, 1, 1], C=[[0, 4, 0]])
    result = Engine().query(q, "7/10", total=total)
    assert result["stage"] == "known_feasible"
    assert result["proof"]["allocation"] == allocation
    assert verify(result["proof"], q, total=total, epsilon="7/10") is False


def test_unknown_total_and_full_lp_bypass_known_screen(monkeypatch):
    from cocert import api

    def unexpected_screen(*args):
        pytest.fail("Unexpected numerical screening")

    def unavailable(*args):
        calls.append(True)
        raise RuntimeError("solver unavailable")

    calls = []
    monkeypatch.setattr(api, "_known_proposal", unexpected_screen)
    monkeypatch.setattr(api.fixed, "minimum_shared_tv", unavailable)
    q = dict(A=[[5, 5]], B=[2, 2], C=[[5, 5]])
    assert Engine().query(q)["status"] == "negative"
    assert Engine().query(q, total=2, method="full")["status"] == "undecided"
    assert len(calls) == 1
