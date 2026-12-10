# 1. Data

All times are UTC. All flows are m³/s.

## The domain

`domain/RouteLink_AL_test.nc` is a subset of the NWM v3.0 RouteLink file: the
2,029 NHDPlus reaches (COMIDs) that drain to three outlets in Alabama.
`domain/specific_AL_sites.txt` lists the same 2,029 reach ids and is the mask
t-route reads.

| Basin | Outlet reach | Outlet gage | Reaches | Gages |
|---|---|---|---|---|
| Cahaba River | 21661814 | 02424000 Cahaba River at Centreville | 1,597 | 17 |
| Mulberry Creek | 21676818 | 02422500 Mulberry Creek at Jones | 371 | 1 |
| Walnut Creek | 22274808 | 02408150 Walnut Creek above Clanton | 61 | 1 |

The `gages` variable of the RouteLink ties 19 USGS gages to reaches. Every
script reads the gage list from there (`similarity.data.gage_reaches()`).
These reaches are part of NWM VPU 03W, and NextGen hydrofabric v2.2 nexus ids
for the outlets are nex-491343 (Cahaba), nex-492000 (Mulberry) and
nex-497368 (Walnut).

The mask contains one lake: Lake Purdy on the Little Cahaba River (NHD
waterbody 21654558, 11 reaches), a Birmingham water-supply reservoir. Seven
gages are downstream of it (02423414 and the Cahaba mainstem from Cahaba
Heights to Centreville).

## Where the data lives

Large files are not in git. Scripts read and write under
`$SIMILARITY_DATA` (default `./data`):

```
chrtout_mask/<variable>/<year>.parquet   NWM v3.0 retrospective, one column per reach (5 GB total)
usgs_gages_discharge.parquet             USGS discharge, 19 gages (58 MB)
usgs_parts/                              per-gage download cache
nwm_operational/                         NWM short-range cycle at the gages
t_route/                                 the 2026-04-30 t-route output
```

## NWM v3.0 retrospective

`scripts/fetch/fetch_mask_chrtout.py` reads the public NWM v3.0 retrospective
CHRTOUT zarr store on AWS (through the `streamflow_getter` package) and keeps
the 2,029 mask reaches. The store covers 1979-02-01 01:00 to 2023-02-01 00:00,
hourly. One wide Parquet table per variable-year: a `time` column plus one
float32 column per reach id.

| Variable | Used for |
|---|---|
| `qSfcLatRunoff`, `qBucket` | t-route lateral inflow (their sum) |
| `streamflow` | comparison with USGS and t-route; t-route warm start |
| `velocity` | warm-start depth (area = Q / V) |
| `q_lateral` | checked only: rounded to 0.1 m³/s and incomplete (see checks) |
| `qBtmVertRunoff` | not used by t-route; kept for completeness (largest download) |

Re-running skips files already on disk.

## USGS

`scripts/fetch/fetch_usgs.py` pulls parameter 00060 (discharge) at the 19
gages from the USGS Water Data OGC API: the full instantaneous record
(15-minute; hourly in older years) and the daily means (statistic 00003).
Output is one long table:
`time, record, site, gage_id, station_name, feature_id, discharge_cfs,
discharge_cms, approval_status, qualifier`, where `record` is
`instantaneous` or `daily`. Set `USGS_API_KEY` to raise the rate limit.

Each gage and record is cached in `usgs_parts/`, and re-runs skip cached
parts. USGS keeps revising recent values (Provisional becomes Approved), so
run with `--refresh` before a final analysis. `usgs_download.json` records
when each part was downloaded and how many of its values were provisional:
cite that date with any result. The copy used for the results in this repo
was downloaded on 2026-11-24.

The loaders (`similarity.data.load_usgs`) keep only **Approved** values with
no estimated, equipment, maintenance, ice, backwater or unavailable
qualifier (`quality="unflagged"` keeps provisional values, for recent
events; `quality="all"` keeps everything); `REVISED`
and `ZEROFLOW` values are kept. That drops 3.8% of gage-days (4,687
provisional, the rest mostly estimated). `quality="all"` keeps everything.

One gage (02423110, Cahaba River near Trussville) has no daily-value record,
so it drops out of the daily comparisons.

## NWM operational short range (one cycle)

`scripts/fetch/fetch_nwm_short_range.py` downloads the 2026-04-30 00Z
short-range channel files (f001–f018) and the analysis-and-assimilation file
at the cycle time (tm00) and keeps the 19 gage reaches. It tries NODD on AWS
(`noaa-nwm-pds`, recent days only) and then the NODD archive on Google Cloud
(`national-water-model`), which still has the 2026-04-30 cycle. The
gage-level result is also in `data_small/`, so the event analyses do not
need this download. The `analysis_assim` value at t0 nudges toward the USGS
gage, which is why it starts close to USGS.

## t-route output for 2026-04-30

`t_route/troute_output_202604300000.nc` comes from the
[alk05/routing-comparison-nwm-nextgen-troute](https://github.com/alk05/routing-comparison-nwm-nextgen-troute)
workflow: the 00Z short-range lateral inflows routed by t-route over VPU 03W,
warm-started from that cycle's analysis, 18 hourly outputs (01:00–18:00 UTC),
135,375 reaches keyed by NWM COMID. `converted_troute_output_202604300000.parquet`
is the same flow relabelled to 30,591 NextGen nexus ids. Get both files from
that project's run (they are not reproduced here).

## Time conventions used everywhere

- NWM and t-route `streamflow` at valid time v is the channel state at v.
- NWM lateral fluxes at valid time v are the mean over the hour ending at v.
- USGS 15-minute values are averaged over [v − 30 min, v + 30 min) to give an
  hourly value at v (`similarity.data.load_usgs("instantaneous")`).
- USGS daily means are for the local (Central) calendar day. Model daily means
  use UTC−6 days, within an hour of the USGS day all year
  (`similarity.data.daily_mean`).
- A day or hour counts only when both series have a positive value.
