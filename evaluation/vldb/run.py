"""Build a fresh VLDB workload or run the experiments on locally prepared data."""

import argparse
import os
import platform
import subprocess
import sys
from contextlib import closing
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from rerun.common import EPS, SEED, SOURCES, digest, plan, read, readonly, write

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
THREADS = (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "BLIS_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "POLARS_MAX_THREADS",
)
for name in THREADS:
    os.environ[name] = "1"


def now():
    return datetime.now(timezone.utc).isoformat()


def provenance():
    files = [
        *HERE.glob("*.py"),
        *(HERE / "rerun").glob("*.py"),
        *(ROOT / "src/cocert").rglob("*.py"),
        ROOT / "uv.lock",
    ]
    packages = {}
    for name in ("numpy", "scipy", "clarabel", "polars", "z3-solver", "cvc5", "gurobipy"):
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            pass
    return dict(
        python=platform.python_version(),
        system=platform.platform(),
        packages=packages,
        threads=1,
        sources={str(p.relative_to(ROOT)): digest(p) for p in sorted(files)},
    )


def match(info):
    reference = read(HERE / "input-fingerprints.json")
    return {name: value == reference[name] for name, value in info["inputs"].items()}


def build(args):
    from rerun.catalog import build as construct

    construct(args.data, args.catalog, args.sources)
    item = args.catalog / "catalog.json"
    info = read(item)
    info.update(matches_paper=match(info), provenance=provenance(), utc=now(), command=sys.argv)
    write(item, info)
    print("Matches paper inputs:", info["matches_paper"])
    if not all(info["matches_paper"].values()):
        print(
            "Data differ from the paper. See catalog.json. Results will be identified as a new workload.",
            file=sys.stderr,
        )
        if args.require_match:
            raise SystemExit(1)


def execute(args):
    from rerun import report

    out = args.out.resolve()
    tasks = set(args.tasks)
    if tasks & {"q2", "q3"}:
        tasks.add("q1")
    config = dict(
        tasks=sorted(tasks),
        limit=args.limit,
        profile=args.profile,
        epsilon=EPS,
        sample_seed=SEED,
        workers=args.workers,
        environment=provenance(),
    )
    if tasks - {"scale"}:
        if not args.catalog:
            raise SystemExit("Pass --catalog from the build step.")
        folder = args.catalog.resolve()
        catalog = folder / "catalog.sqlite"
        info = read(folder / "catalog.json")
        if info["sha256"] != digest(catalog):
            raise ValueError("Catalog has changed since construction")
        with closing(readonly(catalog)) as src:
            sample, chosen, rest = plan(src, args.limit)
        selected = set(chosen + rest)
        config.update(
            catalog_sha256=info["sha256"],
            matches_paper=match(info),
            distinct=len(selected),
            sampled=len(chosen),
            sample_ids=sample,
        )
        if not all(config["matches_paper"].values()):
            print("Warning: current source counts differ from the paper.", file=sys.stderr)
    if "q3" in tasks:
        from rerun import benchmark

        benchmark.preflight(args.profile)
    if args.resume:
        record = read(out / "run.json")
        if record["config"] != config:
            raise ValueError("Resume requires the original inputs, settings, code and packages")
        for name, sha in record["outputs"].items():
            if digest(out / name) != sha:
                raise ValueError("Changed run output: " + name)
    else:
        out.mkdir(exist_ok=False, parents=True)
        record = dict(started=now(), command=sys.argv, config=config, outputs={}, complete=[])
        write(out / "run.json", record)

    def finished(task, files):
        record["outputs"].update({name: digest(out / name) for name in files})
        record["complete"].append(task)
        write(out / "run.json", record)

    if "q1" in tasks and "q1" not in record["complete"]:
        from rerun import evaluate

        evaluate.run(catalog, out, selected, args.workers)
        finished("q1", ["decisions.sqlite"])
    if "windows" in tasks:
        from rerun import windows

        if "windows" not in record["complete"]:
            windows.run(catalog, out, selected, args.workers, reuse="q1" in tasks)
            finished("windows", ["window-selection.csv"])
    if "q2" in tasks and "q2" not in record["complete"]:
        subprocess.run(
            [sys.executable, "-I", "-S", str(HERE / "check_packets.py"), str(catalog), str(out)],
            check=True,
        )
        finished("q2", ["verification.csv"])
    if "q3" in tasks and "q3" not in record["complete"]:
        benchmark.run(catalog, out, args.profile, chosen, rest)
        finished("q3", ["latency.csv", "ablation.csv"])
    if "scale" in tasks and "scale" not in record["complete"]:
        from rerun import scaling

        scaling.run(out, quick=args.limit is not None)
        finished("scale", ["fixtures.json", "scaling.csv"])
    results = dict(profile=args.profile, limit_per_scenario=args.limit, tasks=config["tasks"])
    if "q1" in tasks:
        results.update(matches_paper=config["matches_paper"], q1=report.effectiveness(catalog, out))
        record["outputs"]["thresholds.csv"] = digest(out / "thresholds.csv")
        for name, row in results["q1"]["scenarios"].items():
            print(f"Q1 {name}: {row['cocert']} CoCert, {row['separate']} Separate")
        for name, sha in info.get("preview", {}).items():
            if name not in ("metropt2.csv", "metropt2.jsonl") or digest(folder / name) != sha:
                raise ValueError("Changed preview data")
            (out / name).write_bytes((folder / name).read_bytes())
            record["outputs"][name] = sha
    if "windows" in tasks:
        results["matches_paper"] = config["matches_paper"]
        comparison = windows.summarize(report.rows(out / "window-selection.csv"))
        results["window_selection"] = comparison
        if "q1" in tasks:
            counts = results["q1"]["scenarios"]
            for name, values in counts.items():
                row = comparison["scenarios"].get(name, {})
                assert row.get("requests", 0) == values["nine_pairs"]
        for name, row in comparison["scenarios"].items():
            print(f"Matched windows {name}", row)
    if "q2" in tasks:
        results["q2"] = report.verification(out, len(selected))
        for group, row in results["q2"]["table_5"].items():
            print(f"Q2 {group}: {row['inputs']} answers, median {row['median_ms']:.2f} ms")
    if "q3" in tasks:
        results["q3"] = dict(
            latency=report.timings(out, sample, len(selected)),
            ablation=report.ablation(out, sample),
        )
    if "scale" in tasks:
        results["scaling"] = report.scaling(out)
    write(out / "results.json", results)
    record["outputs"]["results.json"] = digest(out / "results.json")
    record["finished"] = now()
    write(out / "run.json", record)
    print(out / "results.json")


def positive(value):
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError("Expected a positive integer")
    return n


def main():
    if not __debug__:
        raise SystemExit("Run without -O to keep exact checks enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True)
    p = sub.add_parser("build", help="Derive the complete catalog for selected sources")
    p.add_argument("--data", required=True, type=Path)
    p.add_argument("--catalog", required=True, type=Path)
    p.add_argument("--sources", nargs="+", choices=SOURCES, default=SOURCES)
    p.add_argument(
        "--require-match",
        action="store_true",
        help="Fail if the selected inputs differ from the paper",
    )
    p.set_defaults(func=build)
    p = sub.add_parser("run", help="Compute fresh decisions and measurements")
    p.add_argument("--catalog", type=Path, help="Omit only for --tasks scale")
    p.add_argument("--out", type=Path, required=True, help="New results directory")
    p.add_argument(
        "--workers",
        type=positive,
        default=3,
        help="Independent Q1 workers. Timings run sequentially.",
    )
    stages = ("q1", "windows", "q2", "q3", "scale")
    p.add_argument(
        "--tasks", choices=stages, nargs="+", default=stages, help="Q2 and Q3 also compute Q1"
    )
    p.add_argument(
        "--limit",
        type=positive,
        help="Trial mode: 1 to 128 inputs per scenario and three synthetic sizes",
    )
    p.add_argument(
        "--profile", choices=("paper", "open", "core"), default="paper", help="Select Q3 engines"
    )
    p.add_argument("--resume", action="store_true", help="Continue the same interrupted run")
    p.set_defaults(func=execute)
    args = parser.parse_args()
    if getattr(args, "limit", None) and args.limit > 128:
        p.error("--limit must be in 1..128")
    args.func(args)


if __name__ == "__main__":
    main()
