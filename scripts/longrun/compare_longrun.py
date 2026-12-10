"""Compare a long t-route run with the NWM v3.0 retrospective and USGS.

Three questions, each answered at every gage in the mask:

  A. Does t-route reproduce the NWM? (t-route vs NWM retrospective, hourly)
     Same forcing, same network, same Muskingum-Cunge physics, so this should
     agree to within a few percent; anything larger is a setup problem
     (warm start, lake, timing) and must be explained before B.
  B. Is t-route as close to USGS as the NWM is? (t-route vs USGS and NWM vs
     USGS on the same hours/days; paired water-year bootstrap of the
     difference in CCC and bias)
  C. Are annual volumes equivalent? (TOST on water-year mean flows: t-route vs
     NWM within +/-5%, each model vs USGS within +/-20%)

    uv run python scripts/longrun/compare_longrun.py runs/<name> [--spinup-days 7]

Writes results/longrun/<name>/: stats_hourly.csv, stats_daily.csv,
bootstrap_daily.csv, tost_annual.csv, summary.md and three figures.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from similarity import criteria, paths, stats  # noqa: E402
from similarity.data import daily_mean, gage_nesting, gage_reaches, load_retro, load_usgs  # noqa: E402
from similarity.plots import group_of, regime_figure  # noqa: E402

# fixed categorical order (reference palette slots 1-3): one color per source everywhere
COLOR = {"troute": "#257de0", "nwm": "#f47230", "usgs": "#00b894"}
LABEL = {"troute": "t-route", "nwm": "NWM v3.0 retro", "usgs": "USGS"}
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
PAIRS = [("troute", "nwm"), ("troute", "usgs"), ("nwm", "usgs")]   # (tested, reference)
TOST_MARGIN = {("troute", "nwm"): 0.05, ("troute", "usgs"): 0.20, ("nwm", "usgs"): 0.20}
MARGINS = {("troute", "nwm"): criteria.MODEL_VS_MODEL, ("troute", "usgs"): criteria.MODEL_VS_OBS,
           ("nwm", "usgs"): criteria.MODEL_VS_OBS}
# gages below Lake Purdy, which this run routes as plain channel (docs/05-long-run.md)
BELOW_PURDY = {"02423414", "02423425", "02423496", "02423500", "02423555", "02423647", "02424000"}


def style(ax) -> None:
    ax.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=8)


def common(frames: dict[str, pd.DataFrame], g: str) -> pd.DataFrame:
    """Rows where all three sources have a positive value for gage g."""
    j = pd.concat({k: f[g] for k, f in frames.items() if g in f}, axis=1).dropna()
    return j[(j > 0).all(axis=1)] if len(j.columns) == 3 else j.iloc[0:0]


def pair_rows(frames: dict[str, pd.DataFrame], g: str, y: str, x: str) -> pd.DataFrame:
    """Rows for one comparison. t-route vs NWM (question A) uses every shared
    row; the two comparisons against USGS use only rows where all three
    sources exist, so t-route and NWM are scored on the same days (question B)."""
    if (y, x) != ("troute", "nwm"):
        return common(frames, g)
    if g not in frames[y] or g not in frames[x]:
        return pd.DataFrame(columns=[y, x])
    j = pd.concat({y: frames[y][g], x: frames[x][g]}, axis=1).dropna()
    return j[(j > 0).all(axis=1)]


def usgs_daily(gages: list[str], d0, d1, hourly: pd.DataFrame) -> pd.DataFrame:
    """Published USGS daily means, with gaps filled by UTC-6 daily means of the
    hourly (15-minute) record. Some gages (02423110, and 02423647 after 2014)
    have 15-minute data but no published daily values in the run period."""
    pub = load_usgs("daily", gages, d0, d1)
    from_iv = daily_mean(hourly, min_hours=20).loc[d0:d1]
    out = pub.combine_first(from_iv)
    return out[[g for g in gages if g in out]]


def stats_table(frames: dict[str, pd.DataFrame], gr: pd.DataFrame, scale: str) -> pd.DataFrame:
    rows = []
    for _, r in gr.iterrows():
        for y, x in PAIRS:
            j = pair_rows(frames, r.gage_id, y, x)
            s = stats.summarize(j[y], j[x]) if len(j) else {"n": 0}
            rows.append({"scale": scale, "gage_id": r.gage_id, "station_name": r.station_name,
                         "feature_id": r.feature_id, "tested": y, "reference": x, **s})
    return pd.DataFrame(rows)


def boot_stats(j: pd.DataFrame) -> dict:
    lt, ln, lu = (np.log10(j[c].values) for c in ("troute", "nwm", "usgs"))
    ct, cn = stats.ccc(lu, lt)["ccc"], stats.ccc(lu, ln)["ccc"]
    bt, bn = (lt - lu).mean(), (ln - lu).mean()
    return {"ccc_troute": ct, "ccc_nwm": cn, "ccc_diff": ct - cn,
            "bias_troute": bt, "bias_nwm": bn, "absbias_diff": abs(bt) - abs(bn)}


def independent_gages() -> list[str]:
    n = gage_nesting()
    return list(n[n.is_outlet | n.is_headwater].gage_id)


def mean_over_gages(allj: pd.DataFrame) -> dict:
    """boot_stats at each gage, averaged over gages (a gage with too few days
    in a bootstrap replicate is left out of that replicate's mean)."""
    per = [boot_stats(g) for _, g in allj.groupby("gage") if len(g) >= 30]
    return {k: float(np.mean([p[k] for p in per])) for k in per[0]} if per else {}


def bootstrap(frames: dict[str, pd.DataFrame], gr: pd.DataFrame, n: int) -> pd.DataFrame:
    rows = []
    blocks = {}
    for _, r in gr.iterrows():
        j = common(frames, r.gage_id)
        if len(j) < 30 or len(np.unique(stats.water_year(j.index))) < 3:
            continue
        blocks[r.gage_id] = j
        b = stats.block_bootstrap(j, boot_stats, n=n)
        est = boot_stats(j)
        for k in est:
            lo, hi = np.nanpercentile(b[k], [5, 95])
            rows.append({"gage_id": r.gage_id, "stat": k, "estimate": est[k], "ci90_lo": lo, "ci90_hi": hi,
                         "n_days": len(j), "n_wy": len(np.unique(stats.water_year(j.index)))})
    # Across gages: the MEAN of per-gage statistics over the independent gages
    # (outlets and headwaters; nested gages share water). Pooling the log flows
    # of all gages into one CCC would mostly measure that big rivers carry more
    # water than small ones, and would sit near 1 whatever the agreement.
    indep = set(independent_gages()) & set(blocks)
    if len(indep) >= 2:
        allj = pd.concat({g: blocks[g] for g in indep}, names=["gage", "time"]).reset_index("gage")
        allj["wy"] = stats.water_year(allj.index)
        b = stats.block_bootstrap(allj, mean_over_gages, n=n, block="wy")
        est = mean_over_gages(allj)
        for k in est:
            lo, hi = np.nanpercentile(b[k], [5, 95])
            rows.append({"gage_id": "ALL", "stat": k, "estimate": est[k], "ci90_lo": lo, "ci90_hi": hi,
                         "n_days": len(allj), "n_wy": allj.wy.nunique(), "n_gages": len(indep)})
    return pd.DataFrame(rows)


def tost_table(daily: dict[str, pd.DataFrame], gr: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for _, r in gr.iterrows():
        for y, x in PAIRS:
            # same rows as the other statistics for this pair, but zero-flow days count
            cols = ["troute", "nwm"] if (y, x) == ("troute", "nwm") else ["troute", "nwm", "usgs"]
            if any(r.gage_id not in daily[c] for c in cols):
                continue
            j = pd.concat({c: daily[c][r.gage_id] for c in cols}, axis=1).dropna()
            wy = stats.water_year(j.index)
            counts = pd.Series(wy).value_counts()
            full = np.isin(wy, counts[counts >= 330].index)   # water years with >= 330 shared days
            a = j[full].groupby(wy[full]).mean()
            t = stats.tost_log_ratio(a[y].values, a[x].values, margin=TOST_MARGIN[(y, x)])
            rows.append({"gage_id": r.gage_id, "station_name": r.station_name, "tested": y,
                         "reference": x, **t})
    return pd.DataFrame(rows)


def fig_ccc(boot: pd.DataFrame, gr: pd.DataFrame, out: Path) -> None:
    b = boot[boot.stat.isin(["ccc_troute", "ccc_nwm"])]
    order = [g for g in gr.gage_id if g in set(b.gage_id)] + (["ALL"] if "ALL" in set(b.gage_id) else [])
    if not order:
        return
    names = gr.set_index("gage_id").station_name.to_dict()
    names["ALL"] = "Mean, independent gages"
    fig, ax = plt.subplots(figsize=(7.5, 0.38 * len(order) + 1.4))
    for k, (stat, src, dy) in enumerate([("ccc_troute", "troute", -0.15), ("ccc_nwm", "nwm", 0.15)]):
        s = b[b.stat == stat].set_index("gage_id").reindex(order)
        y = np.arange(len(order)) + dy
        ax.hlines(y, s.ci90_lo, s.ci90_hi, color=COLOR[src], lw=2)
        ax.plot(s.estimate, y, "o", ms=8, color=COLOR[src], mec="white", mew=2,
                label=f"{LABEL[src]} vs USGS")
    ax.set_yticks(range(len(order)), [f"{g}  {str(names.get(g, ''))[:32]}" for g in order], fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("Lin's CCC on log10 daily flow (90% water-year bootstrap interval)", color=INK2, fontsize=9)
    ax.set_title("Agreement with USGS: t-route vs NWM, same days", color=INK, fontsize=11, loc="left")
    style(ax)
    ax.legend(frameon=False, fontsize=8, loc="lower left")
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)


def fig_reproduction(hourly: dict[str, pd.DataFrame], gr: pd.DataFrame, outlets: list[str], out: Path) -> None:
    rows = gr[gr.feature_id.astype(str).isin(outlets)]
    fig, axes = plt.subplots(1, len(rows), figsize=(4.2 * len(rows), 3.6), squeeze=False)
    for ax, (_, r) in zip(axes[0], rows.iterrows()):
        j = stats.pair(hourly["troute"].get(r.gage_id, pd.Series(dtype=float)),
                       hourly["nwm"].get(r.gage_id, pd.Series(dtype=float)))
        if j.empty:
            ax.set_visible(False)
            continue
        lx, ly = np.log10(j.x), np.log10(j.y)
        ba = stats.bland_altman(lx.values, ly.values)
        ax.scatter((lx + ly) / 2, ly - lx, s=3, color=COLOR["troute"], alpha=0.25, lw=0)
        for v, ls in ((ba["bias"], "-"), (ba["loa_lo"], "--"), (ba["loa_hi"], "--")):
            ax.axhline(v, color=INK, lw=1, ls=ls)
        ax.axhline(0, color=INK2, lw=0.8, ls=":")
        ax.set_title(f"{r.gage_id} {str(r.station_name)[:26]}\nbias x{ba['bias_ratio']:.3f}, "
                     f"95% of hours x{ba['loa_lo_ratio']:.2f} to x{ba['loa_hi_ratio']:.2f}",
                     fontsize=8.5, color=INK, loc="left")
        ax.set_xlabel("mean of log10 flow (m3/s)", fontsize=8, color=INK2)
        style(ax)
    axes[0][0].set_ylabel("log10(t-route / NWM)", fontsize=8, color=INK2)
    fig.suptitle("Does t-route reproduce the NWM? Hourly Bland-Altman at the outlets",
                 x=0.01, ha="left", fontsize=11, color=INK)
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)


def fig_hydrographs(hourly: dict[str, pd.DataFrame], gr: pd.DataFrame, outlets: list[str], out: Path) -> None:
    rows = gr[gr.feature_id.astype(str).isin(outlets)]
    t = hourly["troute"]
    wy = stats.water_year(t.index)
    counts = pd.Series(wy).value_counts()
    year = counts[counts > 8000].index.max() if (counts > 8000).any() else counts.idxmax()
    sel = wy == year
    fig, axes = plt.subplots(len(rows), 1, figsize=(10, 2.4 * len(rows)), sharex=True, squeeze=False)
    for ax, (_, r) in zip(axes[:, 0], rows.iterrows()):
        for src in ("usgs", "nwm", "troute"):
            s = hourly[src].get(r.gage_id)
            if s is None:
                continue
            s = s.reindex(t.index[sel])
            # NWM drawn wide underneath so it stays visible where t-route matches it
            ax.plot(s.index, s.values, lw={"usgs": 1.5, "nwm": 3.0, "troute": 1.2}[src],
                    color=COLOR[src], label=LABEL[src])
        ax.set_yscale("log")
        ax.set_title(f"{r.gage_id} {r.station_name}", fontsize=9, color=INK, loc="left")
        ax.set_ylabel("m3/s", fontsize=8, color=INK2)
        style(ax)
    axes[0, 0].legend(frameon=False, fontsize=8, ncol=3, loc="upper right")
    fig.suptitle(f"Water year {year} at the outlets (hourly)", x=0.01, ha="left", fontsize=11, color=INK)
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)


def similarity_table(daily: dict[str, pd.DataFrame], gr: pd.DataFrame, n_boot: int) -> pd.DataFrame:
    """The four-test similarity verdict (docs/06-similarity-criteria.md) for each pair and gage,
    on days where all three sources have data."""
    nest = gage_nesting().set_index("gage_id")
    rows = []
    for _, r in gr.iterrows():
        grp = group_of(nest.loc[r.gage_id])
        for y, x in PAIRS:
            j = pair_rows(daily, r.gage_id, y, x)
            row = {"gage_id": r.gage_id, "station_name": r.station_name, "tested": y, "reference": x,
                   "group": grp, "below_lake_purdy": r.gage_id in BELOW_PURDY}
            if j.empty:
                row.update({"n_days": 0, "verdict": "insufficient data"})
            else:
                row.update(criteria.evaluate(j[y], j[x], MARGINS[(y, x)], n_boot=n_boot))
            rows.append(row)
    return pd.DataFrame(rows)


def summary_md(m: dict, sh: pd.DataFrame, sd: pd.DataFrame, boot: pd.DataFrame, tost: pd.DataFrame,
               period: tuple, sim: pd.DataFrame | None = None) -> str:
    def med(df, y, x, col):
        v = df[(df.tested == y) & (df.reference == x)][col]
        return f"{v.median():.3f}" if v.notna().any() else "n/a"

    lines = [f"# Long run {m['name']}", "",
             f"Compared {period[0]:%Y-%m-%d %H:%M} to {period[1]:%Y-%m-%d %H:%M} UTC "
             f"(first {m.get('spinup_days', 0)} days dropped as spin-up).", "",
             "Median over gages (log10 flows for CCC and bias; ratio = 10^bias):", "",
             "| comparison | scale | CCC | bias ratio | KGE | n gages |", "|---|---|---|---|---|---|"]
    for df, scale in ((sh, "hourly"), (sd, "daily")):
        for y, x in PAIRS:
            d = df[(df.tested == y) & (df.reference == x) & (df.n > 0)]
            lines.append(f"| {LABEL[y]} vs {LABEL[x]} | {scale} | {med(df, y, x, 'ccc')} | "
                         f"{med(df, y, x, 'bias_ratio')} | {med(df, y, x, 'kge')} | {len(d)} |")
    a = boot[boot.gage_id == "ALL"].set_index("stat") if not boot.empty else pd.DataFrame()
    if not a.empty:
        lines += ["", f"Mean over the {int(a.n_gages.iloc[0])} independent gages (outlets and headwaters), "
                  "water-year bootstrap (daily, 90% intervals):", "",
                  f"- CCC t-route vs USGS {a.estimate.ccc_troute:.3f} "
                  f"({a.ci90_lo.ccc_troute:.3f} to {a.ci90_hi.ccc_troute:.3f}); "
                  f"NWM vs USGS {a.estimate.ccc_nwm:.3f} ({a.ci90_lo.ccc_nwm:.3f} to {a.ci90_hi.ccc_nwm:.3f})",
                  f"- difference t-route minus NWM {a.estimate.ccc_diff:+.4f} "
                  f"({a.ci90_lo.ccc_diff:+.4f} to {a.ci90_hi.ccc_diff:+.4f}); an interval that "
                  "straddles 0 means the two are equally close to USGS"]
    if not tost.empty:
        lines += ["", "Equivalence of water-year mean flows (TOST, alpha 0.05):", ""]
        for (y, x), g in tost.groupby(["tested", "reference"], sort=False):
            g = g[g.n_blocks >= 3]
            if len(g):
                lines.append(f"- {LABEL[y]} vs {LABEL[x]} within +/-{TOST_MARGIN[(y, x)]:.0%}: "
                             f"{int(g.equivalent.astype(bool).sum())} of {len(g)} gages equivalent "
                             "(gages with >= 3 complete water years)")
    if sim is not None and not sim.empty:
        lines += ["", "Similarity verdict (docs/06-similarity-criteria.md: volume, high, mid and low "
                  "flow all equivalent). Outlet and headwater gages are independent of each other; "
                  "nested gages share drainage area and are not independent evidence:", "",
                  "| comparison | outlet | headwater | nested |", "|---|---|---|---|"]
        for (y, x), g in sim.groupby(["tested", "reference"], sort=False):
            cells = []
            for grp in ("outlet", "headwater", "nested"):
                v = g[g.group == grp].verdict.value_counts()
                cells.append(", ".join(f"{n} {k}" for k, n in v.items()) or "-")
            lines.append(f"| {LABEL[y]} vs {LABEL[x]} | " + " | ".join(cells) + " |")
        a = sim[(sim.tested == "troute") & (sim.reference == "nwm") & ~sim.below_lake_purdy]
        if len(a):
            lines += ["", f"t-route vs NWM at the {len(a)} gages not below Lake Purdy: "
                      + ", ".join(f"{n} {k}" for k, n in a.verdict.value_counts().items())]
    return "\n".join(lines) + "\n"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--spinup-days", type=float, default=7)
    p.add_argument("--boot", type=int, default=1000)
    p.add_argument("--out", type=Path)
    a = p.parse_args()

    m = json.loads((a.run / "manifest.json").read_text())
    m["spinup_days"] = a.spinup_days
    out = a.out or paths.RESULTS / "longrun" / m["name"]
    out.mkdir(parents=True, exist_ok=True)

    gr = gage_reaches()
    fid = dict(zip(gr.feature_id.astype(str), gr.gage_id))
    t0 = pd.Timestamp(m["start"]) + pd.Timedelta(days=a.spinup_days)
    t1 = pd.Timestamp(m["end"])

    tr = pd.read_parquet(a.run / "troute_flow.parquet").loc[t0:t1]
    tr = tr[[c for c in tr.columns if c in fid]].rename(columns=fid)
    nwm = load_retro("streamflow", list(fid), t0, t1).rename(columns=fid)
    usgs_h = load_usgs("instantaneous", list(gr.gage_id), t0, t1)
    hourly = {"troute": tr, "nwm": nwm, "usgs": usgs_h}

    # local (UTC-6) days fully inside [t0, t1]; daily_mean's min_hours drops partial ones anyway
    d0 = (t0 - pd.Timedelta(hours=6)).ceil("D")
    d1 = (t1 - pd.Timedelta(hours=6)).floor("D") - pd.Timedelta(days=1)
    daily = {"troute": daily_mean(tr).loc[d0:d1], "nwm": daily_mean(nwm).loc[d0:d1],
             "usgs": usgs_daily(list(gr.gage_id), d0, d1, usgs_h)}

    sh = stats_table(hourly, gr, "hourly")
    sd = stats_table(daily, gr, "daily")
    boot = bootstrap(daily, gr, a.boot)
    tost = tost_table(daily, gr)
    sim = similarity_table(daily, gr, a.boot)

    sh.to_csv(out / "stats_hourly.csv", index=False, float_format="%.5g")
    sd.to_csv(out / "stats_daily.csv", index=False, float_format="%.5g")
    boot.to_csv(out / "bootstrap_daily.csv", index=False, float_format="%.5g")
    tost.to_csv(out / "tost_annual.csv", index=False, float_format="%.5g")
    sim.to_csv(out / "similarity.csv", index=False, float_format="%.5g")
    for y, x in PAIRS:
        regime_figure(sim[(sim.tested == y) & (sim.reference == x)], out / f"similarity_{y}_vs_{x}.png",
                      f"{LABEL[y]} vs {LABEL[x]}: similarity by flow regime", LABEL[x])
    fig_reproduction(hourly, gr, m["outlets"], out / "troute_vs_nwm_outlets.png")
    fig_ccc(boot, gr, out / "ccc_vs_usgs_by_gage.png")
    fig_hydrographs(hourly, gr, m["outlets"], out / "hydrographs_outlets.png")
    md = summary_md(m, sh, sd, boot, tost, (t0, t1), sim)
    (out / "summary.md").write_text(md, encoding="utf-8")
    print(md)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
