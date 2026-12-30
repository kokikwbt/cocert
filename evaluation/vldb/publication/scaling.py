"""Separate the costs of screening, solving and recovering verified answers."""

import hashlib
import json

KS = (2, 4, 8, 16, 32, 64, 128)
MS = (8, 16, 32, 64, 128, 256, 512)
SIZES = {(k, 32) for k in KS} | {(8, m) for m in MS}


def series_id(rows, source):
    values = [[k, m, rows[k, m]] for k, m in sorted(rows)]
    payload = json.dumps(values, sort_keys=True).encode()
    return source + " " + hashlib.sha256(payload).hexdigest()


def draw(rows, output, source):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import NullLocator

    from .notation import mathtext

    ink = "black"
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 7,
            "text.color": ink,
            "axes.labelcolor": ink,
            "axes.linewidth": 0.55,
            "pdf.fonttype": 42,
            "xtick.color": ink,
            "ytick.color": ink,
            "mathtext.fontset": "dejavusans",
        }
    )
    times = [pt[field] for pt in rows.values() for field in ("screen", "solver", "proof")]
    if min(times) <= 0:
        raise ValueError("Stage times must be positive for the log scale")
    fig, axes = plt.subplots(1, 2, sharey=True, figsize=(3.34, 1.32))
    fig.subplots_adjust(left=0.144, right=0.984, bottom=0.265, top=0.827, wspace=0.105)
    styles = (
        ("screen", "Screen", "#007260", "o", 4.6, "-"),
        ("solver", "Solve", "#375eaa", "s", 4.1, (0, (2.6, 1.3))),
        ("proof", "Recover + verify", "#ac501e", "v", 4.75, "-"),
    )
    for ax, ticks, values, label, variable in (
        (axes[0], KS, [rows[k, 32] for k in KS], r"(a) Pairs $\npairs$ ($\nbins=32$)", r"\npairs"),
        (axes[1], MS, [rows[8, m] for m in MS], r"(b) Bins $\nbins$ ($\npairs=8$)", r"\nbins"),
    ):
        ax.set_yscale("log")
        ax.set_ylim(min(0.21, min(times) * 0.8), max(387, max(times) * 1.25))
        ax.set_yticks([0.3, 1, 3, 10, 30, 100, 300], ["0.3", "1", "3", "10", "30", "100", "300"])
        ax.yaxis.set_minor_locator(NullLocator())
        ax.set_xlim(-0.47, 6.47)
        ax.set_xticks(range(7), list(map(str, ticks)))
        ax.set_xlabel(mathtext(label), fontsize=7.2, labelpad=2.1)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#cccccc", lw=0.22)
        ax.tick_params(axis="both", length=2, pad=1.7, width=0.55, labelsize=6.25)
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines[["bottom", "left"]].set_color(ink)
        # Each tick doubles the size. Anchor the slope guide at the upper
        # gridline, independently of the measured times, in both panels.
        assert all(b == 2 * a for a, b in zip(ticks, ticks[1:]))
        ax.plot(
            [0, 4],
            [300 * ticks[0] / ticks[4], 300],
            color=ink,
            lw=0.95,
            linestyle=(0, (0.18, 2.5)),
            dash_capstyle="round",
            zorder=1.8,
        )
        ax.text(
            1.5,
            154,
            mathtext(rf"$\bigO({variable})$"),
            ha="center",
            va="center",
            fontsize=7.1,
            color=ink,
        )
        for field, title, series_color, mark, size, line in styles:
            # Position the three stages within each discrete size group.
            offset = {"screen": -0.21, "solver": 0.21, "proof": 0}[field]
            x = [i + offset for i in range(len(ticks))]
            y = [point[field] for point in values]
            (series,) = ax.plot(
                x,
                y,
                label=title,
                color=series_color,
                linestyle=line,
                linewidth=0.85,
                marker=mark,
                markersize=size,
                markeredgecolor=series_color,
                markeredgewidth=1.0,
                markerfacecolor="none",
            )
            assert series.get_color() == series.get_markeredgecolor() == series_color
            assert series.get_markerfacecolor() == "none"
    axes[0].set_ylabel("Time (ms)", labelpad=1.8)
    fig.legend(
        *axes[0].get_legend_handles_labels(),
        frameon=False,
        ncol=3,
        loc="upper center",
        borderaxespad=0.15,
        borderpad=0.12,
        columnspacing=1.3,
        handlelength=1.7,
        handletextpad=0.4,
    )
    assert all(h.get_markerfacecolor() == "none" for h in fig.legends[0].legend_handles)
    assert all(h.get_color() == h.get_markeredgecolor() for h in fig.legends[0].legend_handles)
    fig.canvas.draw()
    for ax in axes:
        ticks = ax.get_xticklabels()
        assert all(
            a.get_window_extent().x1 < b.get_window_extent().x0 for a, b in zip(ticks, ticks[1:])
        )
        assert ax.xaxis.label.get_window_extent().y1 < min(t.get_window_extent().y0 for t in ticks)
        assert fig.legends[0].get_window_extent().y0 > ax.get_window_extent().y1
        labels = [*ticks, *ax.get_yticklabels(), ax.xaxis.label, ax.yaxis.label, *ax.texts]
        for obj in [fig.legends[0], *(label for label in labels if label.get_text())]:
            box = obj.get_window_extent()
            assert (
                0 <= box.x0 < box.x1 <= fig.bbox.width and 0 <= box.y0 < box.y1 <= fig.bbox.height
            )
    output.parent.mkdir(exist_ok=True)
    fig.savefig(
        output, metadata={"CreationDate": None, "ModDate": None, "Subject": series_id(rows, source)}
    )
    plt.close(fig)
