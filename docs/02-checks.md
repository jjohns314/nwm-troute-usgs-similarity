# 2. Checks before comparing

Two things can make a statistical comparison meaningless: comparing a gage
with the wrong reach, and forcing a model with incomplete inputs. Both were
checked first.

## Are we comparing the right gages?

`scripts/checks/check_gages.py` checks each of the 19 gage-reach pairs against
USGS services that do not depend on the RouteLink:

1. **COMID.** USGS's NLDI service (`/nwissite/USGS-<gage>`) gives the NHDPlus
   reach it indexes each gage to. All 19 match the RouteLink reach.
2. **Drainage area.** USGS drainage area vs the NHDPlus area upstream of the
   reach (area of NLDI's `/comid/<id>/basin` polygon). 17 of 19 are within
   10%; Mulberry Creek at Jones (+15%) and Shades Creek at Elder St (+15%) are
   larger in NHDPlus. Neither has a better neighbour: at Mulberry (USGS
   526 km², reach 603 km²) the main reach upstream drains 599 km² and the one
   downstream 612 km²; at Elder St (USGS 24.5 km², reach 28.2 km²) the reach
   upstream drains 15.3 km² and the one downstream 32.2 km². The difference is
   in the NHDPlus catchment boundaries, not in the gage assignment.
3. **Distance.** Every gage is within 1.1 km of its reach's RouteLink point
   (Mulberry: 0.02 km).

The long NWM record agrees too: the correlation of log daily flows with USGS
is 0.81–0.93 at 17 of 18 gages, which would not happen on a wrong reach.

Output: [results/tables/gage_check.csv](../results/tables/gage_check.csv).

## Is the lateral inflow complete?

t-route is forced by each reach's lateral inflow. For WRF-Hydro / NWM
CHRTOUT files t-route itself adds `qSfcLatRunoff + qBucket` and only falls
back to `q_lateral` when those are missing.

`scripts/checks/check_inputs.py` follows every reach to its outlet and
compares, over 1979–2023, the summed lateral inflow of each basin with the
outlet streamflow (in a long record storage changes cancel, so the two should
match):

| Outlet | Reaches | Outlet Q | qSfcLatRunoff + qBucket | q_lateral |
|---|---|---|---|---|
| Cahaba 21661814 | 1,597 | 42.76 | 42.86 (+0.24%) | 34.37 (−19.6%) |
| Mulberry 21676818 | 371 | 7.21 | 7.19 (−0.25%) | 4.98 (−30.9%) |
| Walnut 22274808 | 61 | 1.89 | 1.89 (−0.07%) | 1.62 (−14.6%) |

The components balance. `q_lateral` is stored at 0.1 m³/s resolution, so
small reaches round to zero 90–93% of hours and the basin loses 15–31% of its
water. **The long run forces t-route with the components.**

Outputs: [lateral_summary.csv](../results/tables/lateral_summary.csv),
[lateral_by_year.csv](../results/tables/lateral_by_year.csv), and
[streamflow_vs_usgs.csv](../results/tables/streamflow_vs_usgs.csv) (simple
skill scores of the retrospective at every gage, daily and hourly).
