"""Shared figure helpers for the similarity criteria (one style for every figure)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from . import criteria  # noqa: E402

INK, INK2, GRID, BAND = "#191919", "#666666", "#e6e6e6", "#efefef"
MARK = {"equivalent": ("o", INK, INK), "inconclusive": ("o", "white", INK),
        "different": ("X", INK, INK), "insufficient data": ("s", "white", INK2)}
GROUP_ORDER = {"outlet": 0, "headwater": 1, "nested": 2}


def group_of(r) -> str:
    """'outlet', 'headwater' or 'nested' from a gage_nesting() row."""
    if r.is_outlet:
        return "outlet"
    if r.is_headwater:
        return "headwater"
    return "nested"


def style(ax) -> None:
    ax.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=8)


def regime_figure(tab: pd.DataFrame, out: Path, title: str, reference: str = "USGS") -> None:
    """Ratio and 90% interval for each of the four tests, one row per gage, verdict markers."""
    tab = tab[tab.verdict != "insufficient data"].copy()
    if tab.empty:
        return
    tab["_g"] = tab.group.map(GROUP_ORDER)
    tab = tab.sort_values(["_g", "gage_id"])
    fig, axes = plt.subplots(1, 4, figsize=(12, 0.36 * len(tab) + 1.8), sharey=True)
    y = np.arange(len(tab))
    for ax, test in zip(axes, criteria.TESTS):
        m = tab[f"{test}_margin"].iloc[0]
        ax.axvspan(1 / (1 + m), 1 + m, color=BAND, zorder=0)
        ax.axvline(1, color=INK2, lw=0.8)
        ax.hlines(y, tab[f"{test}_ci90_lo"], tab[f"{test}_ci90_hi"], color=INK, lw=2)
        for k, (_, r) in enumerate(tab.iterrows()):
            mk, fc, ec = MARK[r[f"{test}_result"]]
            ax.plot(r[f"{test}_ratio"], k, mk, ms=8, mfc=fc, mec=ec, mew=1.5)
        ax.set_xscale("log")
        ax.set_xlim(0.2, 22)
        ax.set_xticks([0.25, 1, 4, 16], ["×¼", "×1", "×4", "×16"])
        ax.minorticks_off()
        ax.set_title(f"{test}\n(margin ±{m:.0%})", fontsize=9, color=INK)
        style(ax)
    labels = [f"{r.gage_id} {str(r.station_name)[:24]} [{r.group}]" for r in tab.itertuples()]
    axes[0].set_yticks(y, labels, fontsize=7.5)
    axes[0].invert_yaxis()
    handles = [plt.Line2D([], [], ls="none", marker=MARK[k][0], mfc=MARK[k][1], mec=MARK[k][2], ms=8,
                          mew=1.5, label=k) for k in ("equivalent", "inconclusive", "different")]
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=8)
    fig.suptitle(title, x=0.01, ha="left", fontsize=11, color=INK)
    fig.text(0.01, 0.955, f"Ratio to {reference} with 90% water-year bootstrap interval (volume: TOST "
             "interval); grey band = equivalence margin", fontsize=8, color=INK2)
    fig.tight_layout(rect=(0, 0.04, 1, 0.94))
    fig.savefig(out, dpi=140, bbox_inches="tight")
    plt.close(fig)
