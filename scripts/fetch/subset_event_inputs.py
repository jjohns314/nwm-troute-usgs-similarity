"""Cut the 2026-04-30 event inputs down to the 19 gage reaches and write them
to data_small/, which is in git, so the event analyses (docs/04 sections B, C)
run from a fresh clone.

Reads (from SIMILARITY_DATA):
  t_route/troute_output_202604300000.nc            135,375 reaches, 41 MB
  t_route/converted_troute_output_202604300000.parquet
  nwm_operational/nwm_short_range_20260430_t00z_gages.parquet
Writes data_small/ copies with the same names, holding only the gage reaches
(and, for the converted Parquet, the nexus rows whose flow equals a gage reach).

    uv run python scripts/fetch/subset_event_inputs.py
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from similarity import paths  # noqa: E402
from similarity.data import gage_reaches  # noqa: E402

NC = "t_route/troute_output_202604300000.nc"
PQ = "t_route/converted_troute_output_202604300000.parquet"
NWM = "nwm_operational/nwm_short_range_20260430_t00z_gages.parquet"


def main() -> None:
    src, dst = paths.data_dir(), paths.SMALL
    (dst / "t_route").mkdir(parents=True, exist_ok=True)
    (dst / "nwm_operational").mkdir(parents=True, exist_ok=True)
    fids = gage_reaches().feature_id.astype(np.int64).to_numpy()

    with xr.open_dataset(src / NC) as ds:
        sub = ds.sel(feature_id=[f for f in fids if f in ds.feature_id.values]).load()
    sub.attrs["subset"] = "gage reaches only; full file: see data_small/README.md"
    sub.to_netcdf(dst / NC)
    flows = {int(f): sub.flow.sel(feature_id=f).values for f in sub.feature_id.values}

    pq = pd.read_parquet(src / PQ)
    keep = [n for n, d in pq.groupby("feature_id", observed=True)
            if any(np.allclose(d.sort_values("time").flow.values, v) for v in flows.values())]
    pq[pq.feature_id.isin(keep)].to_parquet(dst / PQ, index=False)

    shutil.copy2(src / NWM, dst / NWM)
    for rel in (NC, PQ, NWM):
        print(f"{dst / rel}: {(dst / rel).stat().st_size / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
