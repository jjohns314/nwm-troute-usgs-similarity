# data_small: inputs small enough to keep in git

Gage-reach copies of the 2026-04-30 event inputs, so the event analyses
(docs/04-results.md sections B and C, and the heatmap in the chart page) run
from a fresh clone. Written by `scripts/fetch/subset_event_inputs.py` from the
full files; the scripts use the full file under `SIMILARITY_DATA` when it is
there and these copies otherwise (`similarity.paths.event_input`). Results are
identical either way (checked: every number in `troute_event_vs_usgs.csv` and
`three_way_20260430.csv` matches to the last digit).

| File | Contents | Full original |
|---|---|---|
| `t_route/troute_output_202604300000.nc` | t-route flow, velocity, depth at the 19 gage reaches, 2026-04-30 01-18 UTC | 135,375 reaches, 41 MB, from the t-route run made with [alk05/routing-comparison-nwm-nextgen-troute](https://github.com/alk05/routing-comparison-nwm-nextgen-troute) (ask its authors for the full file) |
| `t_route/converted_troute_output_202604300000.parquet` | the same run's nexus-keyed Parquet, only the nexus rows whose flow equals a gage reach | 550,638 rows |
| `nwm_operational/nwm_short_range_20260430_t00z_gages.parquet` | NWM short_range f001-f018 and analysis_assim tm00 for the 2026-04-30 00Z cycle at the 19 gage reaches | written by `scripts/fetch/fetch_nwm_short_range.py` from NODD (AWS, or the Google Cloud archive for older cycles) |

The USGS values for the event come from the full USGS file
(`scripts/fetch/fetch_usgs.py`); they were all still provisional when fetched.
