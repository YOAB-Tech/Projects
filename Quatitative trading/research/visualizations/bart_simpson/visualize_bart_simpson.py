"""Render an illustrative, synthetic Bart Simpson topping pattern."""

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle


rows = [
    # label, open, high, low, close, volume
    ("run", 98.0, 100.0, 97.0, 99.0, 0.8),
    ("run", 99.0, 101.0, 98.5, 100.5, 0.9),
    ("run", 100.0, 103.5, 99.8, 103.0, 1.1),
    ("spike", 103.0, 112.0, 102.5, 111.0, 2.4),
    ("hair", 111.0, 112.0, 110.0, 110.6, 0.8),
    ("hair", 110.7, 112.1, 110.2, 111.3, 0.9),
    ("hair", 111.2, 111.9, 110.1, 110.8, 0.8),
    ("hair", 110.8, 111.8, 109.8, 111.0, 0.9),
    ("break", 110.0, 110.5, 108.2, 108.8, 1.7),
    ("exit", 108.5, 109.2, 107.8, 108.4, 1.0),
]

fig, (ax, volume_ax) = plt.subplots(
    2,
    1,
    figsize=(13, 8),
    sharex=True,
    gridspec_kw={"height_ratios": [4, 1]},
)
up, down = "#16845b", "#d64b4b"
for index, (kind, open_, high, low, close, volume) in enumerate(rows):
    color = up if close >= open_ else down
    ax.vlines(index, low, high, color=color, linewidth=1.4)
    body_low = min(open_, close)
    body_height = max(abs(close - open_), 0.08)
    ax.add_patch(
        Rectangle(
            (index - 0.28, body_low),
            0.56,
            body_height,
            facecolor=color,
            edgecolor=color,
            alpha=0.9,
        )
    )
    volume_ax.bar(
        index,
        volume,
        width=0.58,
        color=color,
        alpha=0.75,
    )

neckline = min(row[3] for row in rows if row[0] == "hair")
spike_midpoint = (rows[3][1] + rows[3][4]) / 2
ax.axhline(neckline, color="#7c3aed", linestyle="--", linewidth=1.4)
ax.text(
    0.1,
    neckline - 0.25,
    f"Neckline = lowest hair low ≈ {neckline:.1f}",
    color="#6d28d9",
    fontsize=10,
    va="top",
)
ax.axhline(
    spike_midpoint,
    color="#64748b",
    linestyle=":",
    linewidth=1.1,
)
ax.text(
    0.1,
    spike_midpoint - 0.18,
    f"Spike midpoint ≈ {spike_midpoint:.1f}",
    color="#475569",
    fontsize=9,
    va="top",
)

ax.annotate(
    "1. Run-up + large bullish spike\nclose near high, volume expands",
    xy=(3, 111.5),
    xytext=(1.1, 115.2),
    arrowprops={"arrowstyle": "->", "color": "#111827"},
    fontsize=10,
)
ax.annotate(
    "2. “Hair”: several small candles\nsideways near the high",
    xy=(5.5, 112.0),
    xytext=(5.0, 116.0),
    arrowprops={"arrowstyle": "->", "color": "#111827"},
    fontsize=10,
    ha="center",
)
ax.annotate(
    "3. Completed close below neckline\nconfirms bearish breakdown",
    xy=(8, 108.8),
    xytext=(5.8, 105.0),
    arrowprops={"arrowstyle": "->", "color": "#b91c1c"},
    color="#991b1b",
    fontsize=10,
)
ax.annotate(
    "4. Long-only engine exits\nat next open",
    xy=(9, 108.5),
    xytext=(7.7, 112.8),
    arrowprops={"arrowstyle": "->", "color": "#b91c1c"},
    color="#991b1b",
    fontsize=10,
)

ax.set_title(
    "Illustrative Bart Simpson topping pattern (synthetic data)",
    fontsize=14,
    weight="bold",
)
ax.set_ylabel("Price")
ax.set_ylim(95.5, 118.0)
ax.grid(alpha=0.2)
volume_ax.set_ylabel("Volume")
volume_ax.set_xlabel("Trading day")
volume_ax.grid(alpha=0.2, axis="y")
ax.set_xticks(range(len(rows)))
ax.set_xticklabels(
    ["", "", "", "Spike", "Hair 1", "Hair 2", "Hair 3", "Hair 4", "Break", "Exit"]
)
fig.tight_layout()
output = Path(__file__).with_name("bart_simpson_pattern.png")
fig.savefig(output, dpi=170, bbox_inches="tight")
print(output.resolve())
