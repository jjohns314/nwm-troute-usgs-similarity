import numpy as np
import pandas as pd

from similarity import criteria


def _series(n_years=8, seed=0):
    idx = pd.date_range("2010-10-01", periods=365 * n_years, freq="D")
    rng = np.random.default_rng(seed)
    z = np.convolve(rng.normal(size=len(idx) + 30), np.ones(30) / 30, "valid")[: len(idx)]
    return pd.Series(10 ** (1 + 3 * z + 0.3 * np.sin(np.arange(len(idx)) * 2 * np.pi / 365)), idx)


def test_identical_series_are_similar():
    x = _series()
    r = criteria.evaluate(x * 1.02, x, criteria.MODEL_VS_OBS, n_boot=200)
    assert r["verdict"] == "similar"
    for t in criteria.TESTS:
        assert abs(r[f"{t}_ratio"] - 1.02) < 0.01


def test_timing_error_alone_is_not_a_regime_bias():
    x = _series()
    y = x.shift(1).bfill()
    r = criteria.evaluate(y, x, criteria.MODEL_VS_OBS, n_boot=200)
    for t in ("high", "mid", "low"):
        assert abs(r[f"{t}_ratio"] - 1) < 0.03, (t, r[f"{t}_ratio"])


def test_low_flow_bias_is_found():
    x = _series()
    y = x.where(x > x.quantile(0.3), x * 3)
    r = criteria.evaluate(y, x, criteria.MODEL_VS_OBS, n_boot=200)
    assert r["low_result"] == "different"
    assert r["high_result"] == "equivalent"
    assert r["verdict"] == "not similar"


def test_classify():
    assert criteria.classify(0.9, 1.1, 0.2) == "equivalent"
    assert criteria.classify(0.9, 1.3, 0.2) == "inconclusive"
    assert criteria.classify(1.3, 1.5, 0.2) == "different"
    assert criteria.classify(np.nan, 1.1, 0.2) == "insufficient data"


def test_identical_series_are_similar_exactly():
    x = _series()
    r = criteria.evaluate(x.copy(), x, criteria.MODEL_VS_MODEL, n_boot=200)
    assert r["verdict"] == "similar"
    assert r["volume_ci90_lo"] == r["volume_ci90_hi"] == 1


def test_volume_counts_water_on_zero_flow_days():
    x = _series()
    y = x.copy()
    dry = x.index.day_of_year.isin(range(200, 300))      # 100 dry days a year
    x[dry], y[dry] = 0.0, 5.0
    r = criteria.evaluate(y, x, criteria.MODEL_VS_OBS, n_boot=200)
    true = (y.groupby(x.index.year).mean() / x.groupby(x.index.year).mean()).mean()
    assert r["volume_n_wy"] >= 7
    assert r["volume_ratio"] > 1.05 and abs(r["volume_ratio"] / true - 1) < 0.05
    assert r["n_days_zero_flow"] > 0


def test_regime_in_one_year_has_no_interval():
    x = _series()
    x[(x.index >= "2014-10-01") & (x.index < "2015-09-01")] *= 1e4    # every high-flow day in WY2015
    r = criteria.evaluate(x * 1.25, x, criteria.MODEL_VS_OBS, n_boot=200)
    assert r["high_result"] == "insufficient data"


def test_regime_split_is_exact():
    lab = criteria.regime_labels(pd.Series(np.arange(2920.0)))
    assert (lab == "high").sum() == 292 and (lab == "low").sum() == 876
