"""Write troute_resume.yaml to continue a stopped long run.

t-route drops a lite restart (restart/lite/channel_restart_YYYYMMDDHHMM) at the
end of every loop, and writes that loop's output file *after* the restart. So
the newest restart is only safe to resume from if its loop's output file also
exists and reaches the restart time; otherwise that loop would never be
re-run. This picks the newest restart that passes that check, points the
config at it instead of the retrospective warm start, and shortens nts to the
hours that are left. Resuming rewrites any partial output of the next loop.

    python3 scripts/longrun/resume_config.py runs/<name>
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

STAMP = "%Y%m%d%H%M"


def output_reaches(f: Path, t: datetime) -> bool:
    """True if output file f opens and its last time step is t (or later)."""
    try:
        import xarray as xr
    except ImportError:                     # no xarray here: trust a non-empty file
        return f.stat().st_size > 0
    try:
        with xr.open_dataset(f) as ds:
            last = ds["time"].values[-1]
    except Exception as e:                  # truncated or unreadable
        print(f"  {f.name}: unreadable ({type(e).__name__})")
        return False
    import pandas as pd
    return pd.Timestamp(last).tz_localize(None) >= pd.Timestamp(t)


def safe_restart(run: Path, start: datetime) -> tuple[Path, datetime] | None:
    """Newest lite restart whose loop output is complete, or None."""
    outs = {datetime.strptime(f.stem.rsplit("_", 1)[1], STAMP): f
            for f in (run / "outputs" / "troute").glob("troute_output_*.nc")}
    lite = sorted((run / "restart" / "lite").glob("channel_restart_*"))
    for r in reversed(lite):
        t = datetime.strptime(r.name.rsplit("_", 1)[1], STAMP)
        # the loop that ended at t is the output file with the latest start before t
        starts = [s for s in outs if start <= s < t]
        if starts and output_reaches(outs[max(starts)], t):
            return r, t
        print(f"  skipping {r.name}: its loop's output file is missing or incomplete")
    return None


def main(run: Path) -> None:
    m = json.loads((run / "manifest.json").read_text())
    start = datetime.fromisoformat(m["start"]).replace(tzinfo=None)
    end = datetime.fromisoformat(m["end"]).replace(tzinfo=None)
    found = safe_restart(run, start)
    if found is None:
        raise SystemExit("no usable lite restart yet; start the run from the beginning")
    latest, t = found
    hours = int((end - t) / timedelta(hours=1))
    if hours <= 0:
        raise SystemExit(f"latest restart {t} is already at the end ({end}); nothing to resume")

    text = (run / "troute.yaml").read_text()
    lines = [ln for ln in text.splitlines() if "wrf_hydro_channel" not in ln]
    out = []
    for ln in lines:
        if ln.strip().startswith("start_datetime:"):
            indent = ln[: len(ln) - len(ln.lstrip())]
            out.append(f"{indent}start_datetime: {t:%Y-%m-%d_%H:%M}")
            out.append(f"{indent}lite_channel_restart_file: restart/lite/{latest.name}")
        else:
            out.append(ln)
    text = "\n".join(out) + "\n"
    text, n = re.subn(r"(nts\s*:\s*)\d+", rf"\g<1>{hours * 12}", text)
    if n != 1:
        raise SystemExit("could not find nts in troute.yaml")
    (run / "troute_resume.yaml").write_text(text)
    print(f"resume from {t:%Y-%m-%d %H:%M} ({latest.name}), {hours} h left -> troute_resume.yaml")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
