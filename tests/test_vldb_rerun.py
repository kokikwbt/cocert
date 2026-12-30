"""Exercise the public input-to-measurement path without network or saved results."""

import csv
import importlib.util
import json
import shutil
import sqlite3
import subprocess
import sys
import zlib
from fractions import Fraction
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "evaluation/vldb"


def test_sharing_threshold_and_packet_binding(monkeypatch):
    monkeypatch.syspath_prepend(str(EVAL))
    from rerun.common import unpack
    from rerun.evaluate import GRID, evaluate, pack
    from rerun.packet import check

    source = json.loads((ROOT / "examples/sharing-gap.jsonl").read_text())
    counts = {k: source[k] for k in "ABC"}
    rows, bounds = evaluate((7, "example", pack(counts), [1]))
    assert [(r[1], r[3], r[4]) for r in rows] == [(-1, 0, "positive"), (1, 0, "positive")]
    assert bounds[1] == bounds[2] and GRID[bounds[1] - 1] < Fraction(1, 3) <= GRID[bounds[1]]
    q = dict(counts, dataset="example", query_id=7)
    check(q, unpack(rows[0][7]))
    with pytest.raises(AssertionError, match="digest"):
        check(dict(q, B=[1, 2]), unpack(rows[0][7]))


def test_integral_cases_and_rational_readouts(monkeypatch):
    monkeypatch.syspath_prepend(str(EVAL))
    from rerun.evaluate import evaluate, pack

    q = dict(A=[[2, 2], [4, 4]], B=[2, 2], C=[[2, 2], [4, 4]])
    rows, _ = evaluate((1, "HydSys-PS6", pack(q), [1, 2]))
    # At total one the real split (1/2,1/2) works. Neither integer choice does.
    assert [(r[1], r[-2]) for r in rows] == [(-1, None), (1, "positive"), (2, "negative")]
    q["B"] = ["1/2", "1/2"]
    rows, _ = evaluate((2, "Scania", pack(q), []))
    assert rows[0][4] == "negative" and rows[0][-2] is None


def test_rerun_on_source_counts_without_evidence(tmp_path):
    pytest.importorskip("polars")
    # Exercise a copy which contains neither the published tables nor expected scores.
    for item in ("src/cocert", "evaluation/vldb"):
        shutil.copytree(
            ROOT / item, tmp_path / item, ignore=shutil.ignore_patterns("evidence", "__pycache__")
        )
    shutil.copyfile(ROOT / "uv.lock", tmp_path / "uv.lock")

    def run(*args, ok=True):
        result = subprocess.run(
            [sys.executable, *args], cwd=tmp_path, capture_output=True, text=True
        )
        assert (result.returncode == 0) == ok, result.stdout + result.stderr
        return result

    script = "evaluation/vldb/run.py"
    run("evaluation/vldb/download_calendar.py", "data/calendar", "--snapshot")
    run(
        script,
        "build",
        "--data",
        "data",
        "--catalog",
        "archive",
        "--sources",
        "calendar",
        "--require-match",
    )
    meta = json.loads((tmp_path / "archive/catalog.json").read_text())
    assert meta["matches_paper"] == {"Chicago Crimes": True, "Eurostat": True}
    assert meta["counts"]["Eurostat"]["reference_positives"] is None
    with sqlite3.connect(tmp_path / "archive/catalog.sqlite") as db:
        inputs = [json.loads(zlib.decompress(b)) for (b,) in db.execute("SELECT q FROM inputs")]
        assert len(inputs) == 648 and sum(not any(q["B"]) for q in inputs) == 106
        assert all(set(q) == {"A", "B", "C"} for q in inputs)
    cmd = (
        script,
        "run",
        "--catalog",
        "archive",
        "--out",
        "trial",
        "--profile",
        "core",
        "--limit",
        "1",
        "--workers",
        "1",
    )
    run(*cmd)
    out = tmp_path / "trial"
    results = json.loads((out / "results.json").read_text())
    assert results["q1"]["without_total"]["distinct"] == 2
    assert results["q2"]["verified_inputs"] == 2
    assert sum(r["inputs"] for r in results["q2"]["table_5"].values()) == 2
    assert results["q3"]["latency"]["all_cocert"]["n"] == 2
    assert len(results["scaling"]) == 12
    for name, n in (("thresholds", 170), ("ablation", 36), ("latency", 4), ("scaling", 54)):
        with (out / f"{name}.csv").open() as stream:
            assert len(list(csv.DictReader(stream))) == n
    assert results["window_selection"]["overall"]["requests"] == 2
    run(
        script,
        "run",
        "--catalog",
        "archive",
        "--out",
        "windows",
        "--tasks",
        "windows",
        "--limit",
        "1",
        "--workers",
        "1",
    )
    assert (out / "window-selection.csv").read_bytes() == (
        tmp_path / "windows/window-selection.csv"
    ).read_bytes()
    run(
        "-I", "-S", "evaluation/vldb/render.py", "--tables-only", "--run", "trial",
        "--out", "tables-only",
    )
    tables = tmp_path / "tables-only/tables"
    subset = results["q3"]["ablation"]["solver_inputs"]
    assert f"Solver subset ({subset})" in (tables / "solver-ablation.tex").read_text()
    assert "Overall" not in (tables / "grid-evidence.tex").read_text()
    assert "Total" not in (tables / "checkpoint-data.tex").read_text()
    if importlib.util.find_spec("matplotlib"):
        run("evaluation/vldb/render.py", "--run", "trial", "--out", "plots")
        for path in tables.iterdir():
            assert path.read_bytes() == (tmp_path / "plots/tables" / path.name).read_bytes()
        manifest = json.loads((tmp_path / "plots/manifest.json").read_text())
        assert manifest["source"] == "local" and set(manifest["skipped_figures"]) == {"1", "5"}
        assert "Gurobi" not in (tmp_path / "plots/tables/solver-ablation.tex").read_text()
        assert "Scania" not in (tmp_path / "plots/tables/checkpoint-data.tex").read_text()
    run(*cmd, "--resume")
    assert "Resume requires" in run(*cmd, "--resume", "--limit", "2", ok=False).stderr
    (out / "verification.csv").write_text("incomplete")
    assert "Changed run output" in run(*cmd, "--resume", ok=False).stderr
    if importlib.util.find_spec("matplotlib"):
        assert (
            "Changed run output"
            in run(
                "evaluation/vldb/render.py", "--run", "trial", "--out", "invalid", ok=False
            ).stderr
        )
