"""The decision rule for "statistically similar" (docs/06-similarity-criteria.md).

A tested series y is similar to a reference x at a gage when, on daily flows:

  1. volume: the mean ratio of water-year mean flows, and
  2. high / mid / low flow: the typical (geometric-mean) ratio of y to x on
     days in each flow regime, where a day's regime is set by the pair's
     geometric mean sqrt(x*y), not by x alone

are all *equivalent*: the 90% confidence interval of the ratio lies inside the
margin. That is a two-one-sided-tests (TOST) equivalence test at alpha = 0.05.
Each test comes out:

  equivalent    90% CI inside  [1/(1+m), 1+m]
  different     90% CI entirely outside it
  inconclusive  otherwise (the record cannot decide at this margin)

and the gage verdict is "similar" (all four equivalent), "not similar" (any
different) or "inconclusive".

Margins come from how well the reference itself is known. For a model against
USGS they follow typical streamflow-record uncertainty (McMillan, Krueger &
Freer 2012, Hydrological Processes 26:4078-4111: roughly 10-20% at medium and
high flows, 50-100% at low flows), taking the upper end at medium/high flows
and the lower end at low flows. Between two models with the same forcing and
physics (t-route vs NWM) the margin is 5% everywhere.

Why the pair's mean and not the reference: choosing days where x is high
selects days where x happens to exceed y too (regression to the mean), so a
model with only a timing error looks biased low at high flow and high at low
flow. With USGS shifted by one day as the "model" and regimes taken from USGS,
the high-flow ratio at the outlets comes out x0.59-0.77; with regimes from the
pair's mean it is x1.00. This is the same reason Bland-Altman plots the
difference against the average of the two methods.

CCC, KGE, NSE and Bland-Altman limits are reported alongside but do not enter
the verdict: they describe day-to-day agreement, for which no accepted
threshold exists.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from . import stats


@dataclass(frozen=True)
class Margins:
    volume: float
    high: float
    mid: float
    low: float


MODEL_VS_OBS = Margins(volume=0.20, high=0.20, mid=0.20, low=0.50)
MODEL_VS_MODEL = Margins(volume=0.05, high=0.05, mid=0.05, low=0.05)

# flow regimes by exceedance probability of the pair's geometric mean
REGIMES = (("high", 0, 10), ("mid", 10, 70), ("low", 70, 100))
TESTS = ("volume", "high", "mid", "low")
FDC_EXCEEDANCE = (1, 5, 10, 25, 50, 75, 90, 95, 99)


def regime_labels(x: pd.Series) -> np.ndarray:
    """'high' (top 10% of days), 'mid' (next 60%) or 'low' (bottom 30%) for each value of x."""
    pct = pd.Series(np.asarray(x, float)).rank(pct=True, method="average").to_numpy()
    lab = np.full(len(pct), "mid", dtype=object)
    lab[pct > 0.9] = "high"
    lab[pct <= 0.3] = "low"
    return lab


def classify(ci_lo: float, ci_hi: float, margin: float) -> str:
    lo_b, hi_b = 1 / (1 + margin), 1 + margin
    if not (np.isfinite(ci_lo) and np.isfinite(ci_hi)):
        return "insufficient data"
    if ci_lo >= lo_b and ci_hi <= hi_b:
        return "equivalent"
    if ci_hi < lo_b or ci_lo > hi_b:
        return "different"
    return "inconclusive"


def _regime_bootstrap(d: np.ndarray, lab: np.ndarray, wy: np.ndarray, n: int, seed: int) -> dict:
    """Geometric-mean ratio per regime and its 90% water-year bootstrap interval.

    d = log10(y) - log10(x). Sums and counts per (water year, regime) are
    precomputed, so each replicate only resamples years. A regime whose days
    fall in fewer than 3 water years gets no interval ("insufficient data"),
    since resampling one or two years cannot show its uncertainty.
    """
    years = np.unique(wy)
    yi = np.searchsorted(years, wy)
    out = {}
    rng = np.random.default_rng(seed)
    picks = rng.integers(len(years), size=(n, len(years)))
    for name, *_ in REGIMES:
        m = lab == name
        sums = np.bincount(yi[m], weights=d[m], minlength=len(years))
        cnts = np.bincount(yi[m], minlength=len(years)).astype(float)
        if cnts.sum() == 0:
            out[name] = (np.nan, np.nan, np.nan, 0)
            continue
        est = sums.sum() / cnts.sum()
        bs = sums[picks].sum(axis=1) / np.where(cnts[picks].sum(axis=1) > 0, cnts[picks].sum(axis=1), np.nan)
        lo, hi = np.nanpercentile(bs, [5, 95]) if (cnts > 0).sum() >= 3 else (np.nan, np.nan)
        out[name] = (10**est, 10**lo, 10**hi, int(cnts.sum()))
    return out


def evaluate(y: pd.Series, x: pd.Series, margins: Margins = MODEL_VS_OBS, n_boot: int = 1000,
             seed: int = 0, min_wy_days: int = 330) -> dict:
    """Apply the four equivalence tests to daily series y (tested) and x (reference).

    The volume test uses every shared day, zero flows included (water a model
    puts in a dry channel counts). The regime tests use log ratios, so they
    use only days where both flows are positive.
    """
    j_all = stats.pair(y, x, positive=False)
    j = stats.pair(y, x)
    out: dict = {"n_days": len(j), "n_days_zero_flow": int(len(j_all) - len(j))}
    if len(j) < 30:
        out["verdict"] = "insufficient data"
        return out
    wy = stats.water_year(j.index)
    out["n_wy"] = int(len(np.unique(wy)))
    d = np.log10(j.y.to_numpy()) - np.log10(j.x.to_numpy())
    lab = regime_labels(np.sqrt(j.x * j.y))

    # 1. volume: water-year means of complete-enough years, zero-flow days included
    wy_all = stats.water_year(j_all.index)
    counts = pd.Series(wy_all).value_counts()
    full = np.isin(wy_all, counts[counts >= min_wy_days].index)
    ann = j_all[full].groupby(wy_all[full]).mean()
    t = stats.tost_log_ratio(ann.y.values, ann.x.values, margin=margins.volume)
    out["volume_n_wy"] = t["n_blocks"]
    out["volume_ratio"] = t.get("mean_ratio", np.nan)
    out["volume_ci90_lo"], out["volume_ci90_hi"] = t.get("ci90_lo", np.nan), t.get("ci90_hi", np.nan)

    # 2-4. typical ratio in each flow regime
    for name, (est, lo, hi, n) in _regime_bootstrap(d, lab, wy, n_boot, seed).items():
        out[f"{name}_n_days"] = n
        out[f"{name}_ratio"], out[f"{name}_ci90_lo"], out[f"{name}_ci90_hi"] = est, lo, hi

    results = {}
    for test in TESTS:
        m = getattr(margins, test)
        out[f"{test}_margin"] = m
        results[test] = classify(out[f"{test}_ci90_lo"], out[f"{test}_ci90_hi"], m)
        out[f"{test}_result"] = results[test]
    if all(r == "equivalent" for r in results.values()):
        out["verdict"] = "similar"
    elif any(r == "different" for r in results.values()):
        out["verdict"] = "not similar"
    elif any(r == "insufficient data" for r in results.values()):
        out["verdict"] = "insufficient data"
    else:
        out["verdict"] = "inconclusive"
    out["not_equivalent"] = ",".join(k for k, r in results.items() if r != "equivalent")

    # supporting, not part of the verdict
    lx, ly = np.log10(j.x.to_numpy()), np.log10(j.y.to_numpy())
    c = stats.ccc(lx, ly)
    out.update({"ccc_log": c["ccc"], "r_log": c["r"], "kge": stats.kge(j.x.values, j.y.values)["kge"]})
    out.update(fdc_ratios(j.y, j.x))
    out.update(annual_peaks(j.y, j.x, min_wy_days))
    return out


def fdc_ratios(y: pd.Series, x: pd.Series) -> dict:
    """Flow-duration-curve ratio y/x at fixed exceedance probabilities (timing-free)."""
    out = {}
    for e in FDC_EXCEEDANCE:
        q = 1 - e / 100
        out[f"fdc_ratio_Q{e}"] = float(np.quantile(y, q) / np.quantile(x, q))
    return out


def annual_peaks(y: pd.Series, x: pd.Series, min_wy_days: int = 330) -> dict:
    """Annual-maximum daily flow: median ratio y/x and median |timing difference| (days)."""
    j = pd.concat([y.rename("y"), x.rename("x")], axis=1).dropna()
    wy = stats.water_year(j.index)
    ratios, lags = [], []
    for _, g in j.groupby(wy):
        if len(g) < min_wy_days:
            continue
        ratios.append(g.y.max() / g.x.max())
        lags.append(abs((g.y.idxmax() - g.x.idxmax()).days))
    if not ratios:
        return {"peak_n_wy": 0}
    return {"peak_n_wy": len(ratios), "peak_ratio_median": float(np.median(ratios)),
            "peak_timing_abs_days_median": float(np.median(lags)),
            "peak_same_day_frac": float(np.mean(np.array(lags) == 0))}


def margins_dict(m: Margins) -> dict:
    return asdict(m)
