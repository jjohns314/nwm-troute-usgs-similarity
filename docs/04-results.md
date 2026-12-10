# 4. Results so far

## A. NWM v3.0 retrospective vs USGS, 1979–2023

Script: `scripts/analysis/retro_vs_usgs.py`. Full table (every statistic, 19
gages, daily and hourly):
[retro_vs_usgs_all_gages.csv](../results/tables/retro_vs_usgs_all_gages.csv).
Intervals are water-year block bootstrap 95% intervals. USGS values are
Approved ones without estimated/equipment qualifiers (docs/06-similarity-criteria.md).
The formal similar / not-similar verdict, by flow regime, is in
[docs/06-similarity-criteria.md](06-similarity-criteria.md#result-nwm-v30-retrospective-vs-usgs-daily-approved-values).

![NWM retrospective vs USGS at the three outlets](../results/figures/retro_vs_usgs_outlets.png)

### The three outlets (daily)

| | Cahaba at Centreville | Mulberry at Jones | Walnut above Clanton |
|---|---|---|---|
| Days compared | 15,799 (WY1979–2023) | 15,598 | 2,911 (WY2015–2023) |
| Bias (typical day) | ×1.02 (0.99–1.05) | ×0.80 (0.75–0.86) | ×1.55 (1.49–1.64) |
| 95% limits of agreement | ×0.37 to ×2.83 | ×0.31 to ×2.09 | ×0.56 to ×4.28 |
| CCC = r × C_b | 0.854 = 0.860 × 0.994 | 0.837 = 0.864 × 0.969 | 0.836 = 0.916 × 0.912 |
| Deming slope (λ = 1) | 0.88 (0.85–0.90) | 1.10 (1.06–1.15) | 0.80 (0.77–0.84) |
| KGE / NSE | 0.82 / 0.71 | 0.84 / 0.82 | 0.76 / 0.77 |
| Water-year mean ratio (90% CI) | 0.93 (0.91–0.96) | 0.84 (0.79–0.90) | 1.21 (1.11–1.31) |
| Equivalent within ±20%? | yes | no | no |

Reading it:

- **Cahaba (2,660 km²)** is the closest: almost no bias on a typical day
  (C_b 0.99), annual volume 7% low and equivalent within ±20%. What keeps CCC
  at 0.85 is day-to-day scatter (r 0.86), and most of that is timing: **the
  NWM runs about a day late at Centreville.** Its correlation with USGS
  (log daily flow) is 0.86 on the same day but 0.91 when the NWM is shifted
  one day earlier. Mulberry, Walnut and West Blocton (the gage just upstream)
  match best on the same day, so the lag appears between West Blocton and
  Centreville; why has not been checked. The Deming slope below 1 says high flows run a little low
  relative to low flows.
- **Mulberry** is 20% low on a typical day and 16% low in volume. NHDPlus
  gives it 15% more drainage area than USGS (docs/02-checks.md), so the deficit
  per unit area is larger than it looks.
- **Walnut (92 km², 9 years of record)** is 55% high on a typical day; the
  Bland–Altman cloud shows the excess at low flow (baseflow too high).

### All gages

Over 18 gages with daily records the median CCC is 0.84 (0.34–0.90), median
r 0.89, median C_b 0.94, median KGE 0.78. Water-year mean flows are
equivalent to USGS within ±20% at 9 of 18 gages.

Two patterns stand out:

- **Upper Cahaba mainstem below Birmingham** (Cahaba Heights 02423425, Hoover
  02423496, Acton 02423500): typical-day bias ×3.0, ×2.5, ×1.8 and CCC
  0.46–0.65, yet annual volume within ±12% and equivalent within ±20%. The NWM
  carries too much water at low flow and about the right amount overall. That
  fits withdrawals or regulation that the NWM does not represent; it has not
  been checked against withdrawal records.
- **Shades Creek** (three gages in urban Birmingham): 33–75% high in volume.
- **Little Cahaba at Cahaba Beach Rd (02423414)** has the lowest CCC (0.34)
  and correlation (0.56). It is the first gage below Lake Purdy, a
  water-supply reservoir and the only lake in the mask (NHD waterbody
  21654558); the NWM treats it as an unmanaged level-pool lake, so releases
  and withdrawals are not represented.

Hourly results (15-minute USGS data, which starts between 1994 and 2018
depending on the gage) are in the same table; median hourly CCC is 0.82.

## B. One t-route run vs USGS (2026-04-30 00Z, 18 hours)

Script: `scripts/analysis/troute_event_vs_usgs.py`.
Tables: [troute_event_vs_usgs.csv](../results/tables/troute_event_vs_usgs.csv),
[troute_event_gage_info.csv](../results/tables/troute_event_gage_info.csv).

![t-route vs USGS at the outlets](../results/figures/troute_vs_usgs_outlets.png)
![t-route vs USGS, all gages pooled](../results/figures/troute_vs_usgs_all_gages.png)

Pooled over 18 gages and 324 gage-hours: CCC 0.876 (95% cluster-bootstrap
interval 0.774–0.924), bias −18% (−38% to +7%), Deming slope 0.89
(0.76–1.09). **That pooled CCC says little about agreement.** Pooling
gages of very different size spreads the points over three orders of
magnitude, and CCC rewards spread: within each outlet the 18-hour CCC is
about zero (Centreville −0.04, Mulberry 0.10, Walnut 0.08), because the bias
(C_b ≈ 0.1) swamps everything else. The per-gage panels are the result:
at Cahaba t-route is 61% low (it drops to a third of USGS and climbs back
while USGS recedes slowly); at Mulberry it is 2.3× high, at Walnut 1.75×
high.

## C. Where do the event differences come from? (three-way)

Script: `scripts/analysis/three_way_event.py`.
Table: [three_way_20260430.csv](../results/tables/three_way_20260430.csv).

![USGS vs NWM short range vs t-route](../results/figures/three_way_20260430.png)

The t-route run was forced by the NWM short-range lateral inflows of the same
cycle, so comparing all three separates the causes:

- **Large Cahaba reaches (Centreville, West Blocton):** NWM's analysis at t0
  matches USGS (it assimilates the gage), but t-route starts well below NWM
  (hour 1: 0.36× at West Blocton, 0.76× at Centreville), dips further, then
  climbs back; over the 18 hours it runs at 0.5–0.7× of NWM. That is t-route's warm start, not routing:
  the restart's flows did not carry NWM's state into the first hours.
- **Late peaks (Whites Chapel, Shades Creek at Elder St):** NWM short range
  and t-route peak at the same hour, both later than USGS. The timing error
  is in the NWM forcing.
- **High bias (Mulberry, Walnut):** NWM short range is already 1.9–2.2× USGS,
  and t-route follows it. The bias is in the forcing.

So "are they really different?" For this one window t-route differs from
USGS, but mostly because its inputs (NWM short range forecast, the restart)
differ, not because its routing does. An 18-hour forecast window cannot show
statistical similarity either way; that is what the long run is for
(docs/05-long-run.md).

## The interactive page

`scripts/charts/build_charts_html.py` bundles all figures plus an interactive
heatmap (t-route / USGS ratio by gage and hour, with hydrographs on click)
into [results/charts/streamflow_comparison_charts.html](../results/charts/streamflow_comparison_charts.html).
Download and open it in a browser; the hydrograph pop-ups load Chart.js from
a CDN, so they need an internet connection.
