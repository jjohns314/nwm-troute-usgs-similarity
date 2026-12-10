import numpy as np
import pandas as pd
import pytest

from similarity import stats


def test_identical_series_agree_perfectly():
    x = np.log10(np.linspace(1, 100, 200))
    assert stats.ccc(x, x)["ccc"] == pytest.approx(1)
    ba = stats.bland_altman(x, x)
    assert ba["bias"] == 0 and ba["bias_ratio"] == 1
    assert stats.deming(x, x) == pytest.approx((0, 1))


def test_constant_ratio_shows_up_as_bias_not_scatter():
    x = np.log10(np.linspace(1, 100, 200))
    y = x + np.log10(1.2)                    # y is always 20% high
    ba = stats.bland_altman(x, y)
    assert ba["bias_ratio"] == pytest.approx(1.2)
    assert ba["sd"] == pytest.approx(0, abs=1e-12)
    c = stats.ccc(x, y)
    assert c["r"] == pytest.approx(1)        # perfectly correlated
    assert c["cb"] < 1                        # but CCC is pulled down by the offset


def test_deming_corrects_regression_dilution():
    rng = np.random.default_rng(0)
    truth = rng.normal(1, 0.5, 20000)
    x = truth + rng.normal(0, 0.2, truth.size)   # both measured with equal error
    y = truth + rng.normal(0, 0.2, truth.size)
    assert stats.ols(x, y)[1] == pytest.approx(0.5**2 / (0.5**2 + 0.2**2), abs=0.02)
    assert stats.deming(x, y, lam=1)[1] == pytest.approx(1, abs=0.02)


def test_deming_with_large_lambda_tends_to_ols():
    rng = np.random.default_rng(1)
    x = rng.normal(0, 1, 5000)
    y = 0.7 * x + rng.normal(0, 0.5, x.size)
    assert stats.deming(x, y, lam=1e6)[1] == pytest.approx(stats.ols(x, y)[1], abs=1e-3)


def test_kge_and_nse_perfect():
    obs = np.linspace(1, 10, 50)
    assert stats.nse(obs, obs) == 1
    assert stats.kge(obs, obs)["kge"] == pytest.approx(1)
    assert stats.pbias(obs, obs * 1.1) == pytest.approx(10)


def test_tost_equivalence():
    rng = np.random.default_rng(2)
    x = rng.uniform(5, 50, 10)
    near = stats.tost_log_ratio(x * rng.normal(1.02, 0.02, 10), x, margin=0.10)
    far = stats.tost_log_ratio(x * 1.5, x, margin=0.10)
    assert near["equivalent"] and not far["equivalent"]
    assert stats.tost_log_ratio(x[:2], x[:2]) == {"n_blocks": 2}


def test_water_year_and_block_bootstrap():
    idx = pd.date_range("2014-10-01", "2017-09-30", freq="D", tz="UTC")
    assert set(stats.water_year(idx)) == {2015, 2016, 2017}
    j = pd.DataFrame({"y": np.arange(len(idx)) + 1.0, "x": np.arange(len(idx)) + 1.0}, index=idx)
    b = stats.block_bootstrap(j, lambda d: {"n": len(d)}, n=20)
    assert len(b) == 20 and b.n.between(365 * 3 - 2, 366 * 3 + 1).all()


def test_summarize_keys():
    idx = pd.date_range("2015-01-01", periods=500, freq="h")
    x = pd.Series(np.exp(np.sin(np.arange(500) / 20)) + 1, index=idx)
    s = stats.summarize(x * 1.1, x)
    assert s["n"] == 500
    assert s["bias_ratio"] == pytest.approx(1.1)
    for k in ("ccc", "r", "cb", "deming_b", "theil_b", "kge", "nse", "log_nse", "within_25pct"):
        assert k in s
