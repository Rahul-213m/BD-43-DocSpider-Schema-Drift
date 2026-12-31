"""Generate the submission block diagram from reported benchmark counts."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = Path(__file__).with_name("block_diagram.png")

boxes = [
    (0.02, 0.57, 0.22, 0.25,
     "DocSpider source\n4,663 gold questions\nSQLite databases (excluded)"),
    (0.27, 0.57, 0.22, 0.25,
     "Deterministic migration\n159 non-empty DBs, 805 collections\n1,604,346 documents"),
    (0.52, 0.57, 0.22, 0.25,
     "Frozen benchmark\n4,601 tasks (614 dev + 3,987 train)\n1,078 unstable / 3,523 stable"),
    (0.77, 0.57, 0.21, 0.25,
     "Mistral predictions\n614 dev prompts + raw outputs\nMistral-7B-Instruct-v0.2"),
    (0.05, 0.16, 0.27, 0.27,
     "Deterministic drift grid\nrename / renest / retype / remove\nlevels 10 / 30 / 50\nseed 20261228; HMAC selected ids"),
    (0.37, 0.16, 0.26, 0.27,
     "Same temporary database per cell\nMistral prediction\n+ stale control + drift-aware control\n(dropped after scoring)"),
    (0.68, 0.16, 0.27, 0.27,
     "Scoring and reporting\npublished + ours comparators\ntaxonomy, paired drop CIs\ntables, figures, decisions"),
]
fig, ax = plt.subplots(figsize=(15, 7))
ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
colors = ["#e8f1fb", "#e9f7ef", "#fff6e5", "#f3e8fb", "#e8f1fb", "#e9f7ef", "#fff6e5"]
for (x, y, w, h, text), color in zip(boxes, colors):
    patch = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.012,rounding_size=0.02",
                           linewidth=1.4, edgecolor="#333333", facecolor=color)
    ax.add_patch(patch)
    ax.text(x + w/2, y + h/2, text, ha="center", va="center", fontsize=9.5)

def arrow(x1, y1, x2, y2):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=14,
                                 linewidth=1.4, color="#333333"))
arrow(0.24, 0.695, 0.27, 0.695)
arrow(0.49, 0.695, 0.52, 0.695)
arrow(0.63, 0.57, 0.63, 0.43)
arrow(0.52, 0.295, 0.68, 0.295)
arrow(0.77, 0.57, 0.19, 0.43)
arrow(0.19, 0.43, 0.37, 0.295)
# bottom feedback/report relation
arrow(0.63, 0.16, 0.63, 0.10)
ax.text(0.5, 0.04, "Final report: 20 dev databases, 614 dev tasks, 237 drift cells + 20 clean cells, 3 NA retype cells;\nno legacy grid numbers used; database and Spider data files excluded from submission.",
        ha="center", va="center", fontsize=9, color="#444444")
ax.set_title("DocSpider schema-drift benchmark: reproducible evaluation pipeline", fontsize=14, pad=12)
fig.tight_layout()
fig.savefig(OUT, dpi=160)
print(OUT)
