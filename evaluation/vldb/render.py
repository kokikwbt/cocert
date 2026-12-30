"""Render VLDB figures and tables from verified records or one completed local run."""

import argparse
import sys
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from publication import tables
from rerun.common import digest, read, write
from rerun.report import rows


def load_run(path):
    record = read(path / "run.json")
    if not record.get("finished") or set(record["complete"]) != set(record["config"]["tasks"]):
        raise ValueError("Rendering requires a completed run")
    for name, expected in record["outputs"].items():
        if Path(name).name != name or digest(path / name) != expected:
            raise ValueError(f"Changed run output: {name}")
    required = {"results.json"}
    if "q1" in record["complete"]:
        required.add("thresholds.csv")
    if not required <= record["outputs"].keys():
        raise ValueError("Missing run output hashes")
    trace = path / "metropt2.csv" if "metropt2.csv" in record["outputs"] else None
    return read(path / "results.json"), trace


def sweep(path, q1):
    by_name = defaultdict(dict)
    for row in rows(path):
        name = row.pop("scenario")
        value = Fraction(row.pop("epsilon"))
        assert value not in by_name[name]
        by_name[name][value] = {k: int(x) for k, x in row.items()}
    assert set(by_name) == set(q1["scenarios"])
    grid = sorted(next(iter(by_name.values())))
    scenarios = {}
    for name, points in by_name.items():
        assert sorted(points) == grid
        curves = {k: [points[t][k] for t in grid] for k in points[grid[0]]}
        curves.setdefault("cocert_upper", curves["cocert"])
        record = q1["scenarios"][name]
        assert (
            points[Fraction(1, 10)]["separate"] == record.get("without_total", record)["separate"]
        )
        scenarios[name] = dict(requests=record["requests"], curves=curves)
    return dict(thresholds=grid, scenarios=scenarios)


def render_figures(out, source, origin, data, trace, latency_data, sizes):
    import matplotlib

    matplotlib.use("Agg")
    from publication import gains, latency, method, preview, scaling

    q1 = data.get("q1")
    figures = out / "figures"
    figures.mkdir()
    skipped = {}
    if trace is not None:
        with matplotlib.rc_context():
            preview.render(trace, figures)
    else:
        skipped[1] = "No MetroPT2 trace in this run"
    with matplotlib.rc_context():
        method.render(figures)
    if q1 and not q1.get("unresolved_curve_cells"):
        with matplotlib.rc_context():
            gains.draw(sweep(source / "thresholds.csv", q1), figures / "threshold-gains.pdf")
    else:
        skipped[3] = "Requires a fully resolved Q1 threshold sweep"
    if latency_data:
        with matplotlib.rc_context():
            latency.draw(latency_data, figures / "query-latency-grid.pdf", origin)
    else:
        skipped[4] = "No Q3 engine timings in this run"
    points = {
        (r["k"], r["m"]): {k: r[k + "_ms"] for k in ("input", "screen", "solver", "proof", "total")}
        for r in sizes
        if r["case"] == "joint_shift"
    }
    if set(points) == scaling.SIZES:
        with matplotlib.rc_context():
            scaling.draw(points, figures / "query-scaling.pdf", origin)
    else:
        skipped[5] = "Requires the full 13-size sweep without --limit"
    return skipped, matplotlib.__version__


def render(out, run=None, *, tables_only=False):
    if run is None:
        from evidence import reproduce

        data = reproduce.published()
        source = HERE / "evidence"
        trace = source / "metropt2.csv.gz"
        latency_data = data["q3"]["figure_4"]
        ablation = data["q3"]["table_6"]
        sizes = data["q3"]["figure_5"]
        origin = "published"
        checksum = digest(source / "checksums.json")
    else:
        data, trace = load_run(run)
        source = run
        latency_data = data.get("q3", {}).get("latency")
        ablation = data.get("q3", {}).get("ablation")
        sizes = data.get("scaling", [])
        origin = "local"
        checksum = digest(run / "run.json")
    out.mkdir(exist_ok=False, parents=True)
    skipped = {}
    mpl_version = None
    if not tables_only:
        skipped, mpl_version = render_figures(out, source, origin, data, trace, latency_data, sizes)
    q1 = data.get("q1")
    tables.render(out / "tables", q1, data.get("q2"), ablation, published=run is None)
    write(out / "results.json", data)
    outputs = {str(p.relative_to(out)): digest(p) for p in sorted(out.rglob("*")) if p.is_file()}
    write(
        out / "manifest.json",
        dict(
            source=origin,
            source_sha256=checksum,
            matplotlib=mpl_version,
            tables_only=tables_only,
            outputs=outputs,
            skipped_figures=skipped,
        ),
    )
    for index, reason in skipped.items():
        print(f"Figure {index} skipped: {reason}")
    print(f"Rendered {len(outputs)} files in {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New output directory")
    parser.add_argument(
        "--run", type=Path, help="Completed run from run.py (default: published records)"
    )
    parser.add_argument(
        "--tables-only", action="store_true", help="Write tables and reports without Matplotlib"
    )
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O to keep exact checks enabled")
    render(args.out, args.run, tables_only=args.tables_only)
