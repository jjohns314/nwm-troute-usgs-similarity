"""Agreement statistics for paired streamflow series.

Everything that compares two series works on log10 flows unless noted, because
streamflow errors scale with flow size (see docs/03-statistical-methods.md).

Conventions: `x` is the reference (USGS, or NWM when checking t-route against
NWM), `y` is the series being tested.
"""

from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd


# --------------------------------------------------------------------------- #
# pairing helpers
# --------------------------------------------------------------------------- #
def pair(y: pd.Series, x: pd.Series, positive: bool = True) -> pd.DataFrame:
    """Align two series on their index; drop missing (and non-positive) pairs.

    Returns a DataFrame with columns `y` and `x`.
    """
    j = pd.concat([y.rename("y"), x.rename("x")], axis=1, sort=True).dropna()
    if positive:
        j = j[(j.y > 0) & (j.x > 0)]
    return j


def water_year(index: pd.DatetimeIndex) -> np.ndarray:
    """US water year: Oct 1 of year N-1 to Sep 30 of year N is water year N."""
    return np.asarray(index.year + (index.month >= 10))


# --------------------------------------------------------------------------- #
# method-comparison statistics (log space)
# --------------------------------------------------------------------------- #
def bland_altman(x: np.ndarray, y: np.ndarray) -> dict:
    """Bias and 95% limits of agreement of d = y - x (pass log10 values).

    Ratios (10**value) are returned as well: bias_ratio 0.9 means y runs 10% low.
    """
    d = np.asarray(y) - np.asarray(x)
    bias, sd = d.mean(), d.std(ddof=1)
    lo, hi = bias - 1.96 * sd, bias + 1.96 * sd
    return {"bias": bias, "sd": sd, "loa_lo": lo, "loa_hi": hi,
            "bias_ratio": 10**bias, "loa_lo_ratio": 10**lo, "loa_hi_ratio": 10**hi}


def ccc(x: np.ndarray, y: np.ndarray) -> dict:
    """Lin's concordance correlation coefficient, split as CCC = r * Cb."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    sxx, syy = x.var(), y.var()
    sxy = ((x - x.mean()) * (y - y.mean())).mean()
    r = sxy / np.sqrt(sxx * syy)
    c = 2 * sxy / (sxx + syy + (x.mean() - y.mean()) ** 2)
    return {"ccc": c, "r": r, "cb": c / r}


def ols(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Ordinary least squares of y on x: (intercept, slope)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    b = ((x - x.mean()) * (y - y.mean())).sum() / ((x - x.mean()) ** 2).sum()
    return y.mean() - b * x.mean(), b


def deming(x: np.ndarray, y: np.ndarray, lam: float = 1.0) -> tuple[float, float]:
    """Deming regression (errors in both variables): (intercept, slope).

    lam = (error variance of y) / (error variance of x). lam = 1 is orthogonal
    regression; as lam grows the fit approaches OLS of y on x.
    """
    x, y = np.asarray(x, float), np.asarray(y, float)
    sxx, syy = x.var(), y.var()
    sxy = ((x - x.mean()) * (y - y.mean())).mean()
    b = (syy - lam * sxx + np.sqrt((syy - lam * sxx) ** 2 + 4 * lam * sxy**2)) / (2 * sxy)
    return y.mean() - b * x.mean(), b


def theil_sen(x: np.ndarray, y: np.ndarray, max_n: int = 3000, seed: int = 0) -> tuple[float, float]:
    """Theil-Sen regression (median of pairwise slopes): (intercept, slope).

    Pairwise slopes are O(n^2), so long series are randomly subsampled to max_n.
    """
    from scipy.stats import theilslopes

    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(x) > max_n:
        i = np.random.default_rng(seed).choice(len(x), size=max_n, replace=False)
        x, y = x[i], y[i]
    slope, intercept, *_ = theilslopes(y, x)
    return intercept, slope


# --------------------------------------------------------------------------- #
# hydrologic skill scores (linear space)
# --------------------------------------------------------------------------- #
def nse(obs: np.ndarray, sim: np.ndarray) -> float:
    obs, sim = np.asarray(obs, float), np.asarray(sim, float)
    return 1 - ((sim - obs) ** 2).sum() / ((obs - obs.mean()) ** 2).sum()


def kge(obs: np.ndarray, sim: np.ndarray) -> dict:
    """Kling-Gupta efficiency (Gupta et al. 2009) and its three parts."""
    obs, sim = np.asarray(obs, float), np.asarray(sim, float)
    r = np.corrcoef(obs, sim)[0, 1]
    alpha = sim.std() / obs.std()
    beta = sim.mean() / obs.mean()
    return {"kge": 1 - np.sqrt((r - 1) ** 2 + (alpha - 1) ** 2 + (beta - 1) ** 2),
            "kge_r": r, "kge_alpha": alpha, "kge_beta": beta}


def pbias(obs: np.ndarray, sim: np.ndarray) -> float:
    """Percent bias, positive when sim is high."""
    obs, sim = np.asarray(obs, float), np.asarray(sim, float)
    return 100 * (sim.sum() - obs.sum()) / obs.sum()


# --------------------------------------------------------------------------- #
# one-call summary
# --------------------------------------------------------------------------- #
def summarize(y: pd.Series, x: pd.Series, lam: float = 1.0) -> dict:
    """All agreement statistics for y (tested) against x (reference)."""
    j = pair(y, x)
    if len(j) < 10:
        return {"n": len(j)}
    lx, ly = np.log10(j.x.values), np.log10(j.y.values)
    out = {"n": len(j), "start": j.index.min(), "end": j.index.max(),
           "x_mean": j.x.mean(), "y_mean": j.y.mean()}
    out.update(bland_altman(lx, ly))
    out.update(ccc(lx, ly))
    out["deming_a"], out["deming_b"] = deming(lx, ly, lam)
    out["ols_a"], out["ols_b"] = ols(lx, ly)
    out["theil_a"], out["theil_b"] = theil_sen(lx, ly)
    out["nse"] = nse(j.x.values, j.y.values)
    out["log_nse"] = nse(lx, ly)
    out.update(kge(j.x.values, j.y.values))
    out["pbias"] = pbias(j.x.values, j.y.values)
    out["within_25pct"] = float(np.mean((j.y / j.x).between(0.8, 1.25)))
    return out


# --------------------------------------------------------------------------- #
# uncertainty: block bootstrap and equivalence testing
# --------------------------------------------------------------------------- #
def block_bootstrap(j: pd.DataFrame, func: Callable[[pd.DataFrame], dict],
                    n: int = 500, seed: int = 42, block: str = "wy") -> pd.DataFrame:
    """Resample whole blocks (default: water years) with replacement.

    `j` needs a DatetimeIndex (for block="wy") or a column named `block`.
    Returns one row of func(...) output per replicate.
    """
    rng = np.random.default_rng(seed)
    keys = water_year(j.index) if block == "wy" else j[block].values
    groups = [g for _, g in j.groupby(keys)]
    rows = []
    for _ in range(n):
        pick = rng.integers(len(groups), size=len(groups))
        rows.append(func(pd.concat([groups[i] for i in pick])))
    return pd.DataFrame(rows)


def tost_log_ratio(y_blocks: np.ndarray, x_blocks: np.ndarray, margin: float = 0.20,
                   alpha: float = 0.05) -> dict:
    """Two one-sided tests (Schuirmann 1987) for equivalence of block means.

    Tests whether the mean log ratio of y to x (e.g. annual mean flows) lies
    within +/- margin, symmetric in log space: margin 0.20 means between
    1/1.2 = 0.83x and 1.2x. Blocks should be long enough to be roughly
    independent (water years are the usual choice).
    """
    from scipy import stats

    with np.errstate(divide="ignore", invalid="ignore"):
        d = np.log(np.asarray(y_blocks, float) / np.asarray(x_blocks, float))
    d = d[np.isfinite(d)]
    n = len(d)
    if n < 3:
        return {"n_blocks": n}
    m, se = d.mean(), d.std(ddof=1) / np.sqrt(n)
    delta = np.log(1 + margin)
    if se <= 1e-12 * max(1.0, abs(m)):
        # every block has the same ratio: the interval is that ratio
        ci = (m, m)
        p = 0.0 if abs(m) < delta else 1.0
    else:
        t_lo, t_hi = (m + delta) / se, (m - delta) / se
        p_lo = 1 - stats.t.cdf(t_lo, n - 1)   # H0: mean <= -delta
        p_hi = stats.t.cdf(t_hi, n - 1)       # H0: mean >= +delta
        ci = stats.t.interval(1 - 2 * alpha, n - 1, loc=m, scale=se)
        p = max(p_lo, p_hi)
    return {"n_blocks": n, "mean_ratio": float(np.exp(m)),
            "ci90_lo": float(np.exp(ci[0])), "ci90_hi": float(np.exp(ci[1])),
            "margin": margin, "p_tost": float(p), "equivalent": bool(p < alpha)}
