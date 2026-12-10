"""End-to-end checks of the long-run setup on short windows.

Needs the retrospective tables and USGS file (set SIMILARITY_DATA); skipped
otherwise. t-route itself is not run: a stand-in output made from the
retrospective (tests/fake_troute_run.py) exercises collect and compare.
"""

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from similarity import paths

REPO = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not paths.chrtout_dir().exists() or not paths.usgs_file().exists(),
                                reason="retrospective / USGS data not available (set SIMILARITY_DATA)")


def run(*args):
    r = subprocess.run([sys.executable, *map(str, args)], cwd=REPO, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def test_prepare_and_check_run_folder():
    run("scripts/longrun/prepare_longrun.py", "--start", "2015-10-01", "--end", "2015-10-03",
        "--name", "pytest_prepare", "--loop-hours", "24", "--overwrite")
    folder = paths.RUNS / "pytest_prepare"
    m = json.loads((folder / "manifest.json").read_text())
    assert m["hours"] == 48 and m["forcing_files"] == 48 and m["nts"] == 576
    out = run("scripts/longrun/check_run_folder.py", folder)
    assert "all checks passed" in out
    text = (folder / "troute.yaml").read_text()
    assert "nts                         : 576" in text and "${" not in text


def test_resume_config(tmp_path):
    folder = paths.RUNS / "pytest_prepare"
    if not folder.exists():
        pytest.skip("needs test_prepare_and_check_run_folder first")
    lite = folder / "restart" / "lite" / "channel_restart_201510020000"
    lite.write_bytes(b"")
    try:
        out = run("scripts/longrun/resume_config.py", folder)
        assert "24 h left" in out
        text = (folder / "troute_resume.yaml").read_text()
        assert "lite_channel_restart_file: restart/lite/channel_restart_201510020000" in text
        assert "wrf_hydro_channel" not in text and "nts                         : 288" in text
    finally:
        lite.unlink()


def test_collect_and_compare_on_stand_in_output(tmp_path):
    sys.path.insert(0, str(REPO / "tests"))
    from fake_troute_run import make

    folder = make("2014-10-01", "2017-10-01", name="pytest_fake")
    run("scripts/longrun/collect_outputs.py", folder)
    flow = pd.read_parquet(folder / "troute_flow.parquet")
    assert len(flow) == 26304 and flow.shape[1] == 19
    out = tmp = tmp_path / "compare"
    run("scripts/longrun/compare_longrun.py", folder, "--boot", "50", "--out", out)
    s = pd.read_csv(tmp / "stats_hourly.csv", dtype={"gage_id": str})
    rep = s[(s.scale == "hourly_all") & (s.tested == "troute") & (s.reference == "nwm")]
    assert len(rep) == 19
    assert rep.ccc.median() > 0.99          # stand-in is NWM + 3% noise + 1 h lag
    assert (rep.bias_ratio - 1).abs().max() < 0.01
    for f in ("stats_daily.csv", "bootstrap_daily.csv", "tost_annual.csv", "summary.md",
              "troute_vs_nwm_outlets.png", "ccc_vs_usgs_by_gage.png", "hydrographs_outlets.png"):
        assert (tmp / f).exists()
