# NWM v3.0 retrospective vs USGS: similarity by flow regime

Daily flows, approved USGS values only. Tests and margins: docs/06-similarity-criteria.md.
Gage groups do not overlap within themselves: `outlet` = the 3 basin outlets, `headwater` = gages with no gage upstream. `nested` gages share drainage area with others and are listed but not counted as independent evidence.

- **outlet** (3 gages): 1 not similar, 1 inconclusive, 1 similar
- **headwater** (4 gages): 2 inconclusive, 1 insufficient data, 1 not similar
- **nested** (12 gages): 10 not similar, 1 inconclusive, 1 similar

| gage | group | volume | high | mid | low | verdict |
|---|---|---|---|---|---|---|
| 02408150 WALNUT CREEK ABOVE CLANTON,  | outlet | ×1.21 inconclusive | ×1.18 inconclusive | ×1.37 different | ×2.20 different | **not similar** |
| 02422500 MULBERRY CREEK AT JONES AL | outlet | ×0.84 inconclusive | ×1.02 equivalent | ×0.79 inconclusive | ×0.75 equivalent | **inconclusive** |
| 02423110 CAHABA RIVER NEAR TRUSSVILLE | headwater | n/a | n/a | n/a | n/a | **insufficient data** |
| 02423130 CAHABA RIVER AT TRUSSVILLE,  | nested | ×0.83 inconclusive | ×0.96 equivalent | ×0.68 different | ×2.30 different | **not similar** |
| 02423160 CAHABA RIVER NEAR WHITES CHA | nested | ×0.89 inconclusive | ×0.98 equivalent | ×0.84 inconclusive | ×1.39 inconclusive | **inconclusive** |
| 02423380 CAHABA RIVER NEAR MOUNTAIN B | nested | ×0.69 different | ×0.76 different | ×0.67 different | ×1.73 different | **not similar** |
| 02423397 LITTLE CAHABA RIVER BELOW LE | headwater | ×1.09 equivalent | ×1.12 equivalent | ×1.09 equivalent | ×1.50 inconclusive | **inconclusive** |
| 02423400 LITTLE CAHABA RIVER NR JEFFE | nested | ×0.90 equivalent | ×0.92 equivalent | ×0.88 equivalent | ×1.22 equivalent | **similar** |
| 02423414 LITTLE CAHABA RIVER AT CAH B | nested | ×0.81 inconclusive | ×0.44 different | ×0.94 equivalent | ×2.60 different | **not similar** |
| 02423425 CAHABA RIVER NEAR CAHABA HEI | nested | ×1.12 equivalent | ×0.92 equivalent | ×1.57 different | ×15.54 different | **not similar** |
| 02423496 CAHABA RIVER NEAR HOOVER, AL | nested | ×0.99 equivalent | ×0.78 different | ×1.49 different | ×9.89 different | **not similar** |
| 02423500 CAHABA RIVER NEAR ACTON AL | nested | ×0.94 equivalent | ×0.75 different | ×1.28 different | ×5.04 different | **not similar** |
| 0242354750 CAHABA VALLEY CREEK AT CROSS | headwater | ×0.98 equivalent | ×1.08 equivalent | ×0.87 inconclusive | ×0.98 equivalent | **inconclusive** |
| 02423555 CAHABA RIVER NEAR HELENA AL | nested | ×1.12 equivalent | ×0.92 equivalent | ×1.33 different | ×3.18 different | **not similar** |
| 02423571 SHADES CREEK AT ELDER ST NEA | headwater | ×1.75 different | ×1.67 different | ×2.08 different | ×3.74 different | **not similar** |
| 02423586 SHADES CREEK NR HOMEWOOD, AL | nested | ×1.65 different | ×1.67 different | ×1.72 different | ×1.46 inconclusive | **not similar** |
| 02423630 SHADES CREEK NEAR GREENWOOD  | nested | ×1.33 different | ×1.29 different | ×1.38 different | ×1.36 equivalent | **not similar** |
| 02423647 CAHABA RIVER NEAR WEST BLOCT | nested | ×0.95 equivalent | ×0.87 inconclusive | ×1.20 inconclusive | ×2.29 different | **not similar** |
| 02424000 CAHABA RIVER AT CENTREVILLE  | outlet | ×0.93 equivalent | ×0.98 equivalent | ×0.93 equivalent | ×1.25 equivalent | **similar** |
