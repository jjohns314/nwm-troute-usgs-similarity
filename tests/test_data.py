import pandas as pd

from similarity.data import daily_mean, utc


def test_utc_accepts_naive_and_aware():
    assert utc("2015-01-01") == pd.Timestamp("2015-01-01T00:00Z")
    assert utc("2015-01-01T06:00-06:00") == pd.Timestamp("2015-01-01T12:00Z")
    assert utc(pd.Timestamp("2015-01-01T00:00Z")).tzname() == "UTC"


def test_daily_mean_uses_local_days():
    # 48 hours of 1.0 then 2.0 per UTC day: the local (UTC-6) day straddles them
    idx = pd.date_range("2015-01-01T00:00Z", periods=72, freq="h")
    v = pd.DataFrame({"a": [1.0] * 24 + [2.0] * 24 + [3.0] * 24}, index=idx)
    d = daily_mean(v)
    # local day 2015-01-01 = UTC 06:00 Jan 1 .. 05:00 Jan 2: 18 h of 1 and 6 h of 2
    assert d.loc["2015-01-01", "a"] == (18 * 1 + 6 * 2) / 24
    # first local day (Dec 31) has only 6 hours -> NaN
    assert d["a"].isna().iloc[0]
