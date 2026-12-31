"""Draw the shared histogram comparison and CoCert query workflow."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle

from .notation import mathtext

WIDTH, MARGIN = 228.0, 2.0
LEFT, RIGHT = 4.0, 224.0
INCLUSION_WIDTH_BP = 241.14749 * 72 / 72.27
FONT_SCALE = (WIDTH + 2 * MARGIN) / INCLUSION_WIDTH_BP
BLUE, GRAY, TEAL, PURPLE = "#245A8D", "#59636E", "#006B5E", "#744488"
INTERVAL = "#FCF3DD"
BEFORE, AFTER = (0.36, 0.63, 0.24), (0.54, 0.17, 0.46)


def text(ax, x, y, label, *, heading=False, color=GRAY, align="center"):
    return ax.text(
        x,
        y,
        mathtext(label),
        ha=align,
        va="center",
        fontsize=(6.5 if heading else 6.0) * FONT_SCALE,
        fontweight="bold" if heading else "normal",
        color=color,
    )


def process(ax, x, y, width, height):
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            width,
            height,
            boxstyle="round,pad=0,rounding_size=2",
            facecolor="#edf3f8",
            edgecolor=BLUE,
            linewidth=0.85,
        )
    )


def arrow(ax, start, end):
    ax.add_patch(
        FancyArrowPatch(
            start,
            end,
            arrowstyle="-|>,head_length=.30,head_width=.15",
            mutation_scale=8,
            linewidth=0.85,
            color=GRAY,
            shrinkA=0,
            shrinkB=0,
        )
    )


def document(ax, x, y, width, height):
    fold_x, fold_y = 7.0, 2.5
    ax.add_patch(
        Polygon(
            [
                (x, y),
                (x + width, y),
                (x + width, y + height - fold_y),
                (x + width - fold_x, y + height),
                (x, y + height),
            ],
            closed=True,
            facecolor="white",
            edgecolor=GRAY,
            linewidth=0.8,
        )
    )
    ax.plot(
        [x + width - fold_x, x + width - fold_x, x + width],
        [y + height, y + height - fold_y, y + height - fold_y],
        color=GRAY,
        linewidth=0.65,
    )


def answer(ax, x, width, label, *, verified=True):
    ax.add_patch(
        FancyBboxPatch(
            (x, 0.5),
            width,
            8,
            boxstyle="round,pad=0,rounding_size=3",
            facecolor=BLUE if verified else "white",
            edgecolor="none" if verified else GRAY,
            linewidth=0.75,
        )
    )
    text(ax, x + width / 2, 4.5, label, color="white" if verified else GRAY)


def canvas(height, bottom=0):
    figure_width, figure_height = WIDTH + 2 * MARGIN, height + 2 * MARGIN
    fig = plt.figure(figsize=(figure_width / 72, figure_height / 72))
    ax = fig.add_axes(
        [
            MARGIN / figure_width,
            MARGIN / figure_height,
            WIDTH / figure_width,
            height / figure_height,
        ]
    )
    ax.set(xlim=(0, WIDTH), ylim=(bottom, bottom + height))
    ax.axis("off")
    return fig, ax


def bars(ax, x, y, width, height, values, color, remainder=None):
    step = width / len(values)
    for j, value in enumerate(values):
        start = x + (j + 0.12) * step
        ax.add_patch(
            Rectangle((start, y), 0.66 * step, height * value, facecolor=color, edgecolor="none")
        )
        if remainder is not None:
            ax.add_patch(
                Rectangle(
                    (start, y + height * value),
                    0.66 * step,
                    height * remainder[j],
                    facecolor=PURPLE,
                    edgecolor="none",
                )
            )
    ax.plot([x, x + width], [y, y], color=GRAY, linewidth=0.55)


def histogram_frame(ax, x, y, width, height, fill="#f7f8f9"):
    ax.add_patch(Rectangle((x, y), width, height, facecolor=fill, edgecolor=GRAY, linewidth=0.8))


def windows():
    fig, ax = canvas(69, bottom=4)
    left, cut, right = 74, 99, 124
    histogram_frame(ax, left, 5, right - left, 56, INTERVAL)
    ax.plot([cut, cut], [6, 60], color=GRAY, linewidth=0.75, linestyle=(0, (1, 2)))
    text(ax, 34, 67.5, r"Before $\querytime$", color=TEAL)
    text(ax, 151, 67.5, r"From $\querytime$ onward", color=PURPLE)
    for position, label in [
        (left, r"$\prevtime$"),
        (cut, r"$\querytime$"),
        (right, r"$\nexttime$"),
    ]:
        text(ax, position, 67.5, label)

    process(ax, 176, 5, 48, 67)
    text(ax, 200, 67.5, "Normalize sides", color=BLUE)
    rows = [
        (54, "1", 25.6, 20.8, (0.40, 0.75, 0.45), (0.65, 0.30, 0.60)),
        (33, r"\pairidx", 32.0, 16.0, (0.70, 0.90, 0.55), (0.40, 0.25, 0.50)),
        (12, r"\npairs", 20.8, 22.4, (0.25, 0.50, 0.40), (0.70, 0.55, 0.65)),
    ]
    # Extending a window on either side can only add counts to each bin.
    for duration, counts in ((2, 4), (3, 5)):
        ordered = sorted(rows, key=lambda row: row[duration])
        for shorter, longer in zip(ordered, ordered[1:]):
            assert all(a <= b for a, b in zip(shorter[counts], longer[counts], strict=True))
    for y, scale, a_width, c_width, a_bins, c_bins in rows:
        text(ax, LEFT, y, rf"Pair ${{{scale}}}$", align="left")
        # The regions of known counts retain their relative durations.
        for x, width, label, values in [
            (64 - a_width, a_width, rf"$\leftvec_{scale}$", a_bins),
            (134, c_width, rf"$\rightvec_{scale}$", c_bins),
        ]:
            histogram_frame(ax, x, y - 7, width, 14)
            text(ax, x + width / 2, y + 3.2, label)
            bars(ax, x + 2, y - 5, width - 4, 4.6, values, GRAY)
        for x in [69, 129]:
            text(ax, x, y, "+")
        for x, label, values, color in [
            (left, r"$\splitvec$", BEFORE, TEAL),
            (cut, r"$\boundaryvec-\splitvec$", AFTER, PURPLE),
        ]:
            text(ax, x + 12.5, y + 3.2, label, color=color)
            bars(ax, x + 3, y - 5, 19, 5.5, values, color)
        arrow(ax, (136 + c_width, y), (174, y))
        text(ax, 200, y, rf"$\TV_{scale}(\splitvec)$")
    ax.text(
        cut,
        43.3,
        mathtext(r"$\boundaryvec=\splitvec+(\boundaryvec-\splitvec)$"),
        ha="center",
        va="center",
        fontsize=6 * FONT_SCALE,
        color=GRAY,
        bbox=dict(facecolor=INTERVAL, edgecolor="none", pad=0.35),
    )
    for y in [43.5, 22.5]:
        for x in [16, 200]:
            text(ax, x, y, r"$\vdots$")
    return fig, ax


def workflow():
    fig, ax = canvas(66)
    screen_width = 86
    screen_center = LEFT + screen_width / 2
    solve_center = RIGHT - screen_width / 2
    for x, center, name, detail in [
        (LEFT, screen_center, "Screen", "Preliminary checks"),
        (RIGHT - screen_width, solve_center, "Solve", "Joint convex test"),
    ]:
        process(ax, x, 49, screen_width, 16)
        text(ax, center, 61, name, heading=True, color=BLUE)
        text(ax, center, 53.5, detail)
    text(ax, 114, 60, "No candidate")
    arrow(ax, (92, 52), (136, 52))
    ax.plot(
        [screen_center, screen_center, solve_center, solve_center],
        [48.5, 45.5, 45.5, 48.5],
        color=GRAY,
        linewidth=0.85,
    )
    arrow(ax, (WIDTH / 2, 45.5), (WIDTH / 2, 39.5))

    process(ax, LEFT, 15, RIGHT - LEFT, 24)
    text(ax, WIDTH / 2, 34.5, "Verify certificate", heading=True, color=BLUE)
    document(ax, 6, 16.5, 82, 14)
    document(ax, 91, 16.5, 80, 14)
    text(ax, 26, 23.5, "Proposed\nsplit $\\splitvec$")
    text(ax, 111, 23.5, "Proposed\nlower bound")
    text(ax, 198.5, 23.5, "None verified\nafter retries")
    bars(ax, 50, 18.3, 27, 10.5, BEFORE, TEAL, remainder=AFTER)
    for y, length in [(27, 21), (23, 25), (19, 19)]:
        ax.plot([133, 133 + length], [y, y], color="#30363b", linewidth=1.2, solid_capstyle="butt")
    for x, width, label, verified in [
        (6, 82, "Compatible split", True),
        (91, 80, "Shift certified", True),
        (175, 47, "Undecided", False),
    ]:
        center = x + width / 2
        arrow(ax, (center, 14.5), (center, 8.5))
        answer(ax, x, width, label, verified=verified)
    return fig, ax


def save(fig, ax, destination, name):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    outside = [
        item.get_text()
        for item in ax.texts
        if not fig.bbox.contains(*item.get_window_extent(renderer).p0)
        or not fig.bbox.contains(*item.get_window_extent(renderer).p1)
    ]
    if outside:
        raise ValueError(f"Text outside {name}: {outside}")
    fig.savefig(
        destination / f"{name}.pdf",
        dpi=240,
        metadata={"Creator": "Matplotlib; CoCert method overview", "CreationDate": None},
    )
    plt.close(fig)


def render(destination):
    destination.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "mathtext.fontset": "dejavusans",
            "pdf.fonttype": 42,
            "savefig.facecolor": "white",
        }
    )
    for name, draw in [("windows", windows), ("allocation", workflow)]:
        fig, ax = draw()
        save(fig, ax, destination, f"shared-completion-{name}")
