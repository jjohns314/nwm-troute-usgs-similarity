"""Prepare a long continuous t-route run over the Alabama mask, forced by the
NWM v3.0 retrospective.

Builds a self-contained run folder:

    runs/<name>/
        channel_forcing/YYYYMMDDHHMM.CHRTOUT_DOMAIN1   one file per hour
        restart/troute_restart.nc, restart/crosswalk.nc   warm start at --start
        domain/RouteLink_AL_test.nc, domain/specific_AL_sites.txt
        outputs/troute/                                 t-route writes here
        troute.yaml                                     filled-in config
        manifest.json                                   what was built, checks

Forcing. Lateral inflow is qSfcLatRunoff + qBucket from the retrospective
(the sum t-route itself uses for WRF-Hydro CHRTOUT files). The stored
`q_lateral` is rounded to 0.1 m3/s and loses 15-31% of the volume in these
basins (results/tables/lateral_summary.csv), so it is not used; the files
carry the unrounded sum as `q_lateral` too, for readers that only look there.

Timing. t-route applies the forcing file named for hour t over [t, t+1h).
A retrospective value valid at hour v is the average over the hour ending at
v, so it goes in the file named v - 1h. `model_output_valid_time` keeps the
true valid time (the same convention as the operational runs).

Warm start. Restart flows are the retrospective streamflow at --start
(qlink1 = qlink2 = the reach's own outflow, the convention t-route uses
between its own loops). Depth comes from area = Q / V and the RouteLink
trapezoid, with the compound floodplain (TopWdthCC) above bankfull.

    uv run python scripts/longrun/prepare_longrun.py --start 2014-10-01 --end 2022-10-01
    uv run python scripts/longrun/prepare_longrun.py --start 2015-10-01 --end 2015-10-04 --name smoke_test
"""

from __future__ import annotations

import argparse
import json
import shutil
import string
import sys
import time
from pathlib import Path

import netCDF4
import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from similarity import paths  # noqa: E402

TEMPLATE = Path(__file__).with_name("troute_longrun.yaml.template")
RETRO_FIRST = pd.Timestamp("1979-02-01T01:00Z")
RETRO_LAST = pd.Timestamp("2023-02-01T00:00Z")
FMT = "%Y-%m-%d_%H:%M:%S"


def routelink() -> pd.DataFrame:
    with xr.open_dataset(paths.ROUTELINK) as rl:
        cols = ["to", "BtmWdth", "TopWdth", "TopWdthCC", "ChSlp"]
        df = pd.DataFrame({c: rl[c].values for c in cols},
                          index=rl["link"].values.astype(np.int64))
    df.index.name = "link"
    return df


def read_hours(var: str, ids: list[str], t0: pd.Timestamp, t1: pd.Timestamp) -> pd.DataFrame:
    """Retrospective values valid in [t0, t1], columns ordered like `ids`."""
    parts = []
    for year in range(t0.year, t1.year + 1):
        f = paths.chrtout_dir() / var / f"{year}.parquet"
        if not f.exists():
            raise SystemExit(f"missing {f}; run scripts/fetch/fetch_mask_chrtout.py first")
        df = pd.read_parquet(f, columns=["time", *ids]).set_index("time")
        parts.append(df.loc[t0:t1])
    out = pd.concat(parts)
    out = out[~out.index.duplicated()]
    expected = pd.date_range(t0, t1, freq="h")
    missing = expected.difference(out.index)
    if len(missing):
        raise SystemExit(f"{var}: {len(missing)} hours missing, first {missing[0]}")
    return out.reindex(expected)


def write_forcing(folder: Path, ids: np.ndarray, sfc: pd.DataFrame, bkt: pd.DataFrame,
                  start: pd.Timestamp, overwrite: bool) -> int:
    folder.mkdir(parents=True, exist_ok=True)
    written = 0
    sfc_v = np.nan_to_num(sfc.to_numpy(np.float32))
    bkt_v = np.nan_to_num(bkt.to_numpy(np.float32))
    for k, valid in enumerate(sfc.index):
        name = folder / f"{(valid - pd.Timedelta(hours=1)).strftime('%Y%m%d%H%M')}.CHRTOUT_DOMAIN1"
        if name.exists() and not overwrite:
            continue
        tmp = name.with_suffix(".tmp")
        with netCDF4.Dataset(tmp, "w", format="NETCDF4") as nc:
            nc.createDimension("feature_id", len(ids))
            nc.createDimension("time", 1)
            fid = nc.createVariable("feature_id", "i8", ("feature_id",))
            fid[:] = ids
            fid.long_name = "Reach ID (NWM COMID)"
            t = nc.createVariable("time", "i4", ("time",))
            t.units = "minutes since 1970-01-01 00:00:00 UTC"
            t[:] = int(valid.timestamp() // 60)
            for vname, vals, desc in (
                ("qSfcLatRunoff", sfc_v[k], "Surface runoff into channel"),
                ("qBucket", bkt_v[k], "Flux from groundwater bucket"),
                ("q_lateral", sfc_v[k] + bkt_v[k], "qSfcLatRunoff + qBucket (unrounded)"),
            ):
                v = nc.createVariable(vname, "f4", ("feature_id",), zlib=True, complevel=1)
                v.units = "m3 s-1"
                v.long_name = desc
                v[:] = vals
            nc.model_initialization_time = start.strftime(FMT)
            nc.model_output_valid_time = valid.strftime(FMT)
            nc.title = "t-route lateral inflow from NWM v3.0 retrospective CHRTOUT"
            nc.comment = ("Applied by t-route over [file time, file time + 1h); "
                          "values are the hourly mean ending at model_output_valid_time.")
        tmp.replace(name)
        written += 1
        if written % 5000 == 0:
            print(f"  forcing: {written} files written (at {valid})", flush=True)
    return written


def depth_from_geometry(q, v, bw, tw, twcc, cs) -> np.ndarray:
    """Water depth from area = Q / V for the WRF-Hydro compound trapezoid.

    Main channel: bottom width bw, side slope z = 1/ChSlp (horizontal per vertical
    per side), bankfull at top width tw, so bankfull depth = ChSlp * (tw - bw) / 2.
    Above bankfull the flow spreads over a rectangular floodplain of width twcc.
    """
    area = np.divide(q, v, out=np.zeros_like(q), where=v > 0)
    z = 1.0 / cs
    db = (tw - bw) / (2 * z)
    a_bank = (bw + z * db) * db
    h = np.zeros_like(area)
    inside = (area > 0) & (area <= a_bank)
    # z h^2 + bw h - A = 0
    h[inside] = (-bw[inside] + np.sqrt(bw[inside] ** 2 + 4 * z[inside] * area[inside])) / (2 * z[inside])
    over = area > a_bank
    h[over] = db[over] + (area[over] - a_bank[over]) / twcc[over]
    return h


def write_restart(folder: Path, rl: pd.DataFrame, start: pd.Timestamp) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    ids = [str(i) for i in rl.index]
    q = read_hours("streamflow", ids, start, start).iloc[0].to_numpy(float)
    v = read_hours("velocity", ids, start, start).iloc[0].to_numpy(float)
    q, v = np.nan_to_num(q), np.nan_to_num(v)
    h = depth_from_geometry(q, v, rl.BtmWdth.to_numpy(float), rl.TopWdth.to_numpy(float),
                            rl.TopWdthCC.to_numpy(float), rl.ChSlp.to_numpy(float))
    links = rl.index.to_numpy(np.int64)
    restart = xr.Dataset(
        {"qlink1": ("links", q.astype("f4")), "qlink2": ("links", q.astype("f4")),
         "hlink": ("links", h.astype("f4"))},
        attrs={"Restart_Time": start.strftime(FMT),
               "source": "NWM v3.0 retrospective streamflow/velocity at Restart_Time"})
    restart.to_netcdf(folder / "troute_restart.nc")
    # crosswalk: row i of the restart belongs to reach link[i]
    xr.Dataset({"link": ("feature_id", links)}).to_netcdf(folder / "crosswalk.nc")
    return {"restart_reaches": len(links), "restart_total_q": float(q.sum()),
            "restart_median_depth_m": float(np.median(h[q > 0])) if (q > 0).any() else 0.0,
            "restart_zero_velocity_with_flow": int(((v <= 0) & (q > 0)).sum())}


def write_config(run: Path, start: pd.Timestamp, hours: int, loop_hours: int, cpu_pool: int) -> None:
    text = string.Template(TEMPLATE.read_text()).substitute(
        START_DATETIME=start.strftime("%Y-%m-%d_%H:%M"),
        NTS=hours * 12,  # dt = 300 s
        MAX_LOOP_SIZE=loop_hours,
        STREAM_OUTPUT_TIME=loop_hours,
        CPU_POOL=cpu_pool,
    )
    (run / "troute.yaml").write_text(text)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--start", default="2014-10-01T00:00", help="warm-start time (UTC)")
    p.add_argument("--end", default="2022-10-01T00:00",
                   help="last valid time to simulate (UTC, <= 2023-02-01T00:00)")
    p.add_argument("--name", help="run folder name (default longrun_<start>_<end>)")
    p.add_argument("--loop-hours", type=int, default=168,
                   help="hours of forcing per t-route loop and per output file (default 1 week)")
    p.add_argument("--cpu-pool", type=int, default=1)
    p.add_argument("--chunk-days", type=int, default=92, help="forcing is built in chunks this long")
    p.add_argument("--overwrite", action="store_true")
    a = p.parse_args()

    start = pd.Timestamp(a.start, tz="UTC")
    end = pd.Timestamp(a.end, tz="UTC")
    if start < RETRO_FIRST - pd.Timedelta(hours=1) or end > RETRO_LAST or end <= start:
        raise SystemExit(f"need {RETRO_FIRST - pd.Timedelta(hours=1)} <= start < end <= {RETRO_LAST}")
    if start.minute or end.minute:
        raise SystemExit("start and end must be on the hour")
    hours = int((end - start) / pd.Timedelta(hours=1))
    name = a.name or f"longrun_{start:%Y%m%d%H}_{end:%Y%m%d%H}"
    run = paths.RUNS / name
    print(f"run folder {run}\n{hours} hours ({hours / 24:.1f} days), {hours} forcing files", flush=True)
    t_begin = time.time()

    rl = routelink()
    ids = rl.index.to_numpy(np.int64)
    cols = [str(i) for i in ids]

    (run / "domain").mkdir(parents=True, exist_ok=True)
    shutil.copy2(paths.ROUTELINK, run / "domain" / paths.ROUTELINK.name)
    shutil.copy2(paths.MASK, run / "domain" / paths.MASK.name)
    # t-route's config check requires output folders to exist already
    (run / "outputs" / "troute").mkdir(parents=True, exist_ok=True)
    (run / "restart" / "lite").mkdir(parents=True, exist_ok=True)

    # forcing, built in chunks so memory stays small for multi-year runs
    written, qlat_sum = 0, 0.0
    first_valid = start + pd.Timedelta(hours=1)
    edges = list(pd.date_range(first_valid, end, freq=f"{a.chunk_days}D")) + [end + pd.Timedelta(hours=1)]
    for c0, c1 in zip(edges[:-1], edges[1:]):
        c1 = min(c1 - pd.Timedelta(hours=1), end)
        sfc = read_hours("qSfcLatRunoff", cols, c0, c1)
        bkt = read_hours("qBucket", cols, c0, c1)
        qlat_sum += float(np.nansum(sfc.to_numpy(float) + bkt.to_numpy(float)))
        written += write_forcing(run / "channel_forcing", ids, sfc, bkt, start, a.overwrite)
        print(f"  forcing through {c1}: {written} new files", flush=True)

    checks = write_restart(run / "restart", rl, start)
    write_config(run, start, hours, min(a.loop_hours, hours), a.cpu_pool)

    # mass check: mean lateral inflow vs mean retrospective outflow at the 3 outlets
    outlets = [str(i) for i in rl.index[~rl["to"].isin(rl.index)]]
    q_out = read_hours("streamflow", outlets, first_valid, end).to_numpy(float)
    checks.update({
        "mean_total_lateral_inflow_cms": qlat_sum / hours,
        "mean_total_outlet_streamflow_cms": float(np.nanmean(q_out.sum(axis=1))),
    })
    checks["lateral_vs_outlet_pct"] = 100 * (checks["mean_total_lateral_inflow_cms"]
                                             / checks["mean_total_outlet_streamflow_cms"] - 1)
    n_files = len(list((run / "channel_forcing").glob("*.CHRTOUT_DOMAIN1")))
    manifest = {
        "name": name, "start": str(start), "end": str(end), "hours": hours, "nts": hours * 12,
        "dt_s": 300, "loop_hours": min(a.loop_hours, hours), "reaches": len(ids),
        "outlets": outlets, "forcing_files": n_files,
        "first_forcing_file": f"{start:%Y%m%d%H%M}.CHRTOUT_DOMAIN1",
        "last_forcing_file": f"{end - pd.Timedelta(hours=1):%Y%m%d%H%M}.CHRTOUT_DOMAIN1",
        "checks": checks, "build_seconds": round(time.time() - t_begin),
    }
    (run / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps(manifest, indent=2))
    if n_files != hours:
        raise SystemExit(f"expected {hours} forcing files, found {n_files}")


if __name__ == "__main__":
    main()
