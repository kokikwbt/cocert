"""Exercise the published records, table calculations and selective fresh runs."""

import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "evaluation/vldb"


def test_matched_selection_counts_repeated_requests(monkeypatch):
    monkeypatch.syspath_prepend(str(EVAL))
    from rerun.windows import FIELDS, summarize

    row = dict(zip(FIELDS, ["HydSys-PS6", "0", "positive", "1", "positive", "9", "2"]))
    result = summarize([row])
    assert result["overall"]["inputs"] == 2
    assert result["equal_duration"]["cocert3"] == 9
    assert result["overall"]["separate9"] == 9
    assert result["overall"]["gain3_pct"] is None
    with pytest.raises(AssertionError):
        summarize([row, row])
    with pytest.raises(AssertionError):
        summarize([dict(row, cocert9="negative")])


def test_paired_latency_aggregates_per_input(monkeypatch):
    monkeypatch.syspath_prepend(str(EVAL))
    from rerun.report import summarize_ablation

    rows = []
    for method, factor in (("CoCert (SOCP)", 1), ("Adaptive LP (HiGHS)", 3)):
        for screen in ("on", "off"):
            for i, times in enumerate(((1, 2, 50), (3, 8, 9), (9, 10, 11))):
                for rep, t in enumerate(times, 1):
                    rows.append(
                        dict(
                            scenario="A",
                            id=i,
                            method=method,
                            screen=screen,
                            solver_subset=str(int(i != 0)),
                            empty="0",
                            lp_calls="1",
                            rep=str(rep),
                            ms=str(t * factor),
                            status="negative",
                        )
                    )
    stats = summarize_ablation(rows, {("A", i) for i in range(3)})
    cell = stats["timings"]["sample"]["CoCert (SOCP)"]["on"]
    assert cell["median_ms"] == 8
    assert cell["p95_ms"] == pytest.approx(9.8)
    assert stats["matched_screen"]["Adaptive LP (HiGHS)"] == dict(median_ratio=3, cocert_faster=2)


def test_render_published_source_archive(tmp_path):
    pytest.importorskip("matplotlib")
    archive = tmp_path / "source.zip"
    subprocess.run(
        [sys.executable, "scripts/package_release.py", "--output", archive], cwd=ROOT, check=True
    )
    with ZipFile(archive) as bundle:
        bundle.extractall(tmp_path)
    subprocess.run(
        [sys.executable, "evaluation/vldb/render.py", "--out", "rendered"], cwd=tmp_path, check=True
    )
    out = tmp_path / "rendered"
    result = json.loads((out / "results.json").read_text())
    assert not json.loads((out / "manifest.json").read_text())["skipped_figures"]
    figures = sorted((out / "figures").glob("*.pdf"))
    assert len(figures) == 7 and all(p.read_bytes().startswith(b"%PDF-") for p in figures)
    assert result["q1"]["window_selection"]["overall"]["undecided9"] == 1
    assert result["q1"]["compatible_reference_positives"] == 74591
    assert result["q1"]["reference_status"]["negative"] == 74590
    scenarios = result["q1"]["scenarios"]
    assert scenarios["HydSys-PS6"]["gain_pp"] == 15.80
    assert scenarios["HydSys-PS6"]["known_gain_pp"] == 11.59
    assert scenarios["OYICD-LE"]["recall_ceiling_pct"] == 22.29
    assert result["q1"]["integer_by_scenario"]["OYICD-FS"]["positive"] == 5
    assert set(result["q2"]["table_5"]) == {"compatible", "one", "shared"}
    assert result["q2"]["two_pair_proofs"] == 8682
    assert result["q3"]["shared_solved"] == 7840
    for key, count in (
        ("checkpoint-data", 7),
        ("grid-recall", 6),
        ("grid-evidence", 3),
        ("solver-ablation", 4),
    ):
        with (out / "tables" / (key + ".csv")).open() as stream:
            assert len(list(csv.DictReader(stream))) == count
    tex = out / "tables"
    assert (
        "CoCert (SOCP) & 3.28 & 1.97 & 6.53 & 2.78 & 4.07"
        in (tex / "solver-ablation.tex").read_text()
    )
    assert r"\newcommand{\procScreen}{InitialScreen}" in (tex / "notation.tex").read_text()
    with (tex / "grid-recall.csv").open() as stream:
        recall = {row["scenario"]: row for row in csv.DictReader(stream)}
    assert set(recall) == set(scenarios) - {"Eurostat"}
    for name, row in recall.items():
        base = scenarios[name]
        n = base["reference_positives"]
        for field, prefix in (("without_total", ""), ("with_total", "known_")):
            columns = [row[prefix + key] for key in ("separate_pct", "cocert_pct", "gain_pp")]
            if field not in base:
                assert columns == ["", "", ""]
                continue
            a, b = base[field]["separate"], base[field]["cocert"]
            assert list(map(float, columns)) == pytest.approx([100 * a / n, 100 * b / n, 100 * (b - a) / n])
    assert "AU-DB+" not in (tex / "table-methods.tex").read_text()
    assert (tex / "table-notation.tex").is_file()
    assert (tex / "notation.tex").is_file()


def test_published_tables_without_external_packages(tmp_path):
    """Pin the complete manuscript fragments, including captions, order and rounding."""
    out = tmp_path / "paper"
    subprocess.run(
        [sys.executable, "-I", "-S", "evaluation/vldb/render.py", "--tables-only", "--out", out],
        cwd=ROOT, check=True,
    )
    assert not (out / "figures").exists()
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["tables_only"] and manifest["matplotlib"] is None
    expected = {
        "checkpoint-data": "d8ccfac0f9247f870c43e468051df14b960f5ea4c7a58c2397bd135d53ae153e",
        "grid-recall": "87bcc42fe81249fc155ffb3f61cacaa08c273852cfca2159afdb91482ca465ae",
        "grid-evidence": "7337865e75de48e789558e987382fdda889c4e0093ba7236e186cb9ebff157bd",
        "solver-ablation": "31919ca7dbc67174f85d6a0e71d5624854520a86b9c4a0836f7a692fc0544e31",
    }
    for name, digest in expected.items():
        path = f"tables/{name}.tex"
        assert hashlib.sha256((out / path).read_bytes()).hexdigest() == digest
        assert manifest["outputs"][path] == digest


def test_reference_denominator_and_rounding_for_new_runs(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(EVAL))
    from publication import tables

    def scenario(n):
        return dict(
            requests=10, distinct=9, nine_pairs=7, reference_positives=n, separate=0, cocert=0
        )

    scores = dict(scenario(6), separate=1, cocert=2)
    known = dict(scenario(6), separate=2, cocert=4)
    q1 = dict(
        scenarios={
            "Chicago Crimes": scenario(0),
            "Eurostat": scenario(None),
            "HydSys-PS6": scores,
            "Scania": scenario(4),
        },
        known_by_scenario={"HydSys-PS6": known},
    )
    tables.render(tmp_path, q1, None, None, published=False)
    tex = (tmp_path / "grid-recall.tex").read_text()
    assert "Chicago Crimes" not in tex and "Eurostat" not in tex
    assert "HydSys-PS6 & 16.67 & 33.33 & +16.67 & 33.33 & 66.67 & +33.33" in tex
    assert "Scania & 0.00 & 0.00 & +0.00 & --- & --- & ---" in tex
    assert "0.88" in (tmp_path / "checkpoint-data.tex").read_text()
    known["reference_positives"] = 5
    with pytest.raises(ValueError, match="same reference"):
        tables.counts(q1)


def test_verification_excludes_undecided_and_groups_per_answer(monkeypatch):
    monkeypatch.syspath_prepend(str(EVAL))
    from rerun.report import summarize_verification

    def answer(i, group, value):
        return dict(
            id=str(i), group=group, ns=1_000_000 * value, bytes=1024 * value,
            positive_pairs="2" if group == "shared" else "",
        )

    data = [answer(i, "one", i) for i in range(1, 21)]
    data.extend([answer(21, "shared", 2), answer(22, "undecided", 0)])
    result = summarize_verification(data, len(data))
    assert result["unresolved_inputs"] == [22] and result["two_pair_proofs"] == 1
    assert result["verified_inputs"] == 21
    assert set(result["table_5"]) == {"one", "shared"}
    assert result["table_5"]["one"] == dict(
        inputs=20, median_ms=10.5, p95_ms=19.0, median_KiB=10.5, p95_KiB=19.0
    )
    with pytest.raises(AssertionError):
        summarize_verification([*data, data[0]], len(data))
