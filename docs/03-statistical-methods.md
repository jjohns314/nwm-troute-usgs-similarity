# 3. Statistical methods

The question is not "do the two series go up and down together?" (correlation
answers that) but "**could one stand in for the other?**". That is a
*method-comparison* question, the same one a lab asks when it checks a new
instrument against an old one. The tools below come from that field, plus the
usual hydrology skill scores. All of them are in
[`src/similarity/stats.py`](../src/similarity/stats.py).

## Work on log flows

Streamflow errors grow with flow: being 10 m³/s off matters at 20 m³/s and is
noise at 2,000 m³/s. Taking log10 of both series turns "10% high" into the
same distance (log10 1.1 = 0.041) at every flow, so one set of limits fits all
flows and a few big floods do not dominate. Every agreement statistic here is
computed on log10 flows; results are turned back into ratios (×1.10 = 10%
high) for reading. Zero or negative flows are dropped (rare at these gages).

Conventions: `x` is the reference (USGS, or NWM when checking t-route
against NWM), `y` is the series being tested.

## Bland–Altman: how far apart, and how often

For every day (or hour) take the difference `d = log y − log x` and plot it
against the average of the two. Then draw three lines:

- **bias** = mean of d. As a ratio, 10^bias is how much higher y runs on a
  typical day.
- **95% limits of agreement** = bias ± 1.96 × SD(d). 95% of days fall
  between these two ratios.

How to read it: the bias line tells you the systematic offset; the width
between the limits tells you how much a single day can be trusted. If the
cloud tilts, the error depends on flow size (for example low flows too high,
high flows too low). If the limits are narrower than the error you can accept
for your use, the two methods are interchangeable for that use.

Why not just correlation: two series can correlate at 0.99 while one is
always twice the other. Bland–Altman shows that offset directly.

## Lin's concordance correlation coefficient (CCC)

CCC measures how close the points sit to the **1:1 line**, not to any line:

CCC = 2·cov(x, y) / (var x + var y + (mean x − mean y)²)

It splits into two factors, **CCC = r × C_b**:

- **r** (Pearson correlation): precision, how tightly points hug *some*
  straight line.
- **C_b** (bias-correction factor, 0 to 1): accuracy, how close that line is
  to 1:1. It drops when the means differ or the spreads differ.

So a low CCC can be diagnosed: low r means scatter (timing, noise); low C_b
means a systematic offset or a wrong amplitude. Rough guide on log flows:
above 0.9 is close agreement, 0.8–0.9 good, below 0.7 a real disagreement.

## Regression against 1:1: OLS, Deming, Theil–Sen

Fitting log y = a + b·log x tells you *how* the series differ: b < 1 means
y swings less than x (high flows too low or low flows too high), b > 1 the
opposite.

- **OLS** (ordinary least squares) assumes x is exact. When x also has error
  (USGS ratings do, and model output is not "truth" either), OLS slopes are
  pulled toward 0. This is *regression dilution*, and it would make a perfect
  model look like it under-predicts floods.
- **Deming regression** allows error in both. λ is the ratio of the two error
  variances; λ = 1 (used here) treats both as equally uncertain and gives the
  orthogonal fit. b = 1 and a = 0 means no proportional or constant error.
- **Theil–Sen** is the median of all pairwise slopes, robust to outliers. It
  is O(n²), so long records are subsampled to 3,000 points.

Showing all three against the 1:1 line makes the dilution visible (OLS
flattest) and keeps one outlier from driving the answer.

## Hydrology skill scores (linear flows)

Reported for continuity with the hydrology literature:

- **NSE** (Nash–Sutcliffe): 1 − squared error / variance of observations.
  1 is perfect, 0 is no better than the observed mean. Dominated by floods.
  `log_nse` is the same on log flows.
- **KGE** (Kling–Gupta): combines correlation r, variability ratio α
  (SD ratio) and bias ratio β (mean ratio): 1 − √((r−1)² + (α−1)² + (β−1)²).
- **PBIAS**: percent difference in total volume.
- **within_25pct**: share of days where y is within ×0.8–×1.25 of x.

## Uncertainty: the data are not independent days

Daily flows are strongly autocorrelated: a wet week is seven "agreeing" days
that carry the information of about one. Treating 16,000 days as 16,000
independent points gives confidence intervals that are far too narrow.

- **Water-year block bootstrap.** Resample whole water years (Oct–Sep) with
  replacement and recompute the statistic; the spread of the results is the
  uncertainty. Water years are long enough that one year's errors barely leak
  into the next. Used for bias, CCC and the Deming slope.
- **Cluster bootstrap by gage.** When pooling gages over a short window (the
  18-hour event), resample whole gages instead.
- When several gages are pooled over many years (long-run comparison),
  resample water years and keep every gage of a picked year together, which
  keeps the cross-gage correlation.

## Equivalence testing (TOST): proving "similar"

A standard test can only fail to find a difference, and "no significant
difference" from a noisy short record proves nothing. Equivalence testing
flips the burden: you state a margin you would accept as "the same" and test
whether the difference is *inside* it.

**TOST** (two one-sided tests, Schuirmann 1987): with water-year mean flows as
the units, test whether the mean log ratio y/x is above −margin and below
+margin. Equivalence is shown when both tests reject at α = 0.05, which is the
same as the 90% confidence interval of the ratio lying entirely inside the
margin. Margins used: ±20% (in log terms, ×0.83 to ×1.2) for model vs USGS,
±5% for t-route vs NWM, which share forcing and physics. The margin is a
choice; state it with the result.

docs/06-similarity-criteria.md turns this into the decision rule used for
every comparison: the same test applied to water-year volume and to the
typical ratio at high, mid and low flow, with margins justified from USGS
record uncertainty.

## Which comparisons answer which question

| Question | Comparison | Main evidence |
|---|---|---|
| Does t-route reproduce the NWM? | t-route vs NWM retrospective, same forcing, every hour | Bland–Altman limits within a few %, CCC ≈ 1, TOST within ±5% |
| Is t-route as close to USGS as the NWM is? | (t-route vs USGS) − (NWM vs USGS) on the same days | Bootstrap interval of the CCC difference straddles 0 |
| Are model and gage interchangeable? | model vs USGS | Bland–Altman limits, CCC = r × C_b, Deming slope, TOST on annual volume |
