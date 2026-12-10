"""Bundle the comparison figures and an interactive t-route vs USGS heatmap
into one self-contained HTML page (results/charts/streamflow_comparison_charts.html).

Run the analysis scripts first; this embeds their PNGs:
  results/figures/retro_vs_usgs_outlets.png      (scripts/analysis/retro_vs_usgs.py)
  results/figures/troute_vs_usgs_outlets.png     (scripts/analysis/troute_event_vs_usgs.py)
  results/figures/troute_vs_usgs_all_gages.png   (same)
  results/figures/three_way_20260430.png         (scripts/analysis/three_way_event.py)

The heatmap needs the t-route output and USGS file. The page loads Chart.js
from cdnjs, so the hydrograph pop-ups need an internet connection; the rest
works offline.

    uv run python scripts/charts/build_charts_html.py
"""

import base64
import datetime
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from similarity import paths  # noqa: E402
from similarity.data import filter_quality  # noqa: E402

TEMPLATE = Path(__file__).with_name("charts_template.html")
FIG = paths.RESULTS / "figures"
T0 = pd.Timestamp("2026-04-30T00:00Z")


def heatmap_data() -> list[dict]:
    with xr.open_dataset(paths.event_input("t_route/troute_output_202604300000.nc")) as ds:
        fl = ds.flow.load()
    times = pd.DatetimeIndex(fl.time.values).tz_localize("UTC")
    # 2026 data are all still provisional: keep provisional values, drop flagged ones
    u = filter_quality(pd.read_parquet(paths.usgs_file()), "unflagged")
    out = []
    for g in u.drop_duplicates("gage_id").itertuples():
        iv = (u[(u.gage_id == g.gage_id) & (u.record == "instantaneous")].set_index("time")
              .discharge_cms.sort_index()["2026-04-29T22:00Z":"2026-04-30T20:00Z"])
        if len(iv) < 10:
            continue
        sim = fl.sel(feature_id=g.feature_id).values.astype(float)
        obs = iv.reindex(iv.index.union(times)).interpolate("time", limit=4).reindex(times).values

        def r(a):
            return [None if not np.isfinite(v) else float(f"{v:.3g}") for v in a]

        ivt = [round((t - T0).total_seconds() / 3600, 2) for t in iv.index]
        ivv = r(iv.values)
        keep = [(t, v) for t, v in zip(ivt, ivv) if v is not None]   # only real readings
        out.append({"id": str(g.gage_id), "basin": str(g.site).replace("_", " "), "tr": r(sim), "us": r(obs),
                    "ivt": [k[0] for k in keep], "iv": [k[1] for k in keep]})
    out.sort(key=lambda d: -np.nanmean([v for v in d["us"] if v is not None]))
    return out


def main() -> None:
    def b64(name: str) -> str:
        return base64.b64encode((FIG / name).read_bytes()).decode()

    h = TEMPLATE.read_text(encoding="utf-8")
    h = (h.replace("__IMG_RETRO__", b64("retro_vs_usgs_outlets.png"))
          .replace("__IMG_OUTLETS__", b64("troute_vs_usgs_outlets.png"))
          .replace("__IMG_POOLED__", b64("troute_vs_usgs_all_gages.png"))
          .replace("__IMG_THREEWAY__", b64("three_way_20260430.png"))
          .replace("__DATA__", json.dumps(heatmap_data(), separators=(",", ":")))
          .replace("__DATE__", datetime.date.today().isoformat()))
    left = [s for s in ("__IMG", "__DATA", "__DATE") if s in h]
    if left:
        raise SystemExit(f"unfilled placeholders: {left}")
    out = paths.RESULTS / "charts" / "streamflow_comparison_charts.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(h, encoding="utf-8")
    print(f"{out}: {len(h) / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
