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
