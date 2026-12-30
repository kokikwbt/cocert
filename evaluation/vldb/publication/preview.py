"""Rebuild the histogram-only pressure example and check its TV bound exactly."""

import gzip
from datetime import datetime, timedelta
from fractions import Fraction

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .notation import mathtext

W = 241.14749 / 72.27
MINUTE = 60_000_000
TEAL, PURPLE = "#246d71", "#754375"
COLORS = (TEAL, PURPLE)
STYLES = ("-", (0, (4.2, 1.9)))
INK, MUTED, GRID = "#25333a", "#54646d", "#dde5e7"
LOW, DARK_GOLD = "#d5ad63", "#84561c"


def load_case(path):
    cut = 1657741380000000  # 13 July 2022, 19:43 on the source clock.
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt") as stream:
        data = np.loadtxt(stream, delimiter=",", skiprows=1)
    raw_time, readings = data[:, 0].astype(np.int64), data[:, 1]
    assert np.all(raw_time[1:] >= raw_time[:-1])
    limit = 7
    ticks = np.arange(-23, 28, 10)
    indices = np.searchsorted(raw_time, cut + ticks * MINUTE)
    counts = np.diff(indices)
    time = (raw_time[indices[0] : indices[-1]] - cut) / MINUTE
    pressure = readings[indices[0] : indices[-1]]
    start, stop = ticks[2:4]
    low = pressure < limit
    assert min(pressure) == 4.734 and np.all((start <= time[low]) & (time[low] < stop))
    b = [int(low.sum()), int(counts[2] - low.sum())]
    assert limit == 7 and b == [134, 471]
    window_endpoints = [(1, 5), (0, 4)]
    before = [int(counts[i:2].sum()) for i, _ in window_endpoints]
    after = [int(counts[3:j].sum()) for _, j in window_endpoints]
    assert before == [606, 1211] and after == [1211, 605]
    return cut, ticks, counts, time, pressure, limit, b, window_endpoints, before, after


def clock_label(cut, minutes=0):
    stamp = cut + int(minutes) * MINUTE
    return (datetime(1970, 1, 1) + timedelta(microseconds=stamp)).strftime("%H:%M")


def draw_archive(destination, cut, ticks, counts, time, pressure, limit, b, windows):
    fig = plt.figure(figsize=(W, 1.07))
    curve = fig.add_axes([0.205, 0.532, 0.517, 0.333])
    span = fig.add_axes([0.205, 0.150, 0.517, 0.309], sharex=curve)
    t_minus, t_plus = ticks[2:4]
    for ax in (curve, span):
        ax.axvspan(t_minus, t_plus, color="#e8eff0", linewidth=0, zorder=0)
    curve.axvline(0, color=INK, lw=0.66, ls=(0, (3, 2)))
    span.vlines(0, -0.29, 1.62, color=INK, lw=0.66, ls=(0, (3, 2)))
    gaps = np.flatnonzero(np.diff(time) > 1 / 6) + 1
    curve.plot(
        np.insert(time, gaps, np.nan), np.insert(pressure, gaps, np.nan), color="#3a566a", lw=0.77
    )
    curve.plot(time, np.where(pressure < limit, pressure, np.nan), color=DARK_GOLD, lw=1.14)
    curve.axhline(limit, color=DARK_GOLD, ls=(0, (2, 2)), lw=0.6)
    curve.annotate(
        f"Comparison time {clock_label(cut)}",
        (0, 1),
        xycoords=("data", "axes fraction"),
        xytext=(0, 1.4),
        textcoords="offset points",
        ha="center",
        va="bottom",
        fontsize=6.5,
        color=INK,
    )
    curve.set(
        xlim=(ticks[0] - 2, ticks[-1] + 2),
        ylim=(4.13, 10.72),
        yticks=[5, 7, 9],
        ylabel="Pressure\n(bar)",
    )
    curve.set_axisbelow(True)
    curve.grid(axis="y", color=GRID, lw=0.47)
    curve.tick_params(axis="x", bottom=False, labelbottom=False)
    curve.tick_params(axis="y", labelsize=6.5, length=1.55, pad=2.2)

    row = 2.16
    span.set(
        ylim=(-0.31, 2.73), yticks=[row, 1.09, 0.09], yticklabels=["Readings", "Pair 1", "Pair 2"]
    )
    span.spines["left"].set_visible(False)
    span.set_xticks(ticks, [clock_label(cut, t) for t in ticks])
    span.tick_params(axis="x", labelsize=6.4, length=1.55, pad=1.7)
    span.tick_params(axis="y", labelsize=6.4, length=0, pad=2.8)
    for label, color in zip(span.get_yticklabels(), (MUTED, *COLORS)):
        label.set(color=color, weight="bold")
    span.hlines(row, ticks[0], ticks[-1], color=MUTED, lw=0.8)
    span.vlines(ticks, row - 0.11, row + 0.11, color=MUTED, lw=0.72)
    for lo, hi, count in zip(ticks, ticks[1:], counts):
        span.annotate(
            str(count),
            ((lo + hi) / 2, row),
            xytext=(0, 1.15),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=6.5,
            weight="bold",
            color=INK,
        )
    for ypos, (a, c), color, style in zip((1.09, 0.09), windows, COLORS, STYLES):
        for side in (a, c):
            span.annotate(
                "",
                (ticks[side], ypos),
                (0, ypos),
                arrowprops=dict(
                    arrowstyle="<->",
                    mutation_scale=6.6,
                    shrinkA=0.12,
                    shrinkB=0.12,
                    lw=0.79,
                    linestyle=style,
                    color=color,
                ),
            )

    hist = fig.add_axes([0.760, 0.225, 0.221, 0.467])
    hist.set(xlim=(0, 1), ylim=(0, 565), yticks=[])
    hist.set_xticks([0.25, 0.75], ["$<7$ bar", r"$\geq 7$ bar"])
    hist.spines["left"].set_visible(False)
    hist.tick_params(axis="x", length=0, labelsize=6.5, pad=2.5)
    hist.bar([0.25, 0.75], b, color=[LOW, "#98a7ae"], width=0.33)
    for pos, count, color in zip((0.25, 0.75), b, (DARK_GOLD, MUTED)):
        hist.annotate(
            str(count),
            (pos, count),
            xytext=(0, 2.1),
            textcoords="offset points",
            ha="center",
            va="bottom",
            color=color,
            fontsize=7.0,
            weight="bold",
        )
    fig.text(0.8705, 0.894, "Bin counts", ha="center", weight="bold", fontsize=6.85)
    fig.text(
        0.8705,
        0.780,
        f"{clock_label(cut, t_minus)}–{clock_label(cut, t_plus)}",
        ha="center",
        color=MUTED,
        fontsize=6.45,
    )
    fig.savefig(destination / "event-archive.pdf", metadata={"CreationDate": None})
    plt.close(fig)


def band_edges(y, a, c, b, epsilon):
    low, high = b
    total = a + c + low + high

    def edge(target):
        lower, upper = np.zeros_like(y), np.full_like(y, low)
        for _ in range(46):
            x = (lower + upper) / 2
            left = a + x + y
            signed = x / left - (low - x) / (total - left)
            lower, upper = np.where(signed < target, x, lower), np.where(signed < target, upper, x)
        x = (lower + upper) / 2
        left = a + x + y
        assert np.allclose(x / left - (low - x) / (total - left), target, rtol=0, atol=1e-12)
        return x

    return edge(-float(epsilon)), edge(float(epsilon))


def draw_allocations(destination, b, before, after, comparison_time):
    low, high = b
    totals = [a + c + sum(b) for a, c in zip(before, after)]
    epsilon = Fraction(1, 100)

    # The zeros are affine in y. Each threshold radius is bounded using L*R <= W^2/4.
    def centers(y):
        return [Fraction(low * (a + y), w - low) for a, w in zip(before, totals)]

    gaps = [v - u for u, v in [centers(0), centers(high)]]
    radii_per_tv = sum(Fraction(w * w, 4 * (w - low)) for w in totals)
    lower_bound = min(gaps) / radii_per_tv
    assert lower_bound > Fraction(276, 10000) > epsilon
    assert all(0 < center < low for y in (0, high) for center in centers(y))

    fig = plt.figure(figsize=(W, 1.14))
    ax = fig.add_axes([0.177, 0.248, 0.787, 0.567])
    y = np.linspace(0, high, 600)
    bands = [band_edges(y, a, c, b, epsilon) for a, c in zip(before, after)]
    assert np.all(bands[0][1] < bands[1][0])
    # The two hypothetical splits in the Preview have the same split total.
    example_total = 300
    example_low = (50, 84)
    for pair, x in enumerate(example_low):
        assert 0 <= x <= low and 0 <= example_total - x <= high
        for other, (a, c) in enumerate(zip(before, after)):
            left = Fraction(x, a + example_total)
            right = Fraction(low - x, c + sum(b) - example_total)
            assert (abs(left - right) <= epsilon) == (pair == other)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID, lw=0.48)
    formula_positions = ((0.169, 0.72), (0.831, 0.28))
    windows = zip(before, after, bands, COLORS, STYLES, formula_positions)
    for index, (a, c, (lo, hi), color, style, pos) in enumerate(windows, 1):
        ax.fill_betweenx(y, lo, hi, color=color, alpha=0.23, linewidth=0)
        ax.plot(lo, y, color=color, linestyle=style, lw=0.86)
        ax.plot(hi, y, color=color, linestyle=style, lw=0.86)
        x = example_low[index - 1]
        ax.plot(
            x,
            example_total - x,
            marker="o",
            markersize=5.1,
            color=color,
            markeredgecolor="white",
            markeredgewidth=0.8,
            zorder=4,
        )
        ax.annotate(
            f"Pair {index}",
            ((lo[-1] + hi[-1]) / 2, high),
            xytext=(0, 3.3),
            textcoords="offset points",
            ha="center",
            va="bottom",
            color=color,
            fontsize=7.1,
            weight="bold",
        )
        contrast = mathtext(
            rf"$\left|\frac{{\splitcount{{1}}}}{{{a}+\splittotal}}"
            rf"-\frac{{{low}-\splitcount{{1}}}}{{{c + sum(b)}-\splittotal}}\right|$"
        )
        ax.text(
            *pos,
            contrast + "\n" + rf"$\leq {float(epsilon):g}$",
            transform=ax.transAxes,
            ha="center",
            va="center",
            fontsize=6.8,
            color=color,
            linespacing=1.27,
        )
    i = len(y) // 2
    ax.annotate(
        "",
        (bands[1][0][i], y[i]),
        (bands[0][1][i], y[i]),
        arrowprops=dict(
            arrowstyle="<->", mutation_scale=7, lw=0.75, color=INK, shrinkA=2, shrinkB=2
        ),
    )
    for fraction, label in ((0.66, "No joint"), (0.34, "split")):
        i = round(fraction * (len(y) - 1))
        x = (bands[0][1][i] + bands[1][0][i]) / 2
        ax.text(x, y[i], label, ha="center", va="center", fontsize=6, color=INK)
    ax.set(xlim=(0, low), ylim=(0, high), xticks=[0, *example_low, low], yticks=[0, high])
    ax.tick_params(labelsize=6.5, length=1.65, pad=1.9)
    for tick, color in zip(ax.get_xticklabels()[1:-1], COLORS):
        tick.set(color=color, weight="bold")
    ax.get_xticklabels()[-1].set(color=DARK_GOLD, weight="bold")
    ax.get_yticklabels()[-1].set(weight="bold")
    ax.set_xlabel(
        mathtext(rf"Readings $<7$ bar before {comparison_time} ($\splitcount{{1}}$)"),
        fontsize=6.7,
        labelpad=1.9,
    )
    ax.set_ylabel(
        mathtext(f"Readings $\\geq 7$ bar\nbefore {comparison_time} ($\\splitcount{{2}}$)"),
        fontsize=6.6,
        labelpad=2.5,
    )
    fig.savefig(destination / "event-shared-regions.pdf", metadata={"CreationDate": None})
    plt.close(fig)
    return lower_bound


def render(trace, destination):
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 7.0,
            "mathtext.fontset": "dejavusans",
            "text.color": INK,
            "axes.labelcolor": INK,
            "axes.edgecolor": "#aab8bc",
            "axes.linewidth": 0.56,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "pdf.fonttype": 42,
        }
    )
    *archive, before, after = load_case(trace)
    draw_archive(destination, *archive)
    bound = draw_allocations(destination, archive[-2], before, after, clock_label(archive[0]))
    print(f"Exact shared TV lower bound {bound} ({100 * float(bound):.6f} pp)")
