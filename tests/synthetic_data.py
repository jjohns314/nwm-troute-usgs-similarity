"""A small synthetic data folder in the same layout as the real one, so the
long-run tests run on a fresh clone (and in CI) without the 5 GB download.

Layout written under `root` (the SIMILARITY_DATA layout, see src/similarity/paths.py):

  chrtout_mask/{qSfcLatRunoff,qBucket,streamflow,velocity}/2013.parquet
      every mask reach, 2013-09-30 00:00 to 2013-10-06 00:00 UTC (for prepare/check)
  chrtout_mask/streamflow/{2014..2017}.parquet
      gage reaches and outlets only, 2014-10-01 to 2017-10-02 (for the stand-in run)
  usgs_gages_discharge.parquet
      hourly "instantaneous" values at all 19 gages and daily means at 18
      (02423110 has none, like the real record), 2014-10-01 to 2017-10-01,
      equal to the synthetic NWM flow x lognormal noise; some values
      provisional or estimated so the quality filter has something to do.

Values are made up: they test plumbing and formats, not hydrology.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

REPO = Path(__file__).resolve().parents[1]
ROUTELINK = REPO / "domain" / "RouteLink_AL_test.nc"
VARS = ("qSfcLatRunoff", "qBucket", "streamflow", "velocity")


def _flows(n_hours: int, n_cols: int, rng, scale: np.ndarray) -> np.ndarray:
    """Positive, autocorrelated, seasonal flows, one column per reach."""
    t = np.arange(n_hours)[:, None]
    # mean-reverting (AR(1), ~4-day memory) log anomalies, so every year has floods and droughts
    from scipy.signal import lfilter
    phi = np.exp(-1 / 96)
    noise = rng.normal(0, 0.6 * np.sqrt(1 - phi**2), (n_hours, n_cols))
    anom = lfilter([1.0], [1.0, -phi], noise, axis=0)
    season = 0.6 * np.sin(2 * np.pi * t / 8766.0)
    return (scale[None, :] * np.exp(season + anom)).astype(np.float32)


def build(root: Path, seed: int = 0) -> Path:
    root = Path(root)
    rng = np.random.default_rng(seed)
    with xr.open_dataset(ROUTELINK) as rl:
        link = rl["link"].values.astype(np.int64)
        to = rl["to"].values.astype(np.int64)
        gages = pd.Series(rl["gages"].values).str.decode("ascii").str.strip().to_numpy()
    ids = [str(i) for i in link]
    chrt = root / "chrtout_mask"

    # 1. a few days of every variable for every reach (prepare_longrun / check_run_folder)
    t = pd.date_range("2013-09-30T00:00Z", "2013-10-06T00:00Z", freq="h")
    scale = rng.uniform(0.05, 50, len(ids))
    q = _flows(len(t), len(ids), rng, scale)
    sfc = (0.01 * q * rng.uniform(0.2, 1, len(ids))).astype(np.float32)
    values = {"streamflow": q, "velocity": np.full_like(q, 0.4), "qSfcLatRunoff": sfc,
              "qBucket": (0.5 * sfc).astype(np.float32)}
    for var in VARS:
        (chrt / var).mkdir(parents=True, exist_ok=True)
        df = pd.DataFrame(values[var], columns=ids)
        df.insert(0, "time", t)
        df.to_parquet(chrt / var / "2013.parquet", index=False)

    # 2. three water years of streamflow at the gage reaches and outlets (stand-in run, compare)
    gage_idx = np.flatnonzero(gages != "")
    outlet_idx = np.flatnonzero(~np.isin(to, link))
    keep = np.unique(np.concatenate([gage_idx, outlet_idx]))
    t = pd.date_range("2014-10-01T00:00Z", "2017-10-02T00:00Z", freq="h")
    q = pd.DataFrame(_flows(len(t), len(keep), rng, rng.uniform(0.5, 100, len(keep))),
                     index=t, columns=[ids[i] for i in keep])
    for year in range(2014, 2018):
        part = q[q.index.year == year].reset_index(names="time")
        part.to_parquet(chrt / "streamflow" / f"{year}.parquet", index=False)

    # 3. USGS: model flow x noise, in the real file's long layout
    rows = []
    obs_t = t[(t >= "2014-10-01T00:00Z") & (t <= "2017-10-01T00:00Z")]
    for i in gage_idx:
        g, fid = gages[i], int(link[i])
        sim = q[str(fid)].loc[obs_t]
        hourly = sim * np.exp(rng.normal(0, 0.15, len(sim)))
        daily = (hourly.tz_convert("Etc/GMT+6").tz_localize(None).resample("D").mean()
                 .tz_localize("UTC").iloc[1:-1])
        recs = [("instantaneous", hourly)] + ([] if g == "02423110" else [("daily", daily)])
        for record, s in recs:
            status = np.where(rng.random(len(s)) < 0.03, "Provisional", "Approved")
            qual = np.where(rng.random(len(s)) < 0.02, "ESTIMATED", None)
            rows.append(pd.DataFrame({
                "time": s.index, "record": record, "site": "synthetic", "gage_id": g,
                "station_name": f"SYNTHETIC GAGE {g}", "feature_id": fid,
                "discharge_cfs": s.to_numpy() / 0.028316846592, "discharge_cms": s.to_numpy(),
                "approval_status": status, "qualifier": pd.array(qual, dtype="str")}))
    u = pd.concat(rows, ignore_index=True)
    for c in ("record", "site", "gage_id", "station_name", "approval_status"):
        u[c] = u[c].astype("category")
    u.to_parquet(root / "usgs_gages_discharge.parquet", index=False)
    return root


if __name__ == "__main__":
    import sys
    print(build(Path(sys.argv[1] if len(sys.argv) > 1 else "synthetic_data")))
