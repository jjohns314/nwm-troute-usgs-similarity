"""Pull every NWM v3.0 retrospective CHRTOUT variable for all reaches in the
Alabama mask (domain/specific_AL_sites.txt, 2029 reaches).

Output: <data>/chrtout_mask/<variable>/<year>.parquet (data = $SIMILARITY_DATA,
default ./data), one wide table per
variable-year: a `time` column (UTC, hourly, valid time) plus one float32
column per feature_id (column name = feature_id as text).

Variables are fetched one at a time across all years, in the order below, so
the ones T-Route needs finish first. Re-running skips files already on disk.

    uv run python scripts/fetch/fetch_mask_chrtout.py
    uv run python scripts/fetch/fetch_mask_chrtout.py --vars streamflow --years 2020

Needs the streamflow_getter package (installed with this repo) for S3 access
to the NWM v3.0 retrospective zarr store. The full pull is ~5 GB.
"""

import argparse
import sys
import time
from pathlib import Path

import dask
import numpy as np
import pandas as pd

from streamflow_getter import nwm

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from similarity import paths  # noqa: E402

VARIABLES = [
    "qSfcLatRunoff",   # T-Route qlat = qSfcLatRunoff + qBucket (CHRTOUT forcing)
    "qBucket",
    "streamflow",      # warm start (qlink) + validation
    "velocity",        # warm start (depth from Q/V + channel geometry)
    "q_lateral",       # stored at 0.1 m3/s resolution; kept for comparison
    "qBtmVertRunoff",  # soil-to-bucket drainage (m3); not read by T-Route, largest download
]
FIRST_YEAR, LAST_YEAR = 1979, 2023  # v3.0 store: 1979-02-01 01:00 to 2023-02-01 00:00

MASK = paths.MASK
OUT = paths.chrtout_dir()


def read_mask(path: Path) -> list[int]:
    with open(path) as f:
        return sorted({int(line.strip(", \n")) for line in f if line.strip(", \n")})


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--vars", nargs="+", default=VARIABLES, choices=VARIABLES)
    p.add_argument("--years", nargs="+", type=int,
                   default=list(range(FIRST_YEAR, LAST_YEAR + 1)))
    args = p.parse_args()

    dask.config.set(scheduler="threads", num_workers=16)
    mask = read_mask(MASK)
    ds = nwm.open_chrtout("3.0")
    fid = ds.feature_id.values
    pos = np.flatnonzero(np.isin(fid, mask))  # sorted positions -> chunk-friendly reads
    missing = set(mask) - set(fid[pos].tolist())
    if missing:
        raise SystemExit(f"{len(missing)} mask ids not in the store: {sorted(missing)[:10]}")
    ids = fid[pos]
    print(f"{len(ids)} reaches, vars={args.vars}, years={args.years[0]}-{args.years[-1]}", flush=True)

    for var in args.vars:
        for year in args.years:
            out = OUT / var / f"{year}.parquet"
            if out.exists():
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            t0 = time.time()
            for attempt in range(4):
                try:
                    da = ds[var].isel(feature_id=pos).sel(
                        time=slice(f"{year}-01-01", f"{year}-12-31T23:00"))
                    vals = da.values.astype("float32")
                    times = pd.DatetimeIndex(da.time.values).tz_localize("UTC")
                    break
                except Exception as e:  # S3 hiccups
                    print(f"{var} {year}: attempt {attempt + 1} failed: {e}", flush=True)
                    time.sleep(20 * (attempt + 1))
            else:
                raise SystemExit(f"giving up on {var} {year}; re-run to resume")
            df = pd.DataFrame(vals, columns=[str(i) for i in ids])
            df.insert(0, "time", times)
            tmp = out.with_suffix(".tmp")
            df.to_parquet(tmp, index=False)
            tmp.replace(out)
            print(f"{var} {year}: {vals.shape[0]} h x {vals.shape[1]} reaches, "
                  f"{out.stat().st_size / 1e6:.1f} MB, {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
