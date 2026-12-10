# 6. What "statistically similar" means here

The statistics in docs/03-statistical-methods.md describe agreement; none of
them by itself says "similar" or "not similar". This page fixes that: one
decision rule, written down before the long run, applied the same way to
every comparison. Code: `src/similarity/criteria.py`. Applied to the
retrospective by `scripts/analysis/similarity_verdict.py` and to the long run
by `scripts/longrun/compare_longrun.py`.

## The rule

A tested series (a model) is **similar** to a reference (USGS, or the NWM)
at a gage when four ratios are all shown to be inside a margin:

| Test | What is compared | Model vs USGS margin | t-route vs NWM margin |
|---|---|---|---|
| volume | water-year mean flow (years with ≥ 330 days) | ±20% | ±5% |
| high flow | typical ratio on the 10% highest-flow days | ±20% | ±5% |
| mid flow | typical ratio on days between the 10% and 70% exceedance | ±20% | ±5% |
| low flow | typical ratio on the 30% lowest-flow days | ±50% | ±5% |

"Typical ratio" is the geometric mean of model/reference over those days
(the mean of the log difference, as in Bland–Altman). "±20%" means a ratio
between 1/1.2 = 0.83 and 1.2.

"Shown to be inside" is an equivalence test (TOST at α = 0.05): the 90%
confidence interval of the ratio must lie wholly inside the margin. The
interval comes from resampling whole water years (volume: a t-interval on the
water-year log ratios). A regime whose days fall in fewer than 3 water years
gets "insufficient data" rather than an interval: resampling one or two years
cannot show its uncertainty. The volume test counts zero-flow days (water a
model puts into a dry channel is real error); the regime tests, which work on
log ratios, use only days when both flows are positive. Each test comes out one of three ways:

| Result | 90% interval | Meaning |
|---|---|---|
| equivalent | entirely inside the margin | shown to agree within the margin |
| different | entirely outside the margin | shown to differ by more than the margin |
| inconclusive | crosses a margin edge | the record cannot decide at this margin |

and the gage verdict is **similar** (all four equivalent), **not similar**
(any test different) or **inconclusive**. "Inconclusive" is not "similar": not
being able to show a difference is not evidence of agreement.

## Why these margins

The margins come from how well the reference itself is known, so that "similar"
means "agrees as well as the measurement allows":

- **Model vs USGS.** USGS discharge comes from a rating curve, and the error
  of the published value is typically 10–20% at medium and high flows and
  50–100% or more at low flows (McMillan, Krueger & Freer 2012,
  *Hydrological Processes* 26:4078–4111, a review of streamflow-record
  uncertainty). The rule uses the upper end, 20%, at medium and high flows,
  where a model cannot be asked to beat the record, and the lower end, 50%,
  at low flows.
- **t-route vs NWM.** Same forcing, same network, same Muskingum–Cunge
  physics, so the only differences should be numerical and set-up details.
  5% everywhere is meant to be tight enough that a set-up error (wrong lateral
  inflow, a missing lake) shows, and loose enough for solver differences. It
  is a judgement, not a measured number; the first long run will show how
  close t-route and the NWM actually come at the gages not below Lake Purdy.

The margins are parameters (`criteria.MODEL_VS_OBS`, `criteria.MODEL_VS_MODEL`);
if your committee prefers others, change them there and every table and
figure follows.

## Why flow regimes, not one overall number

One overall ratio or CCC can hide errors that cancel. On the upper Cahaba
mainstem the NWM is ×3–16 too high at low flow and ×0.75–0.92 at high flow,
yet the annual volume is within ±12%. Splitting by regime shows where a model is right and
where it is not. Regimes are the hydrology convention (as in Yilmaz, Gupta &
Wagener 2008, *Water Resources Research* 44:W09417, flow-duration-curve
signatures): the top 10% of days, the middle 10–70%, and the bottom 30%.

**A day's regime is set by the pair's geometric mean, not by USGS alone.**
Picking the days on which USGS is high also picks the days on which USGS
happens to be above the model (regression to the mean), so a model with only a
timing error looks biased low at high flow and high at low flow. Tested
directly: using USGS shifted by one day as the "model", regimes taken from USGS
give a high-flow ratio of ×0.59–0.77 at the outlets; regimes from the pair's
mean give ×1.00. This is the same reason Bland–Altman plots the difference
against the average of the two methods. `tests/test_criteria.py` checks this.

## USGS data quality

Only **Approved** USGS values without an estimated, equipment, maintenance,
ice, backwater or unavailable qualifier are used
(`data.load_usgs(..., quality="approved")`, the default in every analysis of
past years). `REVISED` and `ZEROFLOW` values are kept: they are reviewed
values. The 2026-04-30 event analyses use `quality="unflagged"` (flagged
values dropped, provisional kept), since every 2026 value is still
provisional. For the daily record this drops 9,030 of 235,644 gage-days
(3.8%): 4,687 provisional, the rest estimated or equipment-affected. Pass
`quality="all"` to include them. Dropping them changes the retrospective
results only in the third decimal (median daily CCC 0.837 → 0.838).

## Gages that share water are not independent

Ten of the gages are on the Cahaba mainstem, one river, and Centreville has
16 gages upstream of it. Counting each gage as a separate success overstates the
evidence. `data.gage_nesting()` follows the RouteLink downstream from each gage
and sorts them into three groups:

| Group | Gages | Independent? |
|---|---|---|
| outlet | the 3 basin outlets (Centreville, Jones, Clanton) | yes, separate basins |
| headwater | the 4 other gages with no gage upstream (one has no daily record) | yes, no shared area with each other |
| nested | the other 12 | no: each shares area with a gage above or below |

Verdict counts are reported per group, and the headline uses only outlets and
headwaters. Nested gages are still shown: they locate where along a river an
error starts.

## Supporting statistics (not part of the verdict)

Reported in the same tables, for describing and diagnosing:

- CCC, r, KGE (day-to-day agreement; no accepted pass mark exists, so they do
  not decide similarity).
- Flow-duration-curve ratios at 1, 5, 10, 25, 50, 75, 90, 95 and 99%
  exceedance (`fdc_ratio_Q*`): the model's flow at that exceedance over the
  reference's. These ignore timing entirely.
- Annual peaks: median ratio of the annual-maximum daily flows, median
  absolute difference in their dates, and the share of years both peak on
  the same day.

## Result: NWM v3.0 retrospective vs USGS (daily, approved values)

[similarity_retro_vs_usgs.md](../results/similarity_retro_vs_usgs.md) ·
[CSV](../results/tables/similarity_retro_vs_usgs.csv)

![Similarity by flow regime](../results/figures/similarity_regimes_retro.png)

| Group | Similar | Inconclusive | Not similar |
|---|---|---|---|
| outlet (3) | Cahaba at Centreville | Mulberry at Jones | Walnut above Clanton |
| headwater (3 with data) | none | Little Cahaba below Leeds, Cahaba Valley Creek | Shades Creek at Elder St |
| nested (12) | Little Cahaba nr Jefferson Park | Cahaba nr Whites Chapel | 10 |

- **Cahaba at Centreville passes all four tests**: volume ×0.93, high ×0.98,
  mid ×0.93, low ×1.25 (within its ±50%). It is the one outlet where the NWM
  retrospective is statistically similar to USGS by this rule.
- **Mulberry** is equivalent at high and low flow, but its volume (×0.84) and
  mid-flow (×0.79) intervals cross the 20% line: about 16–21% low, too close
  to the margin to call.
- **Walnut** fails at mid (×1.37) and low (×2.20) flow: baseflow is too high.
- **Upper Cahaba mainstem** (Cahaba Heights, Hoover, Acton, Helena): volume
  equivalent, high flow slightly low or equivalent, low flow ×3–16 too high.
  (Zero-flow days count in the volume test; they matter at Trussville,
  where USGS reports zero flow on 398 of the compared days.)
  The flow-duration curves show the NWM at Cahaba Heights and Hoover never
  drops below about 2 m³/s, where USGS drops below 0.1 m³/s:

![Flow-duration curves](../results/figures/fdc_retro.png)

- **Little Cahaba at Cahaba Beach Rd (02423414)**, below Lake Purdy: high-flow
  ratio ×0.44 and annual peaks ×0.28, timing off by a median 33 days. The
  NWM's unmanaged lake does not reproduce the reservoir's operation.

## What this rule does not cover

- **Timing.** A model that is right in every regime but a day late passes.
  Timing shows up in CCC/r and in the peak-date statistics; if timing matters
  for your question, add a test on peak dates.
- **Rating-curve uncertainty per gage.** The margins use literature ranges,
  not each gage's own rating-curve error, which USGS does not publish with
  the data. With per-gage uncertainty the margin could be set gage by gage.
- **Multiple testing.** Four tests at each of 19 gages; with α = 0.05 per test,
  an occasional "equivalent" on a borderline gage is expected by chance. The
  per-group counts and the figure are meant to be read as a pattern, not as
  76 separate decisions.
