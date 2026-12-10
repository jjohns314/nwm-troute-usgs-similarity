"""Loaders that put every source on the same footing: m3/s, UTC, columns keyed
by USGS gage id (or NWM reach id as text).

Time conventions
- NWM / t-route streamflow at valid time v is the channel state at v.
- USGS instantaneous (15-min) values are averaged over [v - 30 min, v + 30 min)
  to give an hourly value at v.
- USGS daily values are local-calendar-day means (Alabama: CST/CDT). Model
  daily means use UTC-6 days, which is within an hour of the USGS day.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd
import xarray as xr

from . import paths

LOCAL_DAY_OFFSET = pd.Timedelta(hours=-6)


def utc(t) -> pd.Timestamp:
    """Timestamp in UTC; a time without a zone is taken to be UTC."""
    t = pd.Timestamp(t)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


@lru_cache
def gage_reaches() -> pd.DataFrame:
    """The 19 USGS gages in the RouteLink subset: gage_id, feature_id, station_name."""
    with xr.open_dataset(paths.ROUTELINK) as rl:
        g = pd.Series(rl["gages"].values).str.decode("ascii").str.strip()
        link = rl["link"].values.astype(np.int64)
    out = pd.DataFrame({"gage_id": g, "feature_id": link})
    out = out[out.gage_id != ""].reset_index(drop=True)
    try:
        names = (pd.read_parquet(paths.usgs_file(), columns=["gage_id", "station_name", "site"])
                 .drop_duplicates("gage_id").astype(str).set_index("gage_id"))
        out = out.join(names, on="gage_id")
    except FileNotFoundError:
        out["station_name"], out["site"] = "", ""
    return out.sort_values("gage_id").reset_index(drop=True)


def load_usgs(record: str = "instantaneous", gages: list[str] | None = None,
              start=None, end=None) -> pd.DataFrame:
    """USGS discharge (m3/s), wide by gage_id.

    record="instantaneous" returns hourly values (mean of 15-min values within
    30 min of the hour); record="daily" returns the published daily means with
    a midnight-UTC date index (the date is the local calendar day).
    """
    filters = [("record", "==", record)]
    if gages:
        filters.append(("gage_id", "in", list(gages)))
    u = pd.read_parquet(paths.usgs_file(), columns=["time", "gage_id", "discharge_cms"],
                        filters=filters)
    u["gage_id"] = u["gage_id"].astype(str)
    if record == "instantaneous":
        u["time"] = (u["time"] + pd.Timedelta(minutes=30)).dt.floor("h")
    w = u.pivot_table(index="time", columns="gage_id", values="discharge_cms", aggfunc="mean")
    w.columns.name = None
    if start is not None:
        w = w.loc[utc(start):]
    if end is not None:
        w = w.loc[:utc(end)]
    return w


def load_retro(var: str, ids: list[str], start, end) -> pd.DataFrame:
    """NWM v3.0 retrospective values for reach ids (text) in [start, end] (UTC)."""
    start, end = utc(start), utc(end)
    parts = []
    for year in range(start.year, end.year + 1):
        f = paths.chrtout_dir() / var / f"{year}.parquet"
        parts.append(pd.read_parquet(f, columns=["time", *ids]).set_index("time").loc[start:end])
    out = pd.concat(parts)
    return out[~out.index.duplicated()]


def daily_mean(hourly: pd.DataFrame, min_hours: int = 20) -> pd.DataFrame:
    """Local-day (UTC-6) means of an hourly UTC table; days with < min_hours are NaN.

    The returned index is midnight UTC of the local date, matching load_usgs("daily").
    """
    shifted = hourly.copy()
    shifted.index = shifted.index + LOCAL_DAY_OFFSET
    g = shifted.resample("D")
    out = g.mean().where(g.count() >= min_hours)
    return out
