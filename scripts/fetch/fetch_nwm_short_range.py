"""Download one NWM operational cycle at the gage reaches: short_range
channel_rt f001-f018 plus the analysis_assim tm00 analysis at the cycle time.

The full CONUS files (~15 MB each) go to a download folder; only the 19 gage
reaches of the Alabama RouteLink are kept, in a long-format Parquet:
reference_time, valid_time, lead_h, product, feature_id, gage_id, streamflow.

    uv run python scripts/fetch/fetch_nwm_short_range.py [YYYYMMDD] [HH]
    (default 20260430 00, the cycle the 2026-04-30 t-route run was forced with)

Note: NODD keeps only recent days of operational output on
noaa-nwm-pds; older cycles have to come from the Google Cloud archive.
"""

import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from similarity import paths  # noqa: E402

DAY = sys.argv[1] if len(sys.argv) > 1 else "20260430"
CYC = sys.argv[2] if len(sys.argv) > 2 else "00"
DL = paths.data_dir() / "nwm_operational" / f"raw_{DAY}_t{CYC}z"
RL = paths.ROUTELINK
OUT = paths.data_dir() / "nwm_operational" / f"nwm_short_range_{DAY}_t{CYC}z_gages.parquet"
BASE = "https://noaa-nwm-pds.s3.amazonaws.com"


def files():
    yield 0, "analysis_assim", f"nwm.{DAY}/analysis_assim/nwm.t{CYC}z.analysis_assim.channel_rt.tm00.conus.nc"
    for h in range(1, 19):
        yield h, "short_range", f"nwm.{DAY}/short_range/nwm.t{CYC}z.short_range.channel_rt.f{h:03d}.conus.nc"


def main():
    with xr.open_dataset(RL) as rl:
        g = np.char.strip(rl.gages.values.astype(str))
        reaches = pd.Series(g[g != ""], index=rl.link.values[g != ""].astype(int))
    DL.mkdir(parents=True, exist_ok=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for lead, product, key in files():
        local = DL / Path(key).name
        if not local.exists():
            req = urllib.request.Request(f"{BASE}/{key}", headers={"User-Agent": "nwm-troute-usgs-similarity"})
            with urllib.request.urlopen(req, timeout=300) as r, open(local.with_suffix(".part"), "wb") as f:
                f.write(r.read())
            local.with_suffix(".part").replace(local)
        with xr.open_dataset(local, engine="netcdf4") as ds:
            valid = pd.to_datetime(ds.attrs["model_output_valid_time"].replace("_", " "), utc=True)
            ref = pd.to_datetime(ds.attrs["model_initialization_time"].replace("_", " "), utc=True)
            q = ds["streamflow"].sel(feature_id=reaches.index.values).load()
        for fid, v in zip(q.feature_id.values, q.values):
            rows.append({"reference_time": ref, "valid_time": valid, "lead_h": lead, "product": product,
                         "feature_id": int(fid), "gage_id": reaches[int(fid)], "streamflow": float(v)})
        print(f"{product} lead {lead:2d} valid {valid}", flush=True)
    df = pd.DataFrame(rows)
    df.to_parquet(OUT, index=False)
    print(f"wrote {OUT}: {len(df)} rows")


if __name__ == "__main__":
    main()
