"""Median and P95 latency for engines measured on the same inputs."""

from math import isclose

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.path import Path as MarkerPath
from matplotlib.ticker import NullLocator

# Keep the order fixed within each group, including in grayscale.
METHODS = (
    ("CoCert", "CoCert", "#007260"),
    ("Adaptive LP (HiGHS)", "Adaptive LP (HiGHS)", "#426FA8"),
    ("Adaptive LP (Gurobi)", "Adaptive LP (Gurobi)", "#BD782B"),
    ("Symb-SMT (Z3)", "Symb-SMT (Z3)", "#78838E"),
    ("Symb-SMT (cvc5)", "Symb-SMT (cvc5)", "#955894"),
)
INK = "#252C31"
AXIS = "#505A63"
COCERT_LABEL = "#006456"


def draw(data, output, source):
    rows = {key: d["timings"] for key, d in data["scenarios"].items()}
    scenarios = sorted(rows, key=str.casefold)
    names = set(rows[scenarios[0]])
    methods = [r for r in METHODS if r[0] in names]
    if len(methods) != len(names) or any(set(row) != names for row in rows.values()):
        raise ValueError("Every scenario requires the same set of measured engines")
    middle = (len(methods) - 1) / 2
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 7.6,
            "text.color": INK,
            "axes.labelcolor": INK,
            "axes.linewidth": 0.6,
            "xtick.color": INK,
            "ytick.color": INK,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
        }
    )
    fig, ax = plt.subplots(figsize=(7.06, 1.43))
    fig.subplots_adjust(left=0.089, right=0.994, bottom=0.132, top=0.962)
    floor = min(0.55, min(x["median_ms"] for row in rows.values() for x in row.values()) * 0.8)
    ax.set_yscale("log")
    ax.set_xlim(-0.5, len(scenarios) - 0.5)
    ax.set_ylim(
        floor, max(14500, 1.4 * max(x["p95_ms"] for row in rows.values() for x in row.values()))
    )
    ax.set_yticks([1, 10, 100, 1000, 10000], ["1", "10", "100", "1,000", "10,000"])
    ax.yaxis.set_minor_locator(NullLocator())
    ax.set_axisbelow(True)
    ax.grid(axis="y", linewidth=0.45, color="#D7DFE4")
    ax.axhline(10000, color="#89959E", linewidth=0.6, linestyle=(0, (3.1, 2)), zorder=1.7)
    ax.spines[["top", "right"]].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(AXIS)
    ax.tick_params(axis="y", labelsize=7.2, length=2.3, width=0.55, pad=2.3)
    ax.tick_params(axis="x", length=0, pad=3.4)
    ax.set_xticks(range(len(scenarios)), scenarios, fontsize=7.35, fontweight="normal")
    ax.set_ylabel("Query time (ms)", fontsize=8.1, labelpad=4)
    for j, (method, label, color) in enumerate(methods):
        x = [i + (j - middle) * 0.168 for i in range(len(scenarios))]
        med = [rows[s][method]["median_ms"] for s in scenarios]
        p95 = [rows[s][method]["p95_ms"] for s in scenarios]
        bars = ax.bar(
            x,
            [v - floor for v in med],
            bottom=floor,
            width=0.140,
            color=color,
            linewidth=0,
            zorder=3,
        )
        lines = ax.vlines(x, med, p95, colors=INK, lw=0.78, zorder=4)
        caps = ax.hlines(
            p95, [t - 0.049 for t in x], [t + 0.049 for t in x], colors=INK, lw=0.9, zorder=4
        )
        for i, bar in enumerate(bars):
            assert isclose(bar.get_y() + bar.get_height(), med[i])
            assert isclose(lines.get_segments()[i][0, 1], med[i])
            assert isclose(caps.get_segments()[i][1, 1], p95[i])
    marker = MarkerPath(
        [(-0.38, 0.45), (0.38, 0.45), (0, 0.45), (0, -0.45)],
        [MarkerPath.MOVETO, MarkerPath.LINETO, MarkerPath.MOVETO, MarkerPath.LINETO],
    )
    handles = [Patch(facecolor=c, label=label) for _, label, c in methods]
    handles.insert(
        1,
        Line2D(
            [],
            [],
            color=INK,
            marker=marker,
            markersize=6.4,
            markeredgewidth=0.85,
            linestyle="none",
            label="95th percentile",
        ),
    )
    legend = ax.legend(
        handles=handles,
        loc="upper right",
        bbox_to_anchor=(0.927, 0.942),
        ncols=3,
        fontsize=7.1,
        labelspacing=0.17,
        handletextpad=0.48,
        handlelength=1.28,
        columnspacing=1.45,
        borderpad=0.27,
        borderaxespad=0,
        fancybox=False,
        framealpha=1.0,
        edgecolor="#87959E",
        facecolor="white",
    )
    legend.get_frame().set_linewidth(0.55)
    legend.get_texts()[0].set_fontweight("bold")
    legend.get_texts()[0].set_color(COCERT_LABEL)
    fig.canvas.draw()
    # Protect every percentile cap when tightening the chart for the two-column layout.
    box = legend.get_window_extent()
    for j, (method, _, _) in enumerate(methods):
        for i, name in enumerate(scenarios):
            x = i + (j - middle) * 0.168
            left, top = ax.transData.transform((x - 0.049, rows[name][method]["p95_ms"]))
            right = ax.transData.transform((x + 0.049, 1))[0]
            if left <= box.x1 and right >= box.x0:
                if top + fig.dpi * 1.5 / 72 >= box.y0:
                    # A new run can have longer tails. Reserve a row above the axes.
                    fig.set_figheight(1.95)
                    fig.subplots_adjust(top=0.70)
                    legend.set_bbox_to_anchor((0.96, 1.46))
                    fig.canvas.draw()
                    box = legend.get_window_extent()
                    assert box.y0 > ax.get_window_extent().y1
    labels = ax.get_xticklabels()
    assert all(
        a.get_window_extent().x1 < b.get_window_extent().x0 for a, b in zip(labels, labels[1:])
    )
    for obj in [*labels, *ax.get_yticklabels(), ax.yaxis.label, legend]:
        bb = obj.get_window_extent()
        assert bb.x0 >= 0 and bb.x1 <= fig.bbox.width and bb.y0 >= 0 and bb.y1 <= fig.bbox.height
    output.parent.mkdir(exist_ok=True, parents=True)
    fig.savefig(
        output,
        metadata={
            "Title": "Query latency with the split total withheld",
            "CreationDate": None,
            "Subject": source,
        },
    )
    plt.close(fig)
