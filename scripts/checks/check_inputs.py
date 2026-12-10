"""Checks on the mask-wide NWM retrospective pull (chrtout_mask/).

1. Lateral inflow: q_lateral vs qSfcLatRunoff + qBucket, per basin, and a mass
   balance: long-term mean outlet streamflow vs summed upstream lateral inflow.
2. Streamflow: NWM retrospective vs USGS at every gaged reach in the mask.

Writes CSV tables to results/tables/ and prints a summary.

    uv run python scripts/checks/check_inputs.py
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from similarity import paths  # noqa: E402
from similarity.data import daily_mean, gage_reaches, load_usgs  # noqa: E402

CHRT = paths.chrtout_dir()
OUT = paths.RESULTS / "tables"
YEARS = range(1979, 2024)
pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 30)


def basins() -> tuple[pd.Series, dict[int, str]]:
    """feature_id -> basin outlet id, by following 'to' until it leaves the mask."""
    with xr.open_dataset(paths.ROUTELINK) as rl:
        to = pd.Series(rl["to"].values.astype(int), index=rl["link"].values.astype(int))
    inmask = set(to.index)
    outlet = {}
    for fid in to.index:
        cur = fid
        while to[cur] in inmask:
            cur = to[cur]
        outlet[fid] = cur
    outlet = pd.Series(outlet)
    names = {o: f"outlet_{o}" for o in outlet.unique()}
    return outlet, names


def read_year(var: str, year: int, columns=None) -> pd.DataFrame:
    df = pd.read_parquet(CHRT / var / f"{year}.parquet", columns=columns)
    return df.set_index("time")


def lateral_check(outlet: pd.Series) -> pd.DataFrame:
    rows = []
    out_ids = sorted(outlet.unique())
    for year in YEARS:
        sfc = read_year("qSfcLatRunoff", year)
        bkt = read_year("qBucket", year)
        ql = read_year("q_lateral", year)
        sf = read_year("streamflow", year, ["time", *[str(o) for o in out_ids]])
        comp = sfc + bkt
        for o in out_ids:
            cols = [str(f) for f in outlet.index[outlet == o]]
            c, q = comp[cols], ql[cols]
            rows.append({
                "year": year, "outlet": o, "n_reaches": len(cols), "hours": len(c),
                "sum_components_cms": c.sum(axis=1).mean(),
                "sum_q_lateral_cms": q.sum(axis=1).mean(),
                "outlet_streamflow_cms": sf[str(o)].mean(),
                "frac_qlat_zero": float((q.values == 0).mean()),
                "frac_qlat_zero_comp_pos": float(((q.values == 0) & (c.values > 0)).mean()),
                "max_abs_diff": float(np.abs(c.values - q.values).max()),
            })
        print(f"  lateral {year}", flush=True)
    return pd.DataFrame(rows)


def skill(sim: pd.Series, obs: pd.Series) -> dict:
    j = pd.concat([sim.rename("sim"), obs.rename("obs")], axis=1, sort=True).dropna()
    if len(j) < 10:
        return {"n": len(j)}
    s, o = j.sim, j.obs
    r = s.corr(o)
    alpha, beta = s.std() / o.std(), s.mean() / o.mean()
    return {
        "n": len(j), "start": j.index.min(), "end": j.index.max(),
        "obs_mean": o.mean(), "sim_mean": s.mean(), "bias_pct": 100 * (beta - 1),
        "r": r, "nse": 1 - ((s - o) ** 2).sum() / ((o - o.mean()) ** 2).sum(),
        "kge": 1 - np.sqrt((r - 1) ** 2 + (alpha - 1) ** 2 + (beta - 1) ** 2),
        "obs_max": o.max(), "sim_max": s.max(),
    }


def streamflow_check() -> pd.DataFrame:
    # same loaders and conventions as every analysis: approved USGS values,
    # hourly = mean of 15-min values within 30 min of the hour, UTC-6 days
    gaged = gage_reaches()
    cols = ["time", *[str(f) for f in gaged.feature_id]]
    sim = pd.concat(read_year("streamflow", y, cols) for y in YEARS)
    sim_daily = daily_mean(sim)
    dv_all = load_usgs("daily", list(gaged.gage_id))
    iv_all = load_usgs("instantaneous", list(gaged.gage_id))
    rows = []
    for g in gaged.itertuples():
        hourly_sim = sim[str(g.feature_id)]
        daily_sim = sim_daily[str(g.feature_id)]
        dv = dv_all[g.gage_id] if g.gage_id in dv_all else pd.Series(dtype=float)
        iv = iv_all[g.gage_id] if g.gage_id in iv_all else pd.Series(dtype=float)
        for scale, s, o in (("daily", daily_sim, dv), ("hourly", hourly_sim, iv)):
            rows.append({"gage_id": g.gage_id, "station": g.station_name, "basin": g.site,
                         "feature_id": g.feature_id, "scale": scale, **skill(s, o)})
    return pd.DataFrame(rows)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    outlet, _ = basins()
    print("basins (outlet -> reaches):", outlet.value_counts().to_dict())

    lat = lateral_check(outlet)
    lat.to_csv(OUT / "lateral_by_year.csv", index=False)
    s = lat.groupby("outlet").apply(lambda d: pd.Series({
        "reaches": d.n_reaches.iloc[0],
        "mean_outlet_Q": np.average(d.outlet_streamflow_cms, weights=d.hours),
        "mean_sum_components": np.average(d.sum_components_cms, weights=d.hours),
        "mean_sum_q_lateral": np.average(d.sum_q_lateral_cms, weights=d.hours),
        "frac_qlat_zero": np.average(d.frac_qlat_zero, weights=d.hours),
        "frac_qlat_zero_but_comp_pos": np.average(d.frac_qlat_zero_comp_pos, weights=d.hours),
        "max_abs_diff": d.max_abs_diff.max(),
    }), include_groups=False)
    s["components_vs_Q_pct"] = 100 * (s.mean_sum_components / s.mean_outlet_Q - 1)
    s["q_lateral_vs_Q_pct"] = 100 * (s.mean_sum_q_lateral / s.mean_outlet_Q - 1)
    s.to_csv(OUT / "lateral_summary.csv")
    print("\n=== Lateral inflow vs outlet streamflow, 1979-02 to 2023-02 (m3/s) ===")
    print(s.round(3))

    sk = streamflow_check()
    sk.to_csv(OUT / "streamflow_vs_usgs.csv", index=False)
    print("\n=== NWM v3.0 retrospective streamflow vs USGS ===")
    print(sk[["gage_id", "station", "scale", "n", "obs_mean", "sim_mean", "bias_pct",
              "r", "nse", "kge"]].round(2).to_string(index=False))


if __name__ == "__main__":
    main()
