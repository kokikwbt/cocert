"""Plot certified request counts from the frozen threshold sweep."""

from fractions import Fraction

import matplotlib

matplotlib.use("Agg")
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

from .notation import mathtext

METHODS = (
    ("cocert", "CoCert", "#007260", "-", 1.30),
    ("separate", "Separate", "#274F83", (0, (4.5, 1.9)), 0.97),
    ("density_band", "Density band", "#753484", (0, (5.6, 1.6, 1.0, 1.6)), 0.94),
    ("interval_tv", "Interval TV", "#C34B16", (0, (2.1, 1.7)), 0.94),
    ("audb_plus", "AU-DB+", "#313C4B", (0, (0.22, 2.45)), 1.04),
    ("audb", "AU-DB", "#966912", "-", 0.88),
)
INK = "#252C31"
AXIS = "#505A63"
GAIN = "#B32635"


def find_peak(grid, request_count, curves):
    """Choose the largest count difference, breaking ties by lower TV."""
    methods = [method[0] for method in METHODS]
    for method in methods:
        values = curves[method]
        if len(values) != len(grid) or any(a < b for a, b in zip(values, values[1:])):
            raise ValueError(f"Invalid threshold sweep for {method}")
        if min(values) < 0 or max(values) > request_count:
            raise ValueError(f"Counts outside the request workload for {method}")
    proposed = curves["cocert"]
    if proposed != curves["cocert_upper"]:
        raise ValueError("The plot requires a resolved count at each threshold")
    baseline = [max(values) for values in zip(*(curves[method] for method in methods[1:]))]
    if any(proposal < comparator for proposal, comparator in zip(proposed, baseline)):
        raise ValueError("CoCert falls below a baseline in the input sweep")
    if baseline != curves["separate"]:
        raise ValueError("Separate must be the strongest plotted baseline")

    candidates = zip(grid, baseline, proposed, strict=True)
    return max(
        (p for p in candidates if p[2] > p[1]), key=lambda p: (p[2] - p[1], -p[0]), default=None
    )


def format_count(number, _position):
    return f"{number / 1000:g}k" if number >= 1000 else f"{number:g}"


def draw(sweep, output):
    grid = list(map(Fraction, sweep["thresholds"]))
    if grid != sorted(set(grid)) or grid[0] <= 0 or grid[-1] > 1:
        raise ValueError("The TV threshold grid must be unique, increasing, and in (0, 1]")
    x_values = list(map(float, grid))
    scenarios = sweep["scenarios"]
    names = sorted(scenarios, key=str.casefold)
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 7,
            "axes.labelcolor": INK,
            "text.color": INK,
            "xtick.color": INK,
            "ytick.color": INK,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )
    fig, axes = plt.subplots(1, len(names), squeeze=False, figsize=(7.06, 1.67))
    fig.subplots_adjust(left=0.068, right=0.985, bottom=0.20, top=0.65, wspace=0.35)
    legend = []
    for index, (name, ax) in enumerate(zip(names, axes[0], strict=True)):
        scenario = scenarios[name]
        curves = scenario["curves"]
        peak = find_peak(grid, scenario["requests"], curves)
        ymax = 1.05 * max(1, max(curves["cocert"]))
        handles = []
        for order, (key, label, color, style, width) in enumerate(METHODS):
            (handle,) = ax.step(
                x_values,
                curves[key],
                where="pre",
                label=label,
                color=color,
                linestyle=style,
                linewidth=width,
                dash_capstyle="round" if key == "audb_plus" else "butt",
                zorder=len(METHODS) + 2 - order,
            )
            handles.append(handle)
        if index == 0:
            legend = handles
        if peak is not None:
            threshold, base, proposal = peak
            x = float(threshold)
            ax.axvline(x, color="#7C8791", linewidth=0.65, linestyle=(0, (2, 2)), zorder=2)
            # Keep the two heads distinct when the counts are close in print.
            height_pt = 72 * fig.get_figheight() * ax.get_position().height
            gap_pt = height_pt * (proposal - base) / ymax
            if gap_pt < 1.5:
                # Preserve the linear count scale when the two endpoints coincide in print.
                ax.annotate(
                    f"{base:,}→{proposal:,}",
                    xy=(x, proposal),
                    xytext=(0.37, 0.17),
                    textcoords="axes fraction",
                    ha="center",
                    va="center",
                    fontsize=6.2,
                    color=GAIN,
                    fontweight="bold",
                    arrowprops=dict(
                        arrowstyle="->",
                        mutation_scale=5.5,
                        color=GAIN,
                        linewidth=0.8,
                        shrinkA=1,
                        shrinkB=0,
                        path_effects=[pe.withStroke(linewidth=1.35, foreground="white")],
                    ),
                    path_effects=[pe.withStroke(linewidth=1.3, foreground="white")],
                    zorder=11,
                )
            else:
                head_pt = min(2.24, 0.21 * gap_pt)
                ax.annotate(
                    "",
                    xy=(x, proposal),
                    xytext=(x, base),
                    arrowprops=dict(
                        arrowstyle=f"<->,head_length={head_pt},head_width=1.68",
                        color=GAIN,
                        linewidth=0.9,
                        mutation_scale=1,
                        shrinkA=0,
                        shrinkB=0,
                        path_effects=[pe.withStroke(linewidth=1.47, foreground="white")],
                    ),
                    zorder=11,
                )
            # The arrow maximizes the count gain. The label reports the ratio at its TV.
            label = f"{proposal / base:.2f}×" if base else "N/A"
            ax.set_title(label, fontsize=7.5, fontweight="bold", color=GAIN, pad=3.6)
            print(f"{name}: {float(threshold):.8f}, {base:,} to {proposal:,}, {label}")

        ax.set(xscale="log", xlim=(0.001, 1), ylim=(0, ymax))
        ax.set_xticks([0.001, 0.01, 0.1, 1], ["0.001", "0.01", "0.1", "1"])
        ax.minorticks_off()
        ax.yaxis.set_major_locator(MaxNLocator(nbins=3, integer=True))
        ax.yaxis.set_major_formatter(format_count)
        ax.tick_params(length=1.7, width=0.55, pad=1.8, labelsize=6.1)
        ax.spines[["top", "right"]].set_visible(False)
        for edge in ("left", "bottom"):
            ax.spines[edge].set_color(AXIS)
            ax.spines[edge].set_linewidth(0.55)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#DCE2E6", linewidth=0.45)
        # Use the same title baseline across panels, including a possible zero gain.
        ax.annotate(
            name,
            xy=(0.5, 1),
            xycoords="axes fraction",
            xytext=(0, 13.7),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=7.15,
            fontweight="bold",
            color=INK,
            annotation_clip=False,
        )

    fig.legend(
        handles=legend,
        ncols=len(METHODS),
        loc="upper center",
        bbox_to_anchor=(0.517, 0.99),
        frameon=False,
        fontsize=7,
        handlelength=2.8,
        columnspacing=1.25,
        handletextpad=0.55,
        borderaxespad=0,
    )
    fig.text(0.013, 0.425, "Certified requests", rotation=90, ha="center", va="center")
    fig.text(0.524, 0.035, mathtext(r"TV threshold $\threshold$ (log scale)"), ha="center")
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(
        output, metadata={"Title": "Certified requests across TV thresholds", "CreationDate": None}
    )
    plt.close(fig)
