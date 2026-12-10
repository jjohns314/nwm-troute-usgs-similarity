# 5. The long t-route run

## Why

The 18-hour run of 2026-04-30 (docs/04-results.md) cannot show whether
t-route and the NWM are statistically similar: 18 autocorrelated hours are
about one independent sample, and that run inherited the NWM short-range
forecast's own errors. A run over years of past data, forced by the same
lateral inflows the NWM retrospective used, answers three questions with
enough data for intervals and equivalence tests:

- **A. Does t-route reproduce the NWM?** Same forcing, same network, same
  Muskingum–Cunge physics, so t-route vs NWM retrospective should agree within
  a few percent. Anything bigger is a setup difference that has to be
  explained before going on.
- **B. Is t-route as close to USGS as the NWM is?** Compare (t-route vs USGS)
  with (NWM vs USGS) on the same days; the water-year bootstrap interval of
  the difference in CCC should straddle 0.
- **C. Are annual volumes equivalent?** TOST on water-year mean flows:
  t-route vs NWM within ±5%, each model vs USGS within ±20%.

## Design

| Choice | Setting | Why |
|---|---|---|
| Domain | The 2,029-reach Alabama mask, NWM RouteLink geometry (`domain/`) | The same reaches the retrospective and the gages cover |
| Period | 2014-10-01 to 2022-10-01 (water years 2015–2022, 70,128 hours) by default; any span in 1979-02-01 to 2023-02-01 works | 8 water years for the bootstrap and TOST; covers Walnut Creek's whole record (from WY2015); 18 of 19 gages have 15-minute data for most of it |
| Forcing | Hourly `qSfcLatRunoff + qBucket` from the retrospective, one CHRTOUT-format file per hour | What t-route itself reads from WRF-Hydro output; `q_lateral` loses 15–31% of the water (docs/02-checks.md) |
| Time step | dt = 300 s, 12 sub-steps per forcing hour | t-route / NWM standard |
| Warm start | Retrospective `streamflow` at the start hour; depth from `velocity` and channel geometry | Starts from the NWM's own state, so differences are not start-up transients |
| Data assimilation | None (open loop) | The retrospective has no streamflow nudging |
| Loop / output | 168-hour loops, one output file per loop, hourly values | Keeps memory small; a lite restart after every loop allows resuming |
| Spin-up dropped in comparison | 7 days | Lets any restart mismatch wash out |

### Forcing files and timing

`prepare_longrun.py` writes `channel_forcing/YYYYMMDDHHMM.CHRTOUT_DOMAIN1`,
one per hour, with `feature_id`, `qSfcLatRunoff`, `qBucket`, `q_lateral`
(= their unrounded sum) and the attribute `model_output_valid_time`.

t-route applies the file named for hour *t* over [t, t+1h). A retrospective
flux valid at hour *v* is the mean over the hour ending at *v*, so it is put
in the file named *v* − 1h; `model_output_valid_time` keeps the true *v*.
This is the same convention as the operational short-range files that
alk05's `rename_troute_inputs.py` renames (f001 → file named t0).

### Warm start (restart file)

`restart/troute_restart.nc` holds `qlink1`, `qlink2`, `hlink` for every mask
reach, ordered as in `restart/crosswalk.nc` (variable `link`), with attribute
`Restart_Time`; t-route takes its start time from that attribute. This
follows alk05's `restart.py`, with three differences:

- flows come from the retrospective at the start hour, not from an
  analysis-and-assimilation file;
- `qlink1 = qlink2 =` the reach's own outflow, the state t-route itself
  passes from one loop to the next (alk05's version puts the downstream
  reach's flow in `qlink2`);
- above bankfull the extra area spreads over the compound-channel width
  `TopWdthCC` from the RouteLink (alk05's version uses 3 × `TopWdth`).

Depth: area A = Q / V; below bankfull solve the trapezoid
z·h² + b·h − A = 0 (bottom width b, side slope z = 1/ChSlp); above bankfull
h = bankfull depth + (A − bankfull area) / TopWdthCC. t-route uses this depth
only as the first guess of its solver.

### Known difference from the NWM: Lake Purdy

The mask has one lake, Lake Purdy (NHD waterbody 21654558, 11 reaches), and
the NWM routes it as a level-pool reservoir. t-route needs the lake's
parameters (`LAKEPARM`) to do the same, and they are not part of this repo,
so the run sets `break_network_at_waterbodies: False` and routes the lake as
ordinary channel. Expect t-route to differ from the NWM at the 7 gages below
the lake (02423414, 02423425, 02423496, 02423500, 02423555, 02423647,
02424000): sharper peaks and less smoothing, fading downstream. The other 12
gages are a clean test of question A. To include the lake, get NWM v3.0's
`LAKEPARM.nc`, copy it to `domain/`, and add to the config:

```yaml
network_topology_parameters:
    waterbody_parameters:
        break_network_at_waterbodies: True
        level_pool:
            level_pool_waterbody_parameter_file_path: domain/LAKEPARM.nc
```

## Step by step

### 1. Prepare the run folder (any OS, needs the retrospective tables)

```bash
uv run python scripts/longrun/prepare_longrun.py --start 2014-10-01 --end 2022-10-01
```

Writes `runs/longrun_2014100100_2022100100/` (3.4 GB: 70,128 forcing files
of ~49 KB; took 6 minutes on a Windows laptop):

```
channel_forcing/   restart/   domain/   outputs/troute/   restart/lite/
troute.yaml        manifest.json
```

Options: `--name`, `--loop-hours` (default 168), `--cpu-pool`, `--overwrite`.
Re-running skips forcing files already written.

`manifest.json` records the period, `nts` (hours × 12), the outlets and a mass
check: mean total lateral inflow vs mean outlet streamflow. For WY2015–2022
they agree within +0.13% (63.0 vs 62.9 m³/s); over days they will not,
because channel storage changes (a 3-day October recession shows −16%).

### 2. Check it

```bash
uv run python scripts/longrun/check_run_folder.py runs/longrun_2014100100_2022100100
```

Re-implements the parts of t-route that read these files and checks: every
forcing file t-route will ask for exists; the forcing interval gives
`qts_subdivisions = 12`; the lateral inflow t-route will read equals the
retrospective sum one hour after each file's name; the restart, reordered
through the crosswalk, has exactly the mask reaches with the retrospective's
flows; the network has the three expected outlets.

### 3. Copy to a Linux machine

t-route needs Linux (or WSL, or Docker). Copy the run folder and this repo:

```bash
rsync -a runs/longrun_2014100100_2022100100 user@linuxhost:nwm-troute-usgs-similarity/runs/
```

Or clone the repo there and run step 1 there (it needs the retrospective
tables: `fetch_mask_chrtout.py --vars qSfcLatRunoff qBucket streamflow velocity`).

### 4. Install t-route

```bash
bash scripts/longrun/install_troute.sh docker   # builds an image named "troute"
# or
bash scripts/longrun/install_troute.sh native   # Ubuntu/Debian: gfortran + netCDF, builds into t-route/.venv
```

Both use alk05's t-route fork (branch `ngiab`), the code behind the
2026-04-30 run. Set `TROUTE_REPO` / `TROUTE_BRANCH` to use
NOAA-OWP/t-route instead; nothing in this run depends on the fork's
data-assimilation changes.

### 5. Run

```bash
bash scripts/longrun/run_longrun.sh runs/longrun_2014100100_2022100100 --docker troute
# native: source t-route/.venv/bin/activate, then
bash scripts/longrun/run_longrun.sh runs/longrun_2014100100_2022100100
```

This runs `python3 -m nwm_routing -f -V4 troute.yaml` inside the run folder,
logs to `logs/`, then gathers the flows at the 19 gages into
`troute_flow.parquet` (`collect_outputs.py`; add `--all` for every reach).
Output files are `outputs/troute/troute_output_YYYYMMDDHHMM.nc`, one per
168-hour loop, named by the loop's start.

If it stops part-way:

```bash
bash scripts/longrun/run_longrun.sh runs/longrun_2014100100_2022100100 --resume [--docker troute]
```

`resume_config.py` picks the newest `restart/lite/channel_restart_*` whose
loop's output file exists and reaches the restart time (t-route writes the
restart *before* that loop's output, so a run killed in between has a restart
with no output; resuming from it would silently skip a week). It writes
`troute_resume.yaml` starting there with the remaining `nts`, and the run
continues, rewriting any partial output file; `collect_outputs.py` keeps the
later copy of any repeated hours and skips (with a warning) any file it
cannot open.

Run time has not been measured. The network is small (2,029 reaches), so the
routing itself should take minutes; reading 70,000 forcing files is likely
the slow part.

### 6. Compare

```bash
uv run python scripts/longrun/compare_longrun.py runs/longrun_2014100100_2022100100
```

Writes `results/longrun/<name>/`:

| File | Contents |
|---|---|
| `summary.md` | Median CCC / bias / KGE per comparison, the bootstrap of the CCC difference, TOST counts, similarity verdicts by gage group |
| `stats_hourly.csv`, `stats_daily.csv` | Every statistic for t-route vs NWM, t-route vs USGS, NWM vs USGS at each gage. t-route vs NWM uses every hour or day the two share; the two comparisons with USGS use only hours or days where all three sources have data, so both models are scored on the same days |
| `bootstrap_daily.csv` | Water-year bootstrap 90% intervals of CCC and bias for t-route and NWM vs USGS, and their differences, per gage, and (`ALL`) the mean over the independent gages (outlets and headwaters). Log flows are not pooled across gages into one CCC: that would mostly measure that big rivers carry more water than small ones |
| `tost_annual.csv` | Equivalence of water-year mean flows (≥ 330 shared days per year) |
| `troute_vs_nwm_outlets.png` | Question A: hourly Bland–Altman of t-route vs NWM at the outlets |
| `ccc_vs_usgs_by_gage.png` | Question B: CCC vs USGS for t-route and NWM, same days, with intervals |
| `hydrographs_outlets.png` | One water year at the outlets, all three sources |
| `similarity.csv`, `similarity_*_vs_*.png` | The four-test similarity verdict (docs/06-similarity-criteria.md) for each pair at each gage, with gage group and a `below_lake_purdy` flag; t-route vs NWM uses ±5% margins |

Reading the results:

1. Look at question A first (t-route vs NWM rows, `troute_vs_nwm_outlets.png`).
   At the 12 gages not below Lake Purdy expect bias within ±2% and 95% limits
   within roughly ±10%. If they are wider, check the timing (a one-hour shift
   shows as a tilted Bland–Altman cloud on rising and falling limbs) and the
   first week (restart).
2. Then question B: if the CCC difference interval straddles 0, t-route is as
   close to USGS as the NWM is; the method comparison of
   docs/03-statistical-methods.md then applies to both equally.
3. Question C gives the volume answer: at how many gages each model's annual
   volume is equivalent to USGS within ±20%, and t-route's to the NWM's
   within ±5%.
4. The similarity table gives the headline verdict, per independent gage
   group: t-route vs NWM should be "similar" at the gages not below Lake
   Purdy; t-route vs USGS should match NWM vs USGS gage for gage.

## What has been tested here, and what has not

Tested on Windows, without t-route:

- `prepare_longrun.py` on a 3-day and the full 8-year window;
  `check_run_folder.py` passes on both (lateral inflow matches the
  retrospective to within 5e-8 m³/s; restart flows match exactly).
- The generated `troute.yaml` validates in strict mode against t-route's own
  config schema (`troute.config.Config`, from the t-route source).
- `collect_outputs.py` and `compare_longrun.py` on a stand-in run: three water
  years of output files written in t-route's exact output layout from the
  retrospective plus 3% noise and a one-hour lag (`tests/fake_troute_run.py`).
  The comparison finds t-route ≈ NWM (CCC 0.998 hourly) and identical skill
  against USGS, as it should.
- The file formats were checked against t-route's source (alk05/t-route
  `ngiab` and NOAA-OWP `master`): t-route reads `qSfcLatRunoff + qBucket`
  when both are present, takes t0 from the restart's `Restart_Time`, lists
  forcing files as t0 + n hours, accepts `break_network_at_waterbodies: False`
  without a lake file, and writes `troute_output_<loop start>.nc` with `flow`
  on (feature_id, time), which is what `collect_outputs.py` reads.
- `uv run pytest` runs the prepare/check, resume and collect/compare steps
  on a small synthetic data folder (`tests/synthetic_data.py`), so they run
  on a fresh clone and on GitHub for every push. The strict-mode config check
  was a one-off (it needs t-route's source) and is not in the tests.

Not tested: t-route itself has not run on this setup (no Linux, WSL or Docker
on the machine this was built on), and `install_troute.sh` and
`run_longrun.sh` have only been syntax-checked. The first real run is the
test; if t-route rejects something, the error will name the file or setting.

## Troubleshooting

| Message | Cause / fix |
|---|---|
| `file or directory at path ... does not exist` (config validation) | t-route checks that output folders exist; re-run `prepare_longrun.py` (it creates `outputs/troute/` and `restart/lite/`) |
| `Aborting simulation because forcing file ... cannot be not found` | The start time and the forcing files disagree; run `check_run_folder.py` |
| Too many open files | `ulimit -n 10000` (the run script tries this) |
| Run stopped part-way | `run_longrun.sh ... --resume` |
| t-route vs NWM differs only below Lake Purdy | Expected; see "Known difference" above |
