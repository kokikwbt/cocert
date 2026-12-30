"""Generate the six VLDB tables, with numeric rows derived from a single run."""

import csv
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPACING = {
    "Chicago Crimes": "8 days",
    "Eurostat": "1 week",
    "HydSys-PS6": "3 s",
    "MetroPT2": "750 readings",
    "OYICD-FS": "0.512 s",
    "OYICD-LE": "0.512 s",
    "Scania": "4 readouts",
}
HEADERS = {
    "checkpoint-data": (
        "scenario",
        "spacing",
        "requests",
        "distinct",
        "nine_pairs",
        "reference_positives",
    ),
    "grid-recall": ("scenario", "separate_pct", "cocert_pct", "gain_pp", "known_gain_pp"),
    "grid-evidence": ("answer", "inputs", "median_ms", "p95_ms", "median_KiB", "p95_KiB"),
    "solver-ablation": ("method", "off_ms", "on_ms", "p95_on_ms", "solver_off_ms", "solver_on_ms"),
}
LABELS = {
    "one": "Shift from one pair",
    "shared": "Shift only jointly",
    "compatible": "Compatible split",
    "overall": "Overall",
}
METHODS = ("CoCert (SOCP)", "Direct QP", "Adaptive LP (Gurobi)", "Adaptive LP (HiGHS)")


def counts(q1):
    workload, recall = [], []
    total = [0] * 4
    hits = [0, 0]

    def percentages(label, n, sep, cc, known=None):
        fixed = None if known is None else 100 * (known["cocert"] - known["separate"]) / n
        return label, 100 * sep / n, 100 * cc / n, 100 * (cc - sep) / n, fixed

    for name, spacing in SPACING.items():
        if name not in q1["scenarios"]:
            continue
        row = q1["scenarios"][name]
        n = row["reference_positives"]
        sizes = (row["requests"], row["distinct"], row["nine_pairs"], n)
        workload.append((name, row.get("checkpoints", spacing), *sizes))
        for i, value in enumerate(sizes):
            total[i] += value or 0
        if n:
            scores = row.get("without_total", row)
            known = row.get("with_total", q1.get("known_by_scenario", {}).get(name))
            values = scores["separate"], scores["cocert"]
            recall.append(percentages(name, n, *values, known))
            for i, v in enumerate(values):
                hits[i] += v
    workload.append(("Total", None, *total[:3], total[3] if recall else None))
    if recall:
        recall.append(percentages("Overall", total[3], *hits))
    return workload, recall


def ablation(stats):
    sample = stats["timings"]["sample"]
    hard = stats["timings"]["solver_subset"]
    for method in METHODS:
        if method in sample:
            row = sample[method]
            subset = hard.get(method, {})
            yield (
                method,
                row["off"]["median_ms"],
                row["on"]["median_ms"],
                row["on"]["p95_ms"],
                *(subset.get(mode, {}).get("median_ms") for mode in ("off", "on")),
            )


def cell(value, signed=False):
    if value is None:
        return "---"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        return f"{value:+.2f}" if signed else f"{value:.2f}"
    return value


def render(out, q1, q2, stats, *, published):
    templates = json.loads((HERE / "tables.json").read_text())
    out.mkdir(parents=True, exist_ok=True)
    for name in ("notation.tex", "table-references.bib"):
        shutil.copyfile(HERE / name, out / name)
    for name in ("methods", "notation"):
        (out / ("table-" + name + ".tex")).write_text(templates[name])
    tables = {}
    if q1:
        tables["checkpoint-data"], tables["grid-recall"] = counts(q1)
    if q2:
        verified = q2["table_5"]
        tables["grid-evidence"] = [
            (label, *(verified[group][key] for key in HEADERS["grid-evidence"][1:]))
            for group, label in LABELS.items()
            if group in verified
        ]
    if stats:
        tables["solver-ablation"] = list(ablation(stats))
    for name, rows in tables.items():
        if not rows:
            continue
        with (out / (name + ".csv")).open("w", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(HEADERS[name])
            writer.writerows(rows)
        lines = [
            " & ".join(cell(v, name == "grid-recall" and j >= 3) for j, v in enumerate(row))
            + r" \\"
            for row in rows
        ]
        template = templates[name]
        if not published:
            # Partial runs can have fewer scenarios, other timings or no solver inputs.
            title = {
                "checkpoint-data": "Archive scenarios in this run.",
                "grid-recall": "Recall at TV~0.1 and gain in percentage points.",
                "grid-evidence": "Verification cost per answer.",
                "solver-ablation": "Median and P95 query latency (ms).",
            }[name]
            old = template.splitlines()[1]
            template = template.replace(old, r"\caption{\textbf{" + title + "}}")
            if name == "solver-ablation":
                template = template.replace("subset (81)", f"subset ({stats['solver_inputs']})")
        (out / (name + ".tex")).write_text(template.replace("%%ROWS%%", "\n".join(lines)))
