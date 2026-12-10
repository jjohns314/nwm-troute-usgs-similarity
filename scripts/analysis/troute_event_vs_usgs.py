"""Bland-Altman, Lin's CCC and errors-in-both regression: one t-route run vs USGS.

The run: alk05/routing-comparison-nwm-nextgen-troute, NWM short-range cycle
2026-04-30 00Z routed through t-route over VPU 03W (troute_output_202604300000.nc,
feature_id = NWM COMID, hours 01-18 UTC). Compared hour by hour with USGS
instantaneous discharge at the gaged reaches of the Alabama mask. The converted
Parquet (same flows keyed by NextGen nex- id) labels each outlet with its nexus.

    uv run python scripts/analysis/troute_event_vs_usgs.py

Inputs: <data>/t_route/troute_output_202604300000.nc and
converted_troute_output_202604300000.parquet, <data>/usgs_gages_discharge.parquet.
Writes results/figures/troute_vs_usgs_outlets.png, troute_vs_usgs_all_gages.png
and results/tables/troute_event_vs_usgs.csv.
"""

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import xarray as xr  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from similarity import paths  # noqa: E402
from similarity.data import filter_quality  # noqa: E402
from similarity import stats as S  # noqa: E402

OUT = paths.RESULTS / "figures"
NC = paths.event_input("t_route/troute_output_202604300000.nc")
PQ = paths.event_input("t_route/converted_troute_output_202604300000.parquet")
RNG = np.random.default_rng(42)

INK, INK2, MUTED, GRID, SURF = "#191919", "#666666", "#8d8c87", "#e6e6e6", "#ffffff"
POINT = "#257de0"
DEMING, OLS, THEIL = "#257de0", "#f47230", "#00b894"
OUTLETS = {"02424000": "Cahaba River", "02422500": "Mulberry Creek", "02408150": "Walnut Creek"}


def paired() -> tuple[pd.DataFrame, pd.DataFrame]:
    with xr.open_dataset(NC) as ds:
        flow = ds["flow"].load()
    # 2026 data are all still provisional: keep provisional values, drop flagged ones
    usgs = filter_quality(pd.read_parquet(paths.usgs_file()), "unflagged")
    pq = pd.read_parquet(PQ)
    gages = usgs.drop_duplicates("gage_id")[["gage_id", "feature_id"]]
    times = pd.DatetimeIndex(flow.time.values).tz_localize("UTC")  # reference time is UTC
    rows, info = [], []
    for g in gages.itertuples():
        if g.feature_id not in flow.feature_id.values:
            continue
        sim = pd.Series(flow.sel(feature_id=g.feature_id).values.astype(float), index=times)
        iv = (usgs[(usgs.gage_id == g.gage_id) & (usgs.record == "instantaneous")]
              .set_index("time")["discharge_cms"].sort_index())
        iv = iv[times[0] - pd.Timedelta("3h"): times[-1] + pd.Timedelta("3h")]
        if len(iv) < 10:
            continue
        # USGS value at each t-route time: linear interpolation of the 15-min record
        obs = iv.reindex(iv.index.union(times)).interpolate("time", limit=4).reindex(times)
        # nexus label from the converted Parquet, matched by identical flow series
        nex = next((n for n, d in pq.groupby("feature_id", observed=True)
                    if np.allclose(d.sort_values("time").flow.values, sim.values)), None) \
            if g.gage_id in OUTLETS else None
        # timing check: shift (hours) that minimises log RMSE
        lag = min(range(-3, 4), key=lambda k: np.nanmean(
            (np.log10(sim.clip(lower=1e-3)) -
             np.log10(iv.reindex(iv.index.union(times + pd.Timedelta(hours=k)))
                      .interpolate("time").reindex(times + pd.Timedelta(hours=k)).values.clip(1e-3))) ** 2))
        info.append({"gage": g.gage_id, "comid": g.feature_id, "nex": nex, "best_lag_h": lag,
                     "usgs_mean": obs.mean(), "troute_mean": sim.mean()})
        rows.append(pd.DataFrame({"gage": g.gage_id, "time": times, "troute": sim.values, "usgs": obs.values}))
    df = pd.concat(rows).dropna()
    return df[(df.troute > 0) & (df.usgs > 0)], pd.DataFrame(info)


def stats(x: np.ndarray, y: np.ndarray, lam: float = 1.0) -> dict:
    """similarity.stats results under the short keys the panels use."""
    ba, c = S.bland_altman(x, y), S.ccc(x, y)
    da, db = S.deming(x, y, lam)
    oa, ob = S.ols(x, y)
    return {"bias": ba["bias"], "lo": ba["loa_lo"], "hi": ba["loa_hi"], "r": c["r"], "ccc": c["ccc"],
            "cb": c["cb"], "dem_b": db, "dem_a": da, "ols_b": ob, "ols_a": oa}


def style(ax) -> None:
    ax.grid(color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.set_facecolor(SURF)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(MUTED)
    ax.tick_params(colors=INK2, labelsize=8)


def ba_panel(ax, x, y, st, title, connect=True) -> None:
    style(ax)
    m, d = (x + y) / 2, y - x
    if connect:  # hourly points in time order
        ax.plot(m, d, color=POINT, lw=1, alpha=0.4, zorder=2)
        ax.annotate("01h", (m[0], d[0]), xytext=(-6, 6), textcoords="offset points", fontsize=7, color=INK2, ha="right")
        ax.annotate("18h", (m[-1], d[-1]), xytext=(6, -10), textcoords="offset points", fontsize=7, color=INK2)
    ax.scatter(m, d, s=36 if connect else 22, color=POINT, alpha=0.85 if connect else 0.6,
               edgecolor=SURF, lw=1, zorder=3)
    ax.axhline(0, color=MUTED, lw=1)
    ax.axhline(st["bias"], color=INK, lw=2)
    for k in ("lo", "hi"):
        ax.axhline(st[k], color=INK2, lw=1.5, ls=(0, (5, 3)))
    xr_ = ax.get_xlim()[1]
    for k, lab in (("hi", "upper limit"), ("bias", "bias"), ("lo", "lower limit")):
        ax.annotate(f"{lab}  {10**st[k]:.2f}x", (xr_, st[k]), xytext=(4, 0), textcoords="offset points",
                    va="center", fontsize=8, color=INK, annotation_clip=False)
    ax.set_xlabel("mean of log10 flows  (log10 m³/s)", fontsize=9, color=INK2)
    ax.set_ylabel("log10 t-route − log10 USGS", fontsize=9, color=INK2)
    ax.set_title(title, fontsize=10, color=INK, loc="left")


def reg_panel(ax, x, y, st, title_extra="") -> None:
    style(ax)
    ax.scatter(x, y, s=30, color=POINT, alpha=0.7, edgecolor=SURF, lw=1, zorder=3)
    ts_a, ts_b = S.theil_sen(x, y)
    lo, hi = min(x.min(), y.min()), max(x.max(), y.max())
    pad = 0.1 * (hi - lo or 1)
    lim = np.array([lo - pad, hi + pad])
    ax.plot(lim, lim, color=INK, lw=1.5, ls=(0, (2, 2)), label="1:1")
    ax.plot(lim, st["ols_a"] + st["ols_b"] * lim, color=OLS, lw=2, label=f"OLS  b={st['ols_b']:.2f}")
    ax.plot(lim, ts_a + ts_b * lim, color=THEIL, lw=2, label=f"Theil–Sen  b={ts_b:.2f}")
    ax.plot(lim, st["dem_a"] + st["dem_b"] * lim, color=DEMING, lw=2, label=f"Deming  b={st['dem_b']:.2f}")
    ax.set_xlim(lim)
    ax.set_ylim(lim)
    ax.set_aspect("equal")
    ax.set_xlabel("log10 USGS  (m³/s)", fontsize=9, color=INK2)
    ax.set_ylabel("log10 t-route  (m³/s)", fontsize=9, color=INK2)
    ax.set_title(f"Regression vs 1:1{title_extra}\nCCC = {st['ccc']:.3f}  (r = {st['r']:.3f} × Cb = {st['cb']:.3f})",
                 fontsize=10, color=INK, loc="left")
    ax.legend(fontsize=8, frameon=True, framealpha=0.9, facecolor=SURF, edgecolor=GRID,
              loc="best", labelcolor=INK)
    return ts_b


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    df, info = paired()
    run = f"t-route run 2026-04-30 00Z, hours 01–18 UTC"
    table = []

    # --- figure 1: three basin-outlet gages, same layout as the retrospective figure ---
    fig, axes = plt.subplots(3, 2, figsize=(11, 10.8), facecolor=SURF)
    for row, (gid, name) in zip(axes, OUTLETS.items()):
        j = df[df.gage == gid].sort_values("time")
        x, y = np.log10(j.usgs.values), np.log10(j.troute.values)
        st = stats(x, y)
        nex = info.set_index("gage").nex.get(gid)
        ba_panel(row[0], x, y, st, f"{name} ({gid}, {nex}) — Bland–Altman\nn = {len(j)} hourly pairs")
        ts_b = reg_panel(row[1], x, y, st)
        table.append({"gage": gid, "site": name, "n": len(j), "bias": f"{100*(10**st['bias']-1):+.0f}%",
                      "LoA": f"{10**st['lo']:.2f}x to {10**st['hi']:.2f}x", "r": round(st["r"], 3),
                      "Cb": round(st["cb"], 3), "CCC": round(st["ccc"], 3), "Deming": round(st["dem_b"], 2),
                      "TheilSen": round(ts_b, 2), "OLS": round(st["ols_b"], 2)})
    fig.suptitle(f"t-route vs USGS instantaneous discharge — {run}", fontsize=12, color=INK, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 0.97, 0.98))
    fig.savefig(OUT / "troute_vs_usgs_outlets.png", dpi=130)

    # --- figure 2: all gaged reaches pooled ---
    x, y = np.log10(df.usgs.values), np.log10(df.troute.values)
    st = stats(x, y)
    gids = df.gage.unique()
    boot = []
    for _ in range(1000):  # cluster bootstrap: resample whole gages
        s = pd.concat([df[df.gage == g] for g in RNG.choice(gids, size=len(gids))])
        boot.append(stats(np.log10(s.usgs.values), np.log10(s.troute.values)))
    ci = pd.DataFrame(boot).quantile([0.025, 0.975])
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.6), facecolor=SURF)
    ba_panel(ax[0], x, y, st, f"All {len(gids)} gaged reaches pooled — Bland–Altman\n"
                             f"n = {len(df)} gage-hours; bias CI (by gage) "
                             f"{10**ci.bias.iloc[0]:.2f}x to {10**ci.bias.iloc[1]:.2f}x", connect=False)
    ts_b = reg_panel(ax[1], x, y, st)
    fig.suptitle(f"t-route vs USGS, all gages — {run}", fontsize=12, color=INK, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 0.97, 0.95))
    fig.savefig(OUT / "troute_vs_usgs_all_gages.png", dpi=130)
    table.append({"gage": "all", "site": f"{len(gids)} gages", "n": len(df),
                  "bias": f"{100*(10**st['bias']-1):+.0f}% ({100*(10**ci.bias.iloc[0]-1):+.0f}% to {100*(10**ci.bias.iloc[1]-1):+.0f}%)",
                  "LoA": f"{10**st['lo']:.2f}x to {10**st['hi']:.2f}x", "r": round(st["r"], 3),
                  "Cb": round(st["cb"], 3), "CCC": f"{st['ccc']:.3f} ({ci.ccc.iloc[0]:.3f}-{ci.ccc.iloc[1]:.3f})",
                  "Deming": f"{st['dem_b']:.2f} ({ci.dem_b.iloc[0]:.2f}-{ci.dem_b.iloc[1]:.2f})",
                  "TheilSen": round(ts_b, 2), "OLS": round(st["ols_b"], 2)})

    pd.set_option("display.width", 250)
    tab = pd.DataFrame(table)
    dest = paths.RESULTS / "tables" / "troute_event_vs_usgs.csv"
    tab.to_csv(dest, index=False)
    info.to_csv(dest.with_name("troute_event_gage_info.csv"), index=False, float_format="%.4g")
    print(tab.to_string(index=False))
    print()
    print(info.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
