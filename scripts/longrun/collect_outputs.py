"""Gather t-route output files into one table.

Reads runs/<name>/outputs/troute/troute_output_*.nc (one file per loop) and
writes runs/<name>/troute_flow.parquet: hourly flow (m3/s), UTC time index,
one column per reach id (text). By default only the gage reaches and the three
outlets are kept; --all keeps every reach in the mask.

    uv run python scripts/longrun/collect_outputs.py runs/<name> [--all]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from similarity.data import gage_reaches  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--all", action="store_true", help="keep every reach, not just gages + outlets")
    a = p.parse_args()

    m = json.loads((a.run / "manifest.json").read_text())
    files = sorted((a.run / "outputs" / "troute").glob("troute_output_*.nc"))
    if not files:
        raise SystemExit("no t-route output files")
    keep = None
    if not a.all:
        keep = sorted({*gage_reaches().feature_id.astype(np.int64), *map(int, m["outlets"])})

    parts = []
    for f in files:
        try:
            ds = xr.open_dataset(f)
        except Exception as e:            # e.g. a file truncated when a run was killed
            print(f"warning: skipping unreadable {f.name} ({type(e).__name__}); resume the run to rewrite it")
            continue
        with ds:
            flow = ds["flow"]
            if keep is not None:
                flow = flow.sel(feature_id=[k for k in keep if k in ds.feature_id.values])
            df = flow.to_pandas().T          # time x feature_id
        parts.append(df)
    out = pd.concat(parts)
    out.index = pd.DatetimeIndex(out.index).tz_localize("UTC")
    out.index.name = "time"
    # a resumed run rewrites the loop it stopped in: keep the later values
    out = out[~out.index.duplicated(keep="last")].sort_index()
    out.columns = out.columns.astype(str)
    out = out.astype("float32")

    expected = pd.date_range(pd.Timestamp(m["start"]) + pd.Timedelta(hours=1), pd.Timestamp(m["end"]), freq="h")
    missing = expected.difference(out.index)
    dest = a.run / "troute_flow.parquet"
    out.to_parquet(dest)
    print(f"{dest}: {len(out)} hours x {out.shape[1]} reaches from {len(files)} files "
          f"({out.index.min()} .. {out.index.max()})")
    if len(missing):
        print(f"warning: {len(missing)} expected hours missing (first {missing[0]})")


if __name__ == "__main__":
    main()
