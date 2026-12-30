"""Exercise the published records, table calculations and selective fresh runs."""

import csv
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
    assert result["q1"]["recall_ceiling_pct"] == 33.49
    assert result["q2"]["two_pair_proofs"] == 8682
    assert result["q3"]["shared_solved"] == 7840
    for key, count in (
        ("checkpoint-data", 8),
        ("grid-recall", 7),
        ("grid-evidence", 4),
        ("solver-ablation", 4),
    ):
        with (out / "tables" / (key + ".csv")).open() as stream:
            assert len(list(csv.DictReader(stream))) == count
    tex = out / "tables"
    assert (
        "CoCert (SOCP) & 3.28 & 1.97 & 6.53 & 2.78 & 4.07"
        in (tex / "solver-ablation.tex").read_text()
    )
    assert "Overall & 23.75 & 33.49 & +9.74" in (tex / "grid-recall.tex").read_text()
    assert "AU-DB+" not in (tex / "table-methods.tex").read_text()
    assert (tex / "table-notation.tex").is_file()
    assert (tex / "notation.tex").is_file()
