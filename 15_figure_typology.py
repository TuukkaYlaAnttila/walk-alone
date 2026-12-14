"""
Step 15: the greenwashing typology figure for the literature review (no data).

  Redrawn after Delmas and Burbano (2011, Figure 1, p. 67): firms sorted by environmental performance
  (poor or good) and by communication about it (positive or none). Greenwashing = poor performance with
  positive communication. Their figure is not copied: same four categories, our own layout and style; the axis titles add (talk) and (walk), our terms.
  Caption for the thesis: "Source: adapted from Delmas and Burbano (2011, p. 67)."

Inputs:  none
Outputs: results/figures/figure_1_greenwashing_typology (.png at 300 dpi and .pdf)
Run:     python3 replication/15_figure_typology.py
Style:   same font and colours as step 12 (orange #eb6834, here as a light tint).
"""

from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/figures"
OUT.mkdir(parents=True, exist_ok=True)

INK, INK2 = "#0b0b0b", "#52514e"   # text colours, as in step 12
CELL = "#efeeeb"                    # light grey for the three other types
GREENWASH = "#fbded2"               # light tint of the thesis orange for the greenwashing cell
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})

# The drawing area is measured in inches, so positions below are easy to adjust.
W, H = 5.5, 3.3
fig = plt.figure(figsize=(W, H))
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, W)
ax.set_ylim(0, H)
ax.axis("off")

# Cell grid: two columns (poor, good performance) and two rows (no, positive communication).
left, bottom = 1.75, 0.70           # lower-left corner of the grid
cw, ch, space = 1.80, 1.15, 0.05    # cell width, cell height, white space between cells
cells = [  # (column, row, label, is greenwashing)
    (0, 1, "Greenwashing firms", True),
    (1, 1, "Vocal green firms", False),
    (0, 0, "Silent brown firms", False),
    (1, 0, "Silent green firms", False),
]
for col, row, label, gw in cells:
    x, y = left + col * (cw + space), bottom + row * (ch + space)
    ax.add_patch(Rectangle((x, y), cw, ch, facecolor=GREENWASH if gw else CELL, edgecolor="none"))
    ax.text(x + cw / 2, y + ch / 2, label, ha="center", va="center", fontsize=10, color=INK,
            fontweight="bold" if gw else "normal")

# Column labels and the horizontal axis title, below the grid.
for col, label in enumerate(["Poor", "Good"]):
    ax.text(left + col * (cw + space) + cw / 2, bottom - 0.17, label, ha="center", va="center", color=INK)
ax.text(left + cw + space / 2, bottom - 0.48, "Environmental performance (walk)", ha="center", va="center",
        color=INK, fontweight="bold")

# Row labels and the vertical axis title, left of the grid.
for row, label in enumerate(["No\ncommunication", "Positive\ncommunication"]):
    ax.text(left - 0.12, bottom + row * (ch + space) + ch / 2, label, ha="right", va="center", color=INK,
            linespacing=1.3)
ax.text(0.35, bottom + ch + space / 2, "Communication about\nenvironmental performance\n(talk)", ha="center",
        va="center", rotation=90, color=INK, fontweight="bold", linespacing=1.3)

fig.savefig(OUT / "figure_1_greenwashing_typology.png", dpi=300, bbox_inches="tight", facecolor="white")
fig.savefig(OUT / "figure_1_greenwashing_typology.pdf", bbox_inches="tight", facecolor="white")
print("Saved", OUT / "figure_1_greenwashing_typology.png", "and .pdf")
