"""Independent check of the gage -> NWM reach mapping in RouteLink_AL_test.nc.

For each of the 19 gages:
- the COMID USGS's NLDI service links the gage to, vs the RouteLink reach
- USGS drainage area vs the NHDPlus area upstream of the RouteLink reach
  (area of NLDI's /comid/{id}/basin polygon; the /tot characteristics
  endpoint that used to give TOT_BASIN_AREA returns 404 now)
- distance from the gage to the reach's RouteLink point

Writes results/tables/gage_check.csv.

    uv run python scripts/checks/check_gages.py
"""

import json
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from similarity import paths  # noqa: E402

UA = {"User-Agent": "nwm-troute-usgs-similarity"}
NLDI = "https://api.water.usgs.gov/nldi/linked-data"
OGC = "https://api.waterdata.usgs.gov/ogcapi/v1/collections/monitoring-locations/items"
SQMI_TO_KM2 = 2.58999


def get(url: str) -> dict:
    err = None
    for _ in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                return json.load(r)
        except Exception as e:  # network hiccups
            err = e
            time.sleep(3)
    return {"_error": str(err)}


def polygon_area_km2(geom: dict) -> float:
    """Area of a GeoJSON (Multi)Polygon in lon/lat, by the shoelace formula on a
    local equirectangular projection per ring (accurate to well under 1% at
    basin scale)."""
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    total = 0.0
    for poly in polys:
        for k, ring in enumerate(poly):
            a = np.asarray(ring, float)
            lat0 = np.radians(a[:, 1].mean())
            r = 6371.0088
            x = np.radians(a[:, 0]) * np.cos(lat0) * r
            y = np.radians(a[:, 1]) * r
            s = 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
            total += s if k == 0 else -s       # later rings are holes
    return total


def main() -> None:
    with xr.open_dataset(paths.ROUTELINK) as rl:
        g = np.char.strip(rl.gages.values.astype(str))
        m = g != ""
        df = pd.DataFrame({"gage": g[m], "comid": rl.link.values[m].astype(int),
                           "rl_lat": rl.lat.values[m], "rl_lon": rl.lon.values[m]})
    rows = []
    for r in df.itertuples():
        site = get(f"{OGC}/USGS-{r.gage}?f=json")
        p = site.get("properties", {})
        lon, lat = (site.get("geometry") or {}).get("coordinates", [np.nan, np.nan])
        nl = get(f"{NLDI}/nwissite/USGS-{r.gage}?f=json")
        nl_comid = nl["features"][0]["properties"].get("comid") if nl.get("features") else None
        basin = get(f"{NLDI}/comid/{r.comid}/basin?f=json")
        nhd_km2 = polygon_area_km2(basin["features"][0]["geometry"]) if basin.get("features") else np.nan
        usgs = p.get("drainage_area")
        usgs_km2 = float(usgs) * SQMI_TO_KM2 if usgs not in (None, "") else np.nan
        dist = 6371 * np.hypot(np.radians(lon - r.rl_lon) * np.cos(np.radians(r.rl_lat)),
                               np.radians(lat - r.rl_lat))
        rows.append({"gage_id": r.gage, "name": p.get("monitoring_location_name"),
                     "routelink_comid": r.comid, "nldi_comid": nl_comid,
                     "comid_match": str(nl_comid) == str(r.comid),
                     "usgs_area_km2": round(usgs_km2, 1), "nhd_area_km2": round(nhd_km2, 1),
                     "area_ratio": round(nhd_km2 / usgs_km2, 3) if usgs_km2 else np.nan,
                     "gage_to_reach_km": round(float(dist), 2)})
        print(rows[-1], flush=True)
    out = pd.DataFrame(rows).sort_values("usgs_area_km2")
    dest = paths.RESULTS / "tables" / "gage_check.csv"
    dest.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(dest, index=False)
    pd.set_option("display.width", 250)
    print()
    print(out.to_string(index=False))
    print(f"\nCOMID matches: {int(out.comid_match.sum())}/{len(out)}; "
          f"area within 10%: {int(out.area_ratio.between(0.9, 1.1).sum())}/{len(out)}; "
          f"max gage-reach distance {out.gage_to_reach_km.max():.2f} km\nwrote {dest}")


if __name__ == "__main__":
    main()
