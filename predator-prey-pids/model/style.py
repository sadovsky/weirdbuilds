"""One look for every figure: fixed colour per species, quiet axes."""
import matplotlib

RABBIT = "#257de0"   # blue  - always rabbits
FOX = "#f47230"      # orange - always foxes
MODEL = "#666666"    # grey dashes - always the ODE
INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"


def apply():
    matplotlib.rcParams.update({
        "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
        "axes.edgecolor": MUTED, "axes.labelcolor": INK, "text.color": INK,
        "xtick.color": MUTED, "ytick.color": MUTED, "axes.grid": True, "grid.color": GRID,
        "grid.linewidth": 0.8, "axes.spines.top": False, "axes.spines.right": False,
        "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlelocation": "left",
        "axes.labelsize": 10, "legend.frameon": False, "lines.linewidth": 2, "font.size": 10,
    })
