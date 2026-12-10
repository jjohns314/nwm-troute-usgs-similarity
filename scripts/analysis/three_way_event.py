"""USGS vs NWM short range vs t-route for the 2026-04-30 00Z cycle.

t-route was forced with the NWM short-range lateral inflows of this cycle, so
the NWM short-range streamflow is the natural middle reference: where t-route
and NWM agree but both miss USGS, the difference comes from the NWM forcing;
where t-route departs from NWM, it comes from the t-route setup.

    uv run python scripts/analysis/three_way_event.py

Inputs: <data>/nwm_operational/nwm_short_range_20260430_t00z_gages.parquet
(scripts/fetch/fetch_nwm_short_range.py), the t-route output and USGS file.
Writes results/tables/three_way_20260430.csv and
results/figures/three_way_20260430.png.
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

T0 = pd.Timestamp("2026-04-30T00:00Z")
INK, INK2, MUTED, GRID = "#191919", "#666666", "#8d8c87", "#e6e6e6"
COLOR = {"troute": "#257de0", "nwm": "#f47230", "usgs": "#00b894"}   # same as the long-run figures
PANELS = [
    ("02424000", "Cahaba R. at Centreville", "t-route starts far from NWM"),
    ("02423647", "Cahaba R. nr West Blocton", "t-route starts far from NWM"),
    ("02423160", "Cahaba R. nr Whites Chapel", "late peak comes from NWM forcing"),
    ("02423571", "Shades Cr. at Elder St", "late peak comes from NWM forcing"),
    ("02422500", "Mulberry Cr. at Jones", "high bias comes from NWM"),
    ("02408150", "Walnut Cr. above Clanton", "high bias comes from NWM"),
]


def build() -> tuple[pd.DataFrame, dict]:
    nwm = pd.read_parquet(paths.event_input("nwm_operational/nwm_short_range_20260430_t00z_gages.parquet"))
    with xr.open_dataset(paths.event_input("t_route/troute_output_202604300000.nc")) as ds:
        fl = ds.flow.load()
    times = pd.DatetimeIndex(fl.time.values).tz_localize("UTC")
    # 2026 data are all still provisional: keep provisional values, drop flagged ones
    u = filter_quality(pd.read_parquet(paths.usgs_file(), filters=[("record", "==", "instantaneous")],
                                       columns=["time", "gage_id", "discharge_cms", "approval_status",
                                                "qualifier"]), "unflagged")
    u["gage_id"] = u.gage_id.astype(str)
    alltimes = pd.DatetimeIndex([T0]).append(times)
    rows, series = [], {}
    for g, d in nwm.groupby("gage_id"):
        fid = int(d.feature_id.iloc[0])
        n = d.set_index("valid_time").streamflow.sort_index()
        tr = pd.Series(fl.sel(feature_id=fid).values.astype(float), index=times)
        iv = (u[u.gage_id == g].set_index("time").discharge_cms.sort_index()
              ["2026-04-29T22:00Z":"2026-04-30T20:00Z"])
        us = (iv.reindex(iv.index.union(alltimes)).interpolate("time", limit=4).reindex(alltimes)
              if len(iv) else pd.Series(np.nan, index=alltimes))
        n18 = n.reindex(times)

        def lr(a, b):
            return np.log10(a / b)

        shift = {k: np.sqrt(np.nanmean(lr(tr.values[max(0, k):18 + min(0, k)],
                                          n18.values[max(0, -k):18 - max(0, k)]) ** 2)) for k in (-1, 0, 1)}
        rows.append({
            "gage_id": g, "usgs_t0": us.iloc[0], "nwm_t0": n.iloc[0],
            "troute_h1": tr.iloc[0], "nwm_h1": n18.iloc[0], "usgs_h1": us.iloc[1],
            "troute_over_nwm_median": np.median(tr / n18), "troute_vs_nwm_max_pct": 100 * np.max(np.abs(tr / n18 - 1)),
            "nwm_over_usgs_median": np.median(n18 / us.iloc[1:]), "troute_over_usgs_median": np.median(tr / us.iloc[1:]),
            "nwm_hours_within_25pct": int((n18 / us.iloc[1:]).between(0.8, 1.25).sum()),
            "troute_hours_within_25pct": int((tr / us.iloc[1:]).between(0.8, 1.25).sum()),
            "best_troute_shift_h": min(shift, key=shift.get),
            "peak_hour_usgs": int(np.nanargmax(us.iloc[1:].values)) + 1 if us.notna().any() else -1,
            "peak_hour_nwm": int(np.argmax(n18.values)) + 1, "peak_hour_troute": int(np.argmax(tr.values)) + 1})
        series[g] = (n, tr, us)
    return pd.DataFrame(rows).sort_values("usgs_h1", ascending=False), series


def figure(series: dict, out: Path) -> None:
    fig, axes = plt.subplots(3, 2, figsize=(11, 10))
    for ax, (gid, name, note) in zip(axes.flat, PANELS):
        n, tr, us = series[gid]

        def h(idx):
            return (idx - T0).total_seconds() / 3600

        ax.grid(axis="y", color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            ax.spines[s].set_color(MUTED)
        ax.tick_params(colors=INK2, labelsize=8)
        ax.plot(h(us.index), us.values, color=COLOR["usgs"], lw=2, label="USGS")
        ax.plot(h(n.index[1:]), n.values[1:], color=COLOR["nwm"], lw=2, marker="o", ms=4, mec="white", mew=1,
                label="NWM short range f001–f018")
        ax.plot([0], [n.values[0]], marker="D", ms=8, color=COLOR["nwm"], mec="white", mew=1.5, ls="none",
                label="NWM analysis t0 (assimilates gage)")
        ax.plot(h(tr.index), tr.values, color=COLOR["troute"], lw=2, ls=(0, (5, 3)), marker="o", ms=4,
                mec="white", mew=1, label="t-route")
        ax.set_xlim(-0.5, 18.5)
        ax.set_xticks(range(0, 19, 3), [f"h{t:02d}" for t in range(0, 19, 3)])
        ax.set_ylabel("flow (m³/s)", fontsize=9, color=INK2)
        ax.set_title(f"{name} ({gid})\n{note}", fontsize=10, color=INK, loc="left")
    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=4, frameon=False, fontsize=9, labelcolor=INK,
               bbox_to_anchor=(0.5, 0.955))
    fig.suptitle("USGS vs NWM short range vs t-route — cycle 2026-04-30 00Z", fontsize=12, color=INK,
                 x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(out, dpi=130)
    plt.close(fig)


def main() -> None:
    tab, series = build()
    dest = paths.RESULTS / "tables" / "three_way_20260430.csv"
    tab.to_csv(dest, index=False, float_format="%.4g")
    figure(series, paths.RESULTS / "figures" / "three_way_20260430.png")
    pd.set_option("display.width", 250)
    print(tab.round(2).to_string(index=False))
    print(f"wrote {dest}")


if __name__ == "__main__":
    main()
