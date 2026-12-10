"""Where data lives.

Large inputs (NWM retrospective tables, USGS records, t-route output) are not
kept in git. By default they go in `<repo>/data/`; set SIMILARITY_DATA to use
another folder (for example an existing streamflow_getter/data checkout).
"""

import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DOMAIN = REPO / "domain"          # RouteLink subset + mask (small, in git)
RESULTS = REPO / "results"        # tables and figures (small, in git)
RUNS = REPO / "runs"              # t-route run folders (large, not in git)


def data_dir() -> Path:
    return Path(os.environ.get("SIMILARITY_DATA", REPO / "data"))


def chrtout_dir() -> Path:
    """NWM v3.0 retrospective tables: <var>/<year>.parquet, one column per reach."""
    return data_dir() / "chrtout_mask"


def usgs_file() -> Path:
    return data_dir() / "usgs_gages_discharge.parquet"


ROUTELINK = DOMAIN / "RouteLink_AL_test.nc"
MASK = DOMAIN / "specific_AL_sites.txt"
