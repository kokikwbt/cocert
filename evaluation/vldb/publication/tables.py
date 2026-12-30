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
    "grid-recall": (
        "scenario",
        "separate_pct",
        "cocert_pct",
        "gain_pp",
        "known_separate_pct",
        "known_cocert_pct",
        "known_gain_pp",
    ),
    "grid-evidence": ("answer", "inputs", "median_ms", "p95_ms", "median_KiB", "p95_KiB"),
    "solver-ablation": ("method", "off_ms", "on_ms", "p95_on_ms", "solver_off_ms", "solver_on_ms"),
}
LABELS = {
    "one": "Shift from one pair",
    "shared": "Shift only jointly",
    "compatible": "Compatible split",
}
METHODS = ("CoCert (SOCP)", "Direct QP", "Adaptive LP (Gurobi)", "Adaptive LP (HiGHS)")


def percentages(scores, positives):
    """Each gain uses the difference in counts before rounding either recall."""
    if scores is None:
        return None, None, None
    if scores.get("reference_positives", positives) != positives:
        raise ValueError("Split-total comparisons require the same reference positives")
    sep, cc = scores["separate"], scores["cocert"]
    if not (0 <= sep <= positives and 0 <= cc <= positives):
        raise ValueError("Certified count exceeds the reference population")
    return 100 * sep / positives, 100 * cc / positives, 100 * (cc - sep) / positives


def counts(q1):
    """Table 3 covers every scenario. Table 4 requires a nonzero recall denominator."""
    workload, recall = [], []
    for name, spacing in SPACING.items():
        if name not in q1["scenarios"]:
            continue
        row = q1["scenarios"][name]
        n = row["reference_positives"]
        sizes = (row["requests"], row["distinct"], row["nine_pairs"], n)
        workload.append((name, row.get("checkpoints", spacing), *sizes))
        if n:
            scores = row.get("without_total", row)
            known = row.get("with_total", q1.get("known_by_scenario", {}).get(name))
            recall.append((name, *percentages(scores, n), *percentages(known, n)))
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
            " & ".join(
                cell(v, field.endswith("_pp")) for field, v in zip(HEADERS[name], row, strict=True)
            )
            + r" \\"
            for row in rows
        ]
        template = templates[name]
        if not published and name == "checkpoint-data" and len(rows) != len(SPACING):
            # Reduced runs need a caption that does not assume all seven scenarios.
            template = template.replace(
                template.splitlines()[1], r"\caption{\textbf{Archive scenarios in this run.}}"
            )
        if name == "solver-ablation":
            template = template.replace("%%SOLVER_INPUTS%%", str(stats["solver_inputs"]))
        (out / (name + ".tex")).write_text(template.replace("%%ROWS%%", "\n".join(lines)))
