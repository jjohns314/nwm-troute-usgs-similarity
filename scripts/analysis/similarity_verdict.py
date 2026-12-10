"""Apply the similarity criteria (src/similarity/criteria.py) to the NWM v3.0
retrospective vs USGS at every gage, by flow regime.

Daily flows, approved USGS values only (estimated / equipment / provisional
values dropped), water years 1979-2022 where both exist.

    uv run python scripts/analysis/similarity_verdict.py [--boot 1000]

Writes
  results/tables/similarity_retro_vs_usgs.csv   one row per gage: four tests, verdict,
                                                FDC ratios, annual peaks, CCC/KGE
  results/similarity_retro_vs_usgs.md           verdict counts by independent gage group
  results/figures/similarity_regimes_retro.png  ratio and 90% CI per test and gage
  results/figures/fdc_retro.png                 flow-duration curves, 6 gages
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from similarity import criteria, paths  # noqa: E402
from similarity.plots import BAND, INK, INK2, regime_figure, style  # noqa: E402
from similarity.plots import group_of  # noqa: E402
from similarity.data import daily_mean, gage_nesting, gage_reaches, load_retro, load_usgs  # noqa: E402

RETRO = ("1979-02-01T01:00Z", "2023-02-01T00:00Z")
COLOR = {"nwm": "#f47230", "usgs": "#00b894"}
FDC_GAGES = ["02424000", "02422500", "02408150", "02423425", "02423496", "02423500"]


def fdc_figure(daily: dict, names: dict, out: Path) -> None:
    fig, axes = plt.subplots(2, 3, figsize=(12, 6.6))
    for ax, g in zip(axes.flat, FDC_GAGES):
        j = pd.concat([daily["nwm"][g].rename("nwm"), daily["usgs"][g].rename("usgs")], axis=1).dropna()
        j = j[(j > 0).all(axis=1)]
        p = np.linspace(0.5, 99.5, 199)
        for src in ("usgs", "nwm"):
            ax.plot(p, np.quantile(j[src], 1 - p / 100), color=COLOR[src], lw=2,
                    label={"usgs": "USGS", "nwm": "NWM v3.0 retro"}[src])
        ax.set_yscale("log")
        ax.axvspan(70, 100, color=BAND, zorder=0)
        ax.axvspan(0, 10, color=BAND, zorder=0)
        ax.set_title(f"{g} {names[g][:30]}", fontsize=9, color=INK, loc="left")
        ax.set_xlim(0, 100)
        style(ax)
    for ax in axes[1]:
        ax.set_xlabel("% of days flow is exceeded", fontsize=8, color=INK2)
    for ax in axes[:, 0]:
        ax.set_ylabel("daily flow (m³/s)", fontsize=8, color=INK2)
    axes[0, 0].legend(frameon=False, fontsize=8)
    fig.suptitle("Flow-duration curves, same days (shaded: high-flow and low-flow regimes)",
                 x=0.01, ha="left", fontsize=11, color=INK)
    fig.tight_layout()
    fig.savefig(out, dpi=140, bbox_inches="tight")
    plt.close(fig)


def summary(tab: pd.DataFrame, title: str) -> str:
    lines = [f"# {title}", "",
             "Daily flows, approved USGS values only. Tests and margins: docs/06-similarity-criteria.md.",
             "Gage groups do not overlap within themselves: `outlet` = the 3 basin outlets, "
             "`headwater` = gages with no gage upstream. `nested` gages share drainage area with others "
             "and are listed but not counted as independent evidence.", ""]
    for grp in ("outlet", "headwater", "nested"):
        g = tab[tab.group == grp]
        if g.empty:
            continue
        counts = g.verdict.value_counts().to_dict()
        lines.append(f"- **{grp}** ({len(g)} gages): " + ", ".join(f"{v} {k}" for k, v in counts.items()))
    lines += ["", "| gage | group | volume | high | mid | low | verdict |", "|---|---|---|---|---|---|---|"]
    for r in tab.itertuples():
        cells = []
        for t in criteria.TESTS:
            ratio = getattr(r, f"{t}_ratio", np.nan)
            res = getattr(r, f"{t}_result", "")
            cells.append(f"×{ratio:.2f} {res}" if pd.notna(ratio) else "n/a")
        lines.append(f"| {r.gage_id} {str(r.station_name)[:28]} | {r.group} | " + " | ".join(cells)
                     + f" | **{r.verdict}** |")
    return "\n".join(lines) + "\n"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--boot", type=int, default=1000)
    a = p.parse_args()

    gr = gage_reaches().merge(gage_nesting()[["gage_id", "is_outlet", "is_headwater", "n_upstream_gages"]])
    fid = dict(zip(gr.feature_id.astype(str), gr.gage_id))
    nwm = daily_mean(load_retro("streamflow", list(fid), *RETRO).rename(columns=fid))
    usgs = load_usgs("daily", list(gr.gage_id), quality="approved")
    usgs_all = load_usgs("daily", list(gr.gage_id), quality="all")
    rows = []
    for r in gr.itertuples():
        row = {"gage_id": r.gage_id, "station_name": r.station_name, "group": group_of(r),
               "n_upstream_gages": r.n_upstream_gages}
        if r.gage_id in usgs:
            # count only days the comparison could have used (where the NWM has a value)
            on = nwm[r.gage_id].dropna().index
            row["usgs_days_dropped_quality"] = int(usgs_all[r.gage_id].reindex(on).notna().sum()
                                                   - usgs[r.gage_id].reindex(on).notna().sum())
            row.update(criteria.evaluate(nwm[r.gage_id], usgs[r.gage_id], criteria.MODEL_VS_OBS, n_boot=a.boot))
        else:
            row["verdict"] = "insufficient data"
        rows.append(row)
        print(f"{r.gage_id}: {row['verdict']} {row.get('not_equivalent', '')}", flush=True)
    tab = pd.DataFrame(rows)
    tab.to_csv(paths.RESULTS / "tables" / "similarity_retro_vs_usgs.csv", index=False, float_format="%.4g")
    title = "NWM v3.0 retrospective vs USGS: similarity by flow regime"
    md = summary(tab, title)
    (paths.RESULTS / "similarity_retro_vs_usgs.md").write_text(md, encoding="utf-8")
    regime_figure(tab, paths.RESULTS / "figures" / "similarity_regimes_retro.png", title)
    fdc_figure({"nwm": nwm, "usgs": usgs}, dict(zip(gr.gage_id, gr.station_name)),
               paths.RESULTS / "figures" / "fdc_retro.png")
    print(md)


if __name__ == "__main__":
    main()
