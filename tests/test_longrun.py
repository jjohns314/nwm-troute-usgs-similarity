"""End-to-end checks of the long-run setup on short windows.

Runs on a small synthetic data folder (tests/synthetic_data.py), so it needs
neither the real data nor t-route: a stand-in output in t-route's file layout
(tests/fake_troute_run.py) exercises collect, resume and compare. Run folders
and results go to pytest's temporary directory, never into the repo.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import netCDF4
import numpy as np
import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tests"))


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    from synthetic_data import build

    root = tmp_path_factory.mktemp("synthetic")
    data, runs = build(root / "data"), root / "runs"
    e = dict(os.environ, SIMILARITY_DATA=str(data), SIMILARITY_RUNS=str(runs))
    return {"env": e, "data": data, "runs": runs}


def run(env, *args):
    r = subprocess.run([sys.executable, *map(str, args)], cwd=REPO, capture_output=True, text=True,
                       env=env["env"])
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


@pytest.fixture(scope="module")
def prepared(env):
    run(env, "scripts/longrun/prepare_longrun.py", "--start", "2013-10-01", "--end", "2013-10-03",
        "--name", "prep", "--loop-hours", "24")
    return env["runs"] / "prep"


def test_prepare_and_check_run_folder(env, prepared):
    m = json.loads((prepared / "manifest.json").read_text())
    assert m["hours"] == 48 and m["forcing_files"] == 48 and m["nts"] == 576
    out = run(env, "scripts/longrun/check_run_folder.py", prepared)
    assert "all checks passed" in out
    text = (prepared / "troute.yaml").read_text()
    assert "nts                         : 576" in text and "${" not in text


def _fake_output(folder: Path, t_loop: str, hours: int, ids=(1, 2)) -> Path:
    f = folder / "outputs" / "troute" / f"troute_output_{pd.Timestamp(t_loop):%Y%m%d%H%M}.nc"
    with netCDF4.Dataset(f, "w") as nc:
        nc.createDimension("feature_id", len(ids))
        nc.createDimension("time", hours)
        tv = nc.createVariable("time", "i4", ("time",))
        tv.units = f"seconds since {pd.Timestamp(t_loop):%Y-%m-%d %H:%M:%S}"
        tv[:] = np.arange(1, hours + 1) * 3600
        nc.createVariable("feature_id", "i8", ("feature_id",))[:] = list(ids)
        nc.createVariable("flow", "f4", ("feature_id", "time"))[:] = np.ones((len(ids), hours))
    return f


def test_resume_picks_newest_complete_loop(env, prepared):
    lite = prepared / "restart" / "lite"
    made = [lite / "channel_restart_201310020000", lite / "channel_restart_201310030000"]
    for f in made:
        f.write_bytes(b"x")
    outs = [_fake_output(prepared, "2013-10-01", 24)]
    try:
        # loop 2 (Oct 2 -> Oct 3) wrote its restart but not its output: resume from Oct 2
        out = run(env, "scripts/longrun/resume_config.py", prepared)
        assert "24 h left" in out and "skipping channel_restart_201310030000" in out
        text = (prepared / "troute_resume.yaml").read_text()
        assert "lite_channel_restart_file: restart/lite/channel_restart_201310020000" in text
        assert "wrf_hydro_channel" not in text and "nts                         : 288" in text
        # with loop 2's output present the run is complete: nothing left to resume
        outs.append(_fake_output(prepared, "2013-10-02", 24))
        r = subprocess.run([sys.executable, "scripts/longrun/resume_config.py", str(prepared)],
                           cwd=REPO, capture_output=True, text=True, env=env["env"])
        assert r.returncode != 0 and "nothing to resume" in r.stdout + r.stderr
    finally:
        for f in made + outs:
            f.unlink(missing_ok=True)


def test_collect_and_compare_on_stand_in_output(env, tmp_path, monkeypatch):
    monkeypatch.setenv("SIMILARITY_DATA", str(env["data"]))   # make() loads the retrospective in-process
    from fake_troute_run import make

    folder = make("2014-10-01", "2017-10-01", name="fake", runs_dir=env["runs"], gage_reaches_only=True)
    run(env, "scripts/longrun/collect_outputs.py", folder)
    flow = pd.read_parquet(folder / "troute_flow.parquet")
    assert len(flow) == 26304 and flow.shape[1] == 19
    out = tmp_path / "compare"
    run(env, "scripts/longrun/compare_longrun.py", folder, "--boot", "50", "--out", out)
    s = pd.read_csv(out / "stats_hourly.csv", dtype={"gage_id": str})
    rep = s[(s.tested == "troute") & (s.reference == "nwm")]
    assert len(rep) == 19 and (rep.n > 20000).all()     # every shared hour, not only USGS hours
    assert rep.ccc.median() > 0.99                       # stand-in is NWM + 3% noise + 1 h lag
    assert (rep.bias_ratio - 1).abs().max() < 0.01
    sim = pd.read_csv(out / "similarity.csv", dtype={"gage_id": str})
    a = sim[(sim.tested == "troute") & (sim.reference == "nwm")]
    assert (a.verdict != "insufficient data").all()      # incl. 02423110, which has no daily USGS
    b = pd.read_csv(out / "bootstrap_daily.csv", dtype={"gage_id": str})
    assert "ALL" in set(b.gage_id)
    for f in ("stats_daily.csv", "tost_annual.csv", "summary.md", "troute_vs_nwm_outlets.png",
              "ccc_vs_usgs_by_gage.png", "hydrographs_outlets.png", "similarity_troute_vs_nwm.png"):
        assert (out / f).exists(), f
