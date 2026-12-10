"""USGS discharge (parameter 00060) for every gaged reach in the Alabama mask
(gages read from domain/RouteLink_AL_test.nc).

Pulls the full record of both instantaneous values (15-min; hourly in older
years) and daily means from the USGS Water Data OGC API, and writes one
long-format Parquet file:

    time, record, site, gage_id, station_name, feature_id, discharge_cfs,
    discharge_cms, approval_status, qualifier

`record` is "instantaneous" (time = UTC timestamp of the reading) or "daily"
(time = 00:00 UTC on the calendar date of the daily mean; USGS daily means
are for the local calendar day).

    uv run python scripts/fetch/fetch_usgs.py [--refresh]

Each gage+record is cached in data/usgs_parts/ and skipped on re-runs; use
--refresh to download everything again (USGS revises recent values and moves
them from Provisional to Approved, so refresh before a final analysis).
data/usgs_download.json records when each part was downloaded and how many
of its values were provisional.

Set USGS_API_KEY to raise the API rate limit (optional).
"""

import argparse
import email.utils
import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from similarity import paths  # noqa: E402

API = "https://api.waterdata.usgs.gov/ogcapi/v1/collections"
ROUTELINK = paths.ROUTELINK
BASIN_OUTLET_GAGES = {"02408150": "walnut_creek", "02422500": "mulberry_creek"}  # else Cahaba


def mask_gages() -> dict[str, tuple[str, int]]:
    """gage -> (basin, NWM feature_id) for every gaged reach in the Alabama mask RouteLink."""
    import xarray as xr

    with xr.open_dataset(ROUTELINK) as rl:
        gages = np.char.strip(rl["gages"].values.astype(str))
        links = rl["link"].values
    return {g: (BASIN_OUTLET_GAGES.get(g, "cahaba_river"), int(l))
            for g, l in sorted(zip(gages, links)) if g}


def station_name(gage: str) -> str:
    item = get_json(f"{API}/monitoring-locations/items/USGS-{gage}?f=json&skipGeometry=true")
    return item["properties"]["monitoring_location_name"]
RECORDS = {
    "instantaneous": ("continuous", {}),
    "daily": ("daily", {"statistic_id": "00003"}),
}
CFS_TO_CMS = 0.0283168466
OUT = paths.usgs_file()


PARTS = paths.data_dir() / "usgs_parts"  # per gage+record cache; re-runs skip these
HEADERS = {"User-Agent": "nwm-troute-usgs-similarity"}
if os.environ.get("USGS_API_KEY"):  # optional; raises the API rate limit
    HEADERS["X-Api-Key"] = os.environ["USGS_API_KEY"]


class NoSeries(Exception):
    """The gage has no series of this kind (not a download problem)."""


def retry_after(value: str | None, default: int) -> int:
    """Seconds to wait from a Retry-After header (seconds or an HTTP date)."""
    if not value:
        return default
    try:
        return max(1, int(value))
    except ValueError:
        try:
            when = email.utils.parsedate_to_datetime(value)
            return max(1, int(when.timestamp() - time.time()))
        except (TypeError, ValueError):
            return default


def get_json(url: str) -> dict:
    """GET and parse JSON, retrying rate limits, server errors, dropped
    connections and truncated responses. Never returns a partial page."""
    for attempt in range(15):
        default = min(60 * (attempt + 1), 900)
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504):
                raise
            wait = retry_after(e.headers.get("Retry-After"), default)
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException,
                json.JSONDecodeError) as e:
            print(f"  {type(e).__name__}", flush=True)
            wait = default
        print(f"  retrying in {wait}s", flush=True)
        time.sleep(wait)
    raise SystemExit(f"failed after retries: {url}")


def iv_start_year(gage: str) -> int:
    """First year of the instantaneous 00060 series, from the time-series metadata."""
    q = urllib.parse.urlencode({"f": "json", "monitoring_location_id": f"USGS-{gage}",
                                "parameter_code": "00060", "skipGeometry": "true"})
    meta = get_json(f"{API}/time-series-metadata/items?{q}")
    begins = [f["properties"]["begin"] for f in meta["features"]
              if f["properties"]["computation_identifier"] == "Instantaneous"]
    if not begins:
        raise NoSeries
    return int(min(begins)[:4])


def fetch_series(gage: str, collection: str, extra: dict) -> pd.DataFrame:
    if collection == "continuous":
        # Without a time filter this collection returns only the latest year,
        # so walk the record one calendar year at a time.
        frames = []
        for year in range(iv_start_year(gage), pd.Timestamp.now().year + 1):
            span = f"{year}-01-01T00:00:00Z/{year + 1}-01-01T00:00:00Z"
            frames.append(fetch_pages(gage, collection, {**extra, "time": span}))
        return pd.concat(frames, ignore_index=True)
    return fetch_pages(gage, collection, extra)


def fetch_pages(gage: str, collection: str, extra: dict) -> pd.DataFrame:
    params = {
        "f": "json",
        "monitoring_location_id": f"USGS-{gage}",
        "parameter_code": "00060",
        "properties": "time,value,approval_status,qualifier",
        "skipGeometry": "true",
        "limit": "50000",
        **extra,
    }
    url = f"{API}/{collection}/items?{urllib.parse.urlencode(params)}"
    rows = []
    while url:
        page = get_json(url)
        rows += [f["properties"] for f in page["features"]]
        url = next((l["href"] for l in page.get("links", []) if l["rel"] == "next"), None)
        print(f"  {gage} {collection} {extra.get('time', '')}: {len(rows)} values", flush=True)
    return pd.DataFrame(rows, columns=["time", "value", "approval_status", "qualifier"])


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--refresh", action="store_true", help="download every gage again, ignoring the cache")
    a = p.parse_args()

    frames = []
    gages = mask_gages()
    print(f"{len(gages)} gaged reaches in the mask", flush=True)
    PARTS.mkdir(parents=True, exist_ok=True)
    log_file = paths.data_dir() / "usgs_download.json"
    log = json.loads(log_file.read_text()) if log_file.exists() else {}
    for gage, (site, feature_id) in gages.items():
        name = None
        for record, (collection, extra) in RECORDS.items():
            part = PARTS / f"{gage}_{record}.parquet"
            if part.exists() and not a.refresh:
                frames.append(pd.read_parquet(part))
                log.setdefault(part.name, {"fetched_utc": pd.Timestamp(part.stat().st_mtime, unit="s",
                                                                        tz="UTC").isoformat(timespec="seconds"),
                                           "note": "time from file date"})
                continue
            name = name or station_name(gage)
            try:
                df = fetch_series(gage, collection, extra)
            except NoSeries:
                print(f"  {gage}: no {record} discharge record", flush=True)
                df = pd.DataFrame(columns=["time", "value", "approval_status", "qualifier"])
            df["time"] = pd.to_datetime(df["time"], utc=True, format="ISO8601")
            df["discharge_cfs"] = pd.to_numeric(df.pop("value"), errors="coerce")
            df["qualifier"] = df["qualifier"].map(
                lambda q: ",".join(q) if isinstance(q, list) else q
            ).astype("str")
            df = df.assign(record=record, site=site, gage_id=gage, station_name=name,
                           feature_id=feature_id)
            df.to_parquet(part.with_suffix(".tmp"), index=False)
            part.with_suffix(".tmp").replace(part)
            frames.append(df)
            log[part.name] = {"fetched_utc": pd.Timestamp.now("UTC").isoformat(timespec="seconds"),
                              "rows": int(len(df)),
                              "provisional": int((df["approval_status"] == "Provisional").sum())}
            log_file.write_text(json.dumps(log, indent=1, sort_keys=True))

    out = pd.concat([f for f in frames if len(f)], ignore_index=True)
    out["discharge_cms"] = out["discharge_cfs"] * CFS_TO_CMS
    for col in ("record", "site", "gage_id", "station_name", "approval_status"):
        out[col] = out[col].astype("category")
    out = out[["time", "record", "site", "gage_id", "station_name", "feature_id",
               "discharge_cfs", "discharge_cms", "approval_status", "qualifier"]]
    out = out.drop_duplicates(["record", "gage_id", "time"])
    out = out.sort_values(["record", "site", "time"], ignore_index=True)
    out.to_parquet(OUT, index=False)
    log["_combined"] = {"written_utc": pd.Timestamp.now("UTC").isoformat(timespec="seconds"),
                        "rows": int(len(out)), "file": OUT.name}
    log_file.write_text(json.dumps(log, indent=1, sort_keys=True))
    print(f"wrote {OUT.name}: {len(out)} rows (download log: {log_file.name})", flush=True)


if __name__ == "__main__":
    main()
