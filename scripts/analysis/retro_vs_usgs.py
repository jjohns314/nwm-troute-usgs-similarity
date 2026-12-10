"""NWM v3.0 retrospective vs USGS: method-comparison statistics.

Figure (three basin outlets, daily): Bland-Altman on the left, regression
(OLS, Theil-Sen, Deming) against the 1:1 line with Lin's CCC on the right.
Table (all 19 gages, daily and hourly): every statistic in
similarity.stats.summarize, water-year bootstrap 95% intervals for bias, CCC
and the Deming slope, and a TOST equivalence test on water-year mean flows.

    uv run python scripts/analysis/retro_vs_usgs.py [--boot 500]

Writes results/figures/retro_vs_usgs_outlets.png and
results/tables/retro_vs_usgs_all_gages.csv.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from similarity import paths, stats  # noqa: E402
from similarity.data import daily_mean, gage_reaches, load_retro, load_usgs  # noqa: E402

RETRO = ("1979-02-01T01:00Z", "2023-02-01T00:00Z")
OUTLETS = {"02424000": "Cahaba River", "02422500": "Mulberry Creek", "02408150": "Walnut Creek"}
INK, INK2, MUTED, GRID = "#191919", "#666666", "#8d8c87", "#e6e6e6"
POINT = "#84b9f3"                       # light step of the sequential blue
DEMING, OLS, THEIL = "#257de0", "#f47230", "#00b894"   # categorical slots 1-3


def boot_fn(j: pd.DataFrame) -> dict:
    lx, ly = np.log10(j.x.values), np.log10(j.y.values)
    return {"bias": (ly - lx).mean(), "ccc": stats.ccc(lx, ly)["ccc"], "deming_b": stats.deming(lx, ly)[1]}


def style(ax) -> None:
    ax.grid(color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(MUTED)
    ax.tick_params(colors=INK2, labelsize=8)


def outlet_figure(daily: dict[str, pd.DataFrame], out: Path) -> None:
    fig, axes = plt.subplots(3, 2, figsize=(11, 10.8))
    for row, (gid, name) in zip(axes, OUTLETS.items()):
        j = stats.pair(daily["nwm"][gid], daily["usgs"][gid])
        x, y = np.log10(j.x.values), np.log10(j.y.values)
        ba, c = stats.bland_altman(x, y), stats.ccc(x, y)
        da, db = stats.deming(x, y)
        oa, ob = stats.ols(x, y)
        ta, tb = stats.theil_sen(x, y)
        wy = stats.water_year(j.index)
        ax = row[0]
        style(ax)
        m, d = (x + y) / 2, y - x
        ax.scatter(m, d, s=4, color=POINT, alpha=0.35, lw=0, rasterized=True)
        ax.axhline(0, color=MUTED, lw=1)
        ax.axhline(ba["bias"], color=INK, lw=2)
        for k in ("loa_lo", "loa_hi"):
            ax.axhline(ba[k], color=INK2, lw=1.5, ls=(0, (5, 3)))
        xr = ax.get_xlim()[1]
        for k, lab in (("loa_hi", "upper limit"), ("bias", "bias"), ("loa_lo", "lower limit")):
            ax.annotate(f"{lab}  {10**ba[k]:.2f}x", (xr, ba[k]), xytext=(4, 0), textcoords="offset points",
                        va="center", fontsize=8, color=INK, annotation_clip=False)
        ax.set_xlabel("mean of log10 flows  (log10 m³/s)", fontsize=9, color=INK2)
        ax.set_ylabel("log10 NWM − log10 USGS", fontsize=9, color=INK2)
        ax.set_title(f"{name} ({gid}) — Bland–Altman\nWY{wy.min()}-{wy.max()}, n={len(j):,} days",
                     fontsize=10, color=INK, loc="left")
        ax = row[1]
        style(ax)
        ax.scatter(x, y, s=4, color=POINT, alpha=0.35, lw=0, rasterized=True)
        lim = np.array([min(x.min(), y.min()), max(x.max(), y.max())])
        ax.plot(lim, lim, color=INK, lw=1.5, ls=(0, (2, 2)), label="1:1")
        ax.plot(lim, oa + ob * lim, color=OLS, lw=2, label=f"OLS  b={ob:.2f}")
        ax.plot(lim, ta + tb * lim, color=THEIL, lw=2, label=f"Theil–Sen  b={tb:.2f}")
        ax.plot(lim, da + db * lim, color=DEMING, lw=2, label=f"Deming  b={db:.2f}")
        ax.set_aspect("equal")
        ax.set_xlabel("log10 USGS  (m³/s)", fontsize=9, color=INK2)
        ax.set_ylabel("log10 NWM  (m³/s)", fontsize=9, color=INK2)
        ax.set_title(f"Regression vs 1:1\nCCC = {c['ccc']:.3f}  (r = {c['r']:.3f} × Cb = {c['cb']:.3f})",
                     fontsize=10, color=INK, loc="left")
        ax.legend(fontsize=8, frameon=True, framealpha=0.9, edgecolor=GRID, loc="best", labelcolor=INK)
    fig.suptitle("NWM v3.0 retrospective vs USGS daily discharge — method-comparison views",
                 fontsize=12, color=INK, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 0.97, 0.98))
    fig.savefig(out, dpi=130)
    plt.close(fig)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--boot", type=int, default=500)
    a = p.parse_args()

    gr = gage_reaches()
    fid = dict(zip(gr.feature_id.astype(str), gr.gage_id))
    nwm_h = load_retro("streamflow", list(fid), *RETRO).rename(columns=fid)
    usgs_h = load_usgs("instantaneous", list(gr.gage_id), *RETRO)
    daily = {"nwm": daily_mean(nwm_h), "usgs": load_usgs("daily", list(gr.gage_id))}
    hourly = {"nwm": nwm_h, "usgs": usgs_h}

    rows = []
    for _, r in gr.iterrows():
        for scale, src in (("daily", daily), ("hourly", hourly)):
            if r.gage_id not in src["usgs"]:
                rows.append({"gage_id": r.gage_id, "station_name": r.station_name, "scale": scale, "n": 0})
                continue
            j = stats.pair(src["nwm"][r.gage_id], src["usgs"][r.gage_id])
            row = {"gage_id": r.gage_id, "station_name": r.station_name, "scale": scale,
                   **stats.summarize(j.y, j.x)}
            if scale == "daily" and len(np.unique(stats.water_year(j.index))) >= 3:
                b = stats.block_bootstrap(j, boot_fn, n=a.boot)
                for k in ("bias", "ccc", "deming_b"):
                    row[f"{k}_ci95_lo"], row[f"{k}_ci95_hi"] = np.percentile(b[k], [2.5, 97.5])
                # bias is in log10 units; the same interval as a flow ratio
                row["bias_ratio_ci95_lo"] = 10 ** row["bias_ci95_lo"]
                row["bias_ratio_ci95_hi"] = 10 ** row["bias_ci95_hi"]
                wy = stats.water_year(j.index)
                counts = pd.Series(wy).value_counts()
                full = np.isin(wy, counts[counts >= 330].index)
                ann = j[full].groupby(wy[full]).mean()
                t = stats.tost_log_ratio(ann.y.values, ann.x.values, margin=0.20)
                row.update({f"tost20_{k}": v for k, v in t.items()})
            rows.append(row)
            print(f"{r.gage_id} {scale}: n={row['n']}", flush=True)
    tab = pd.DataFrame(rows)
    dest = paths.RESULTS / "tables" / "retro_vs_usgs_all_gages.csv"
    tab.to_csv(dest, index=False, float_format="%.5g")
    outlet_figure(daily, paths.RESULTS / "figures" / "retro_vs_usgs_outlets.png")

    d = tab[tab.scale == "daily"].set_index("gage_id")
    pd.set_option("display.width", 220)
    print(d[["station_name", "n", "bias_ratio", "loa_lo_ratio", "loa_hi_ratio", "ccc", "r", "cb",
             "deming_b", "kge", "tost20_mean_ratio", "tost20_equivalent"]].round(3).to_string())
    print(f"wrote {dest}")


if __name__ == "__main__":
    main()
