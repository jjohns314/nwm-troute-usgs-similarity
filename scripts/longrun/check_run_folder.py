"""Check a run folder before handing it to t-route.

Re-implements the parts of t-route (NHDNetwork, V4 config) that read our
files, and checks them against the retrospective tables:

  1. the forcing file list t-route will ask for (t0 + n hours, n < nts/12) exists
  2. qts_subdivisions deduced from the first two files is 12
  3. qlat read t-route's way (qBucket + qSfcLatRunoff, fill -> 0) equals the
     retrospective sum valid one hour after the file's name
  4. the restart, reordered through the crosswalk, has one row per mask reach
     with flows equal to the retrospective streamflow at t0
  5. the mask and RouteLink agree and the network has the expected outlets

    uv run python scripts/longrun/check_run_folder.py runs/smoke_test
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import netCDF4
import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from similarity import paths  # noqa: E402


def ok(msg: str) -> None:
    print(f"  ok   {msg}")


def fail(msg: str) -> None:
    print(f"  FAIL {msg}")
    raise SystemExit(1)


def main(run: Path) -> None:
    m = json.loads((run / "manifest.json").read_text())
    print(f"checking {run} ({m['hours']} h from {m['start']})")

    # 5. network
    with xr.open_dataset(run / "domain" / "RouteLink_AL_test.nc") as rl:
        link = rl["link"].values.astype(np.int64)
        to = rl["to"].values.astype(np.int64)
    mask = pd.read_csv(run / "domain" / "specific_AL_sites.txt", header=None).iloc[:, 0]
    mask = set(mask.dropna().astype(np.int64))
    if mask != set(link):
        fail(f"mask ({len(mask)}) and RouteLink ({len(link)}) reach sets differ")
    outlets = sorted(str(i) for i in link[~np.isin(to, link)])
    if outlets != sorted(m["outlets"]):
        fail(f"outlets {outlets} != manifest {m['outlets']}")
    ok(f"{len(link)} reaches, outlets {', '.join(outlets)}")

    # t0 the way t-route gets it: Restart_Time attribute of the restart file
    with netCDF4.Dataset(run / "restart" / "troute_restart.nc") as nc:
        t0 = datetime.strptime(nc.getncattr("Restart_Time"), "%Y-%m-%d_%H:%M:%S")
    nts = m["nts"]

    # 1-2. forcing file list (AbstractNetwork.build_forcing_sets)
    folder = run / "channel_forcing"
    files = sorted(folder.glob("*.CHRTOUT_DOMAIN1"))
    t1, t2 = (datetime.strptime(netCDF4.Dataset(f).getncattr("model_output_valid_time"),
                                "%Y-%m-%d_%H:%M:%S") for f in files[:2])
    qts = (t2 - t1).seconds / 300
    if qts != 12:
        fail(f"qts_subdivisions would be {qts}, expected 12")
    ok("forcing interval 1 h -> qts_subdivisions 12")
    nfiles = int(np.ceil(nts / qts))
    wanted = [(t0 + timedelta(hours=n)).strftime("%Y%m%d%H%M") + ".CHRTOUT_DOMAIN1" for n in range(nfiles)]
    missing = [f for f in wanted if not (folder / f).is_file()]
    if missing:
        fail(f"{len(missing)} forcing files missing, first {missing[0]}")
    ok(f"all {nfiles} forcing files t-route will request exist ({wanted[0]} .. {wanted[-1]})")

    # 3. qlat values (nhd_io.get_ql_from_chrtout) vs retrospective, at a few files
    ids = [str(i) for i in link]
    picks = sorted({0, 1, nfiles // 2, nfiles - 1})
    worst = 0.0
    for k in picks:
        f = folder / wanted[k]
        with netCDF4.Dataset(f) as ds:
            q = (ds.variables["qBucket"][:].filled(fill_value=0.0)
                 + ds.variables["qSfcLatRunoff"][:].filled(fill_value=0.0))
            idx = ds.variables["feature_id"][:].filled()
            valid = pd.Timestamp(ds.getncattr("model_output_valid_time").replace("_", " "), tz="UTC")
        name_time = pd.Timestamp(wanted[k][:12], tz="UTC")
        if valid - name_time != pd.Timedelta(hours=1):
            fail(f"{f.name}: valid time {valid} is not file time + 1 h")
        if set(idx) != set(link):
            fail(f"{f.name}: feature_id set differs from the mask")
        ref = []
        for var in ("qSfcLatRunoff", "qBucket"):
            t = pd.read_parquet(paths.chrtout_dir() / var / f"{valid.year}.parquet",
                                columns=["time", *ids]).set_index("time")
            ref.append(t.loc[valid].reindex([str(i) for i in idx]).fillna(0).to_numpy(float))
        diff = np.abs(q - (ref[0] + ref[1])).max()
        worst = max(worst, diff)
    if worst > 1e-5:
        fail(f"qlat differs from retrospective by up to {worst:g} m3/s")
    ok(f"qlat = qSfcLatRunoff + qBucket at valid time = file time + 1 h (max diff {worst:.1e}), "
       f"checked {len(picks)} files")

    # 4. restart (nhd_io.get_channel_restart_from_wrf_hydro)
    with xr.open_dataset(run / "restart" / "crosswalk.nc") as xds:
        xdf = xds["link"].to_dataframe().reset_index()[["link"]]
    with xr.open_dataset(run / "restart" / "troute_restart.nc") as qds:
        qdf2 = qds[["qlink1", "qlink2", "hlink"]].to_dataframe().reset_index()[["qlink1", "qlink2", "hlink"]]
    qdf2.columns = ["qu0", "qd0", "h0"]
    qdf2["link"] = xdf["link"]
    q0 = qdf2.set_index("link")
    if q0.index.has_duplicates or set(q0.index) != set(link):
        fail("restart index is not exactly the mask reaches")
    t0s = pd.Timestamp(t0, tz="UTC")
    ref = pd.read_parquet(paths.chrtout_dir() / "streamflow" / f"{t0s.year}.parquet",
                          columns=["time", *ids]).set_index("time").loc[t0s]
    ref.index = ref.index.astype(np.int64)
    d = np.abs(q0["qu0"] - ref.reindex(q0.index).fillna(0)).max()
    if d > 1e-3:
        fail(f"restart qlink1 differs from retrospective streamflow by up to {d:g}")
    if (q0[["qu0", "qd0", "h0"]] < 0).any().any() or q0.isna().any().any():
        fail("restart has negative or missing values")
    ok(f"restart: {len(q0)} reaches, flows match retrospective at {t0:%Y-%m-%d %H:%M} "
       f"(max diff {d:.1e}), depth median {q0.h0[q0.qu0 > 0].median():.3f} m, "
       f"max {q0.h0.max():.2f} m")

    # outlet depths should be plausible
    for o in outlets:
        r = q0.loc[int(o)]
        print(f"       outlet {o}: Q {r.qu0:8.2f} m3/s, depth {r.h0:5.2f} m")
    print("all checks passed")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
