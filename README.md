# nwm-troute-usgs-similarity

Are National Water Model (NWM) streamflow, t-route streamflow and USGS gage
records **statistically similar**? This repo holds the data checks, the
statistics, the figures, and the setup for a long t-route run that answers
that question for three Alabama basins: the Cahaba River, Mulberry Creek and
Walnut Creek (2,029 NHDPlus reaches, 19 USGS gages).

The longer goal is to compare the NWM with NextGen / t-route; the same tools
apply once NextGen output exists for these reaches.

## What has been done

| Step | Question | Where |
|---|---|---|
| 1. Data | Pull NWM v3.0 retrospective (1979–2023) for every reach in the mask, and the full USGS record at the 19 gages | [docs/01-data.md](docs/01-data.md) |
| 2. Checks | Are we comparing the right gages? Is the lateral inflow that would force t-route complete? | [docs/02-checks.md](docs/02-checks.md) |
| 3. Methods | Which statistics show *agreement* (not just correlation), and how to read them | [docs/03-statistical-methods.md](docs/03-statistical-methods.md) |
| 4. Results | NWM retrospective vs USGS (44 years); one 18-hour t-route run vs USGS and NWM | [docs/04-results.md](docs/04-results.md) |
| 5. Long run | Run t-route for years over past data, forced by the retrospective, and compare | [docs/05-long-run.md](docs/05-long-run.md) |
| 6. Criteria | The decision rule for "statistically similar": four equivalence tests (volume, high, mid, low flow), margins from USGS record uncertainty, approved USGS data only, independent gage groups | [docs/06-similarity-criteria.md](docs/06-similarity-criteria.md) |

All figures are also bundled in one page you can open in a browser:
[results/charts/streamflow_comparison_charts.html](results/charts/streamflow_comparison_charts.html)
(download it; GitHub shows HTML as source).

## Findings so far

- **The gage-to-reach mapping is right.** All 19 RouteLink reaches are the
  ones USGS's NLDI links each gage to; 17 of 19 upstream areas are within 10%
  of the USGS drainage area, and the other two (+15%) have no better
  neighbouring reach. [results/tables/gage_check.csv](results/tables/gage_check.csv)
- **Use qSfcLatRunoff + qBucket as t-route's lateral inflow, not q_lateral.**
  The two components add up to the outlet streamflow within ±0.25% over 44
  years; the stored `q_lateral` is rounded to 0.1 m³/s, is zero 90–93% of
  hours, and loses 15–31% of the water. [results/tables/lateral_summary.csv](results/tables/lateral_summary.csv)
- **NWM v3.0 retrospective vs USGS, daily, 1979–2023.** Lin's CCC (log flows,
  each gage on its own) is 0.84–0.85 at the three outlets and 0.84 (median) over 18 gages. At the
  Cahaba outlet (Centreville) the typical day is unbiased (×1.02,
  95% CI ×0.99–1.05) and water-year mean flows are statistically equivalent
  to USGS within ±20%. Mulberry Creek runs low (×0.80), Walnut Creek high
  (×1.55). Day-to-day scatter is wide: at the outlets 95% of days fall
  between about ×0.3 and ×4 of USGS. Annual volumes are equivalent within ±20% at
  9 of 18 gages. [docs/04-results.md](docs/04-results.md)
- **By the similarity rule (docs/06), the NWM retrospective is similar to
  USGS at Cahaba at Centreville** (volume, high, mid and low flow all
  equivalent), inconclusive at Mulberry Creek (16–21% low, on the margin) and
  not similar at Walnut Creek (baseflow ×1.4–2.2 too high). Of the 3
  headwater gages with daily data, 2 are inconclusive and Shades Creek is not
  similar. Splitting by flow regime shows where the errors are: high flows
  are within ±20% at 9 of 18 gages, low flows are the weak point.
  [docs/06-similarity-criteria.md](docs/06-similarity-criteria.md)
- **On the upper Cahaba mainstem (Cahaba Heights, Hoover, Acton) the NWM is
  1.8–3× too high on a typical day but close on annual volume** (water-year
  means within ±12%). The excess is at low flow. This pattern fits water
  withdrawals that the NWM does not model, but that has not been checked.
- **One 18-hour t-route run (2026-04-30 00Z) vs USGS:** bias −18% over 18
  gages, but at each outlet t-route is far off (61% low at Centreville, 2.3×
  and 1.75× high at Mulberry and Walnut), so the per-gage CCC is about zero.
  (A CCC pooled over all gages, 0.88, only reflects that big rivers carry more
  water than small ones.) Most of the gap at individual gages traces
  back to the NWM short-range forcing (late peaks, high bias at Mulberry and
  Walnut) and to t-route's warm start on the large Cahaba reaches, not to
  t-route's routing. An 18-hour window is too short to call two models
  similar or different, which is why the long run below exists.

## Repository layout

```
domain/                  RouteLink subset + reach mask for the 3 basins (in git, 300 KB)
src/similarity/          stats.py (agreement statistics), criteria.py (the similarity rule),
                         data.py (loaders, USGS quality filter, gage nesting), plots.py, paths.py
scripts/fetch/           download NWM retrospective, USGS, NWM operational short range
scripts/checks/          gage mapping check, lateral-inflow / mass-balance check
scripts/analysis/        retrospective vs USGS; similarity verdict by flow regime;
                         2026-04-30 t-route event vs USGS and NWM
scripts/charts/          builds results/charts/streamflow_comparison_charts.html
scripts/longrun/         long t-route run: prepare, check, install, run, resume, collect, compare
results/                 tables (CSV), figures (PNG), the HTML chart page (in git)
data_small/              gage-reach copies of the 2026-04-30 event inputs (in git, 40 kB)
tests/                   pytest on synthetic data: statistics, similarity rule, run-folder
                         build, resume, collect + compare (runs on GitHub on every push)
data/   runs/            large inputs and t-route runs (not in git)
```

## Quick start

Needs [uv](https://docs.astral.sh/uv/) and Python 3.11+.

```bash
git clone https://github.com/jjohns314/nwm-troute-usgs-similarity
cd nwm-troute-usgs-similarity
uv sync
```

Get the data (about 5 GB), or point `SIMILARITY_DATA` at a folder that
already has it:

```bash
uv run python scripts/fetch/fetch_mask_chrtout.py   # NWM v3.0 retrospective, 2,029 reaches, 1979-2023 hourly
uv run python scripts/fetch/fetch_usgs.py           # USGS daily + 15-min discharge, 19 gages (--refresh to update)
# or: export SIMILARITY_DATA=/path/to/existing/data
```

Reproduce the checks, statistics and figures:

```bash
uv run python scripts/checks/check_gages.py
uv run python scripts/checks/check_inputs.py
uv run python scripts/analysis/retro_vs_usgs.py
uv run python scripts/analysis/similarity_verdict.py
uv run python scripts/analysis/troute_event_vs_usgs.py   # event inputs from data_small/
uv run python scripts/analysis/three_way_event.py
uv run python scripts/charts/build_charts_html.py
uv run pytest
```

Set up and run the long t-route run ([docs/05-long-run.md](docs/05-long-run.md)
has the details):

```bash
uv run python scripts/longrun/prepare_longrun.py --start 2014-10-01 --end 2022-10-01   # any OS
uv run python scripts/longrun/check_run_folder.py runs/longrun_2014100100_2022100100
# on Linux:
bash scripts/longrun/install_troute.sh docker
bash scripts/longrun/run_longrun.sh runs/longrun_2014100100_2022100100 --docker troute
uv run python scripts/longrun/compare_longrun.py runs/longrun_2014100100_2022100100
```

## Credits

- t-route run setup, restart-file approach and config template:
  [alk05/routing-comparison-nwm-nextgen-troute](https://github.com/alk05/routing-comparison-nwm-nextgen-troute)
  (Aubrey Kohler, Quinn Lee Russell, James Halgren). The 2026-04-30 t-route
  output analysed here came from that workflow.
- NWM retrospective access: [streamflow_getter](https://github.com/jameshalgren/streamflow_getter).
- Routing model: [NOAA-OWP/t-route](https://github.com/NOAA-OWP/t-route).
- Data: NOAA NWM v3.0 retrospective and operational output (NODD on AWS),
  USGS Water Data APIs and NLDI.
