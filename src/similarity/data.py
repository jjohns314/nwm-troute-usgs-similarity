"""Loaders that put every source on the same footing: m3/s, UTC, columns keyed
by USGS gage id (or NWM reach id as text).

Time conventions
- NWM / t-route streamflow at valid time v is the channel state at v.
- USGS instantaneous (15-min) values are averaged over [v - 30 min, v + 30 min)
  to give an hourly value at v.
- USGS daily values are means over local *standard-time* days (UTC-6 all
  year in Alabama; rebuilding them from the 15-minute record matches
  UTC-6 days better than America/Chicago days with daylight time).
- Model daily means (daily_mean) average the instantaneous values stamped
  00:00-23:00 UTC-6, i.e. 24 samples spanning the same local day.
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


@lru_cache
def gage_nesting() -> pd.DataFrame:
    """How the 19 gages sit in the river network.

    One row per gage: outlet (basin outlet reach), downstream_gage (next gage
    downstream, "" if none), n_upstream_gages, and two flags for picking
    gages whose drainage areas do not overlap:
    - is_outlet: the basin-outlet gages (3 independent basins)
    - is_headwater: no other gage upstream (these never overlap each other)
    """
    with xr.open_dataset(paths.ROUTELINK) as rl:
        to = dict(zip(rl["link"].values.astype(np.int64), rl["to"].values.astype(np.int64)))
    gr = gage_reaches()
    gage_of = dict(zip(gr.feature_id, gr.gage_id))
    rows = []
    for g, f in zip(gr.gage_id, gr.feature_id):
        cur, down = to.get(f), ""
        last = f
        while cur in to:
            if not down and cur in gage_of:
                down = gage_of[cur]
            last, cur = cur, to[cur]
        rows.append({"gage_id": g, "feature_id": f, "outlet": last, "downstream_gage": down})
    out = pd.DataFrame(rows)
    downstream_lists = {}
    for g, f in zip(gr.gage_id, gr.feature_id):
        cur, seen = to.get(f), []
        while cur in to:
            if cur in gage_of:
                seen.append(gage_of[cur])
            cur = to[cur]
        downstream_lists[g] = seen
    out["n_upstream_gages"] = [sum(g in d for d in downstream_lists.values()) for g in out.gage_id]
    out["is_outlet"] = out.feature_id == out.outlet
    out["is_headwater"] = out.n_upstream_gages == 0
    return out


# USGS qualifiers that mark a value as not measured normally. REVISED (a
# reviewed, corrected value) and ZEROFLOW (a real zero) are kept.
BAD_QUALIFIERS = ("ESTIMATED", "EQUIP", "MAINT", "UNAVAIL", "ICE", "BACKWATER")


QUALITY_LEVELS = ("approved", "unflagged", "all")


def quality_mask(approval_status: pd.Series, qualifier: pd.Series,
                 quality: str = "approved") -> pd.Series:
    """Which USGS values to keep.

    "approved": Approved and none of BAD_QUALIFIERS (the default for analyses
    of past years); "unflagged": none of BAD_QUALIFIERS, provisional allowed
    (for recent events, where every value is still provisional); "all".
    """
    if quality not in QUALITY_LEVELS:
        raise ValueError(f"quality must be one of {QUALITY_LEVELS}")
    keep = np.ones(len(qualifier), dtype=bool)
    if quality == "all":
        return pd.Series(keep, index=qualifier.index)
    q = qualifier.astype(str).str.upper()
    for flag in BAD_QUALIFIERS:
        keep &= ~q.str.contains(flag, regex=False).to_numpy()
    if quality == "approved":
        keep &= (approval_status.astype(str) == "Approved").to_numpy()
    return pd.Series(keep, index=qualifier.index)


def filter_quality(usgs_long: pd.DataFrame, quality: str = "approved") -> pd.DataFrame:
    """Apply quality_mask to a long USGS table (rows of the parquet file)."""
    return usgs_long[quality_mask(usgs_long.approval_status, usgs_long.qualifier, quality).to_numpy()]


def load_usgs(record: str = "instantaneous", gages: list[str] | None = None,
              start=None, end=None, quality: str = "approved") -> pd.DataFrame:
    """USGS discharge (m3/s), wide by gage_id.

    record="instantaneous" returns hourly values (mean of 15-min values within
    30 min of the hour); record="daily" returns the published daily means with
    a midnight-UTC date index (the date is the local calendar day).

    quality: see quality_mask ("approved" default, "unflagged", "all").
    """
    filters = [("record", "==", record)]
    if gages:
        filters.append(("gage_id", "in", list(gages)))
    if quality not in QUALITY_LEVELS:
        raise ValueError(f"quality must be one of {QUALITY_LEVELS}")
    cols = ["time", "gage_id", "discharge_cms", "approval_status", "qualifier"]
    u = filter_quality(pd.read_parquet(paths.usgs_file(), columns=cols, filters=filters), quality)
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

    For instantaneous model values (NWM / t-route streamflow) this averages the
    samples stamped 00:00-23:00 local standard time.

    The returned index is midnight UTC of the local date, matching load_usgs("daily").
    """
    shifted = hourly.copy()
    shifted.index = shifted.index + LOCAL_DAY_OFFSET
    g = shifted.resample("D")
    out = g.mean().where(g.count() >= min_hours)
    return out
