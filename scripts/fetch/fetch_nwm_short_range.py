"""Download one NWM operational cycle at the gage reaches: short_range
channel_rt f001-f018 plus the analysis_assim tm00 analysis at the cycle time.

The full CONUS files (~15 MB each) go to a download folder; only the 19 gage
reaches of the Alabama RouteLink are kept, in a long-format Parquet:
reference_time, valid_time, lead_h, product, feature_id, gage_id, streamflow.

    uv run python scripts/fetch/fetch_nwm_short_range.py [YYYYMMDD] [HH]
    (default 20260430 00, the cycle the 2026-04-30 t-route run was forced with)

Sources, tried in order: NODD on AWS (noaa-nwm-pds, recent days only), then
the NODD archive on Google Cloud (national-water-model, which keeps older
cycles). The gage-level result for 2026-04-30 00Z is committed in
data_small/, so this download is only needed for other cycles.
"""

import sys
import time
import urllib.error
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
SOURCES = ("https://noaa-nwm-pds.s3.amazonaws.com",
           "https://storage.googleapis.com/national-water-model")
HEADERS = {"User-Agent": "nwm-troute-usgs-similarity"}


def download(key: str, local: Path) -> None:
    """Fetch key from the first source that has it, retrying transient errors."""
    tried = []
    for base in SOURCES:
        for attempt in range(5):
            try:
                req = urllib.request.Request(f"{base}/{key}", headers=HEADERS)
                with urllib.request.urlopen(req, timeout=300) as r, open(local.with_suffix(".part"), "wb") as f:
                    f.write(r.read())
                local.with_suffix(".part").replace(local)
                return
            except urllib.error.HTTPError as e:
                if e.code in (403, 404):          # not at this source: try the next one
                    tried.append(f"{base} ({e.code})")
                    break
                wait = 30 * (attempt + 1)
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
                wait = 30 * (attempt + 1)
            print(f"  retrying {Path(key).name} in {wait}s", flush=True)
            time.sleep(wait)
    raise SystemExit(f"{key} not found at: {', '.join(tried) or 'any source'}")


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
            download(key, local)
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
