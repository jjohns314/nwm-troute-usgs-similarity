"""Make a stand-in t-route run (manifest + output files) from the retrospective.

The output files copy the layout t-route's write_flowveldepth_netcdf uses
(dims feature_id x time, `time` in seconds since the loop start, valid times
at the end of each hour), with flow = NWM retrospective x a small random
factor and a one-hour lag. Used to test collect_outputs.py and
compare_longrun.py where t-route itself cannot run.

    uv run python tests/fake_troute_run.py --start 2014-10-01 --end 2017-10-01
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import netCDF4
import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from similarity import paths  # noqa: E402
from similarity.data import load_retro  # noqa: E402


def make(start: str, end: str, name: str = "fake_troute", loop_hours: int = 168, seed: int = 1,
         runs_dir: Path | None = None, gage_reaches_only: bool = False) -> Path:
    """gage_reaches_only writes only the gage reaches and outlets (enough for
    collect_outputs.py, which keeps only those by default)."""
    start_t, end_t = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC")
    run = Path(runs_dir or paths.RUNS) / name
    out = run / "outputs" / "troute"
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*.nc"):
        f.unlink()
    with xr.open_dataset(paths.ROUTELINK) as rl:
        link = rl["link"].values.astype(np.int64)
        to = rl["to"].values.astype(np.int64)
    outlets = [str(i) for i in link[~np.isin(to, link)]]
    if gage_reaches_only:
        with xr.open_dataset(paths.ROUTELINK) as rl:
            g = pd.Series(rl["gages"].values).str.decode("ascii").str.strip().to_numpy()
        link = link[(g != "") | ~np.isin(to, link)]
    ids = [str(i) for i in link]
    q = load_retro("streamflow", ids, start_t, end_t + pd.Timedelta(hours=1)).fillna(0)
    q = q.shift(1).bfill()                                # t-route one hour late
    rng = np.random.default_rng(seed)
    q = q * np.exp(rng.normal(0, 0.03, size=q.shape))      # +/-3% noise
    hours = int((end_t - start_t) / pd.Timedelta(hours=1))
    for k0 in range(0, hours, loop_hours):
        t_loop = start_t + pd.Timedelta(hours=k0)
        n = min(loop_hours, hours - k0)
        block = q.loc[t_loop + pd.Timedelta(hours=1): t_loop + pd.Timedelta(hours=n)]
        fname = out / f"troute_output_{t_loop:%Y%m%d%H%M}.nc"
        with netCDF4.Dataset(fname, "w") as nc:
            nc.createDimension("feature_id", len(link))
            nc.createDimension("time", len(block))
            tv = nc.createVariable("time", "i4", ("time",))
            tv.units = f"seconds since {t_loop:%Y-%m-%d %H:%M:%S}"
            tv[:] = np.arange(1, len(block) + 1) * 3600
            fv = nc.createVariable("feature_id", "i8", ("feature_id",))
            fv[:] = link
            v = nc.createVariable("flow", "f4", ("feature_id", "time"), zlib=True, complevel=4)
            v[:] = block.to_numpy(np.float32).T
            nc.TITLE = "FAKE OUTPUT FOR TESTS (not from t-route)"
            nc.file_reference_time = t_loop.strftime("%Y-%m-%d_%H:%M:%S")
    manifest = {"name": name, "start": str(start_t), "end": str(end_t), "hours": hours,
                "nts": hours * 12, "loop_hours": loop_hours, "reaches": len(link),
                "outlets": outlets, "fake": True}
    (run / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return run


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--start", default="2014-10-01")
    p.add_argument("--end", default="2017-10-01")
    p.add_argument("--name", default="fake_troute")
    a = p.parse_args()
    print(make(a.start, a.end, a.name))
