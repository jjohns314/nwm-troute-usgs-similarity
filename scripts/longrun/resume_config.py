"""Write troute_resume.yaml to continue a stopped long run.

t-route drops a lite restart (restart/lite/channel_restart_YYYYMMDDHHMM) after
every loop. This picks the latest one, points the config at it instead of the
retrospective warm start, and shortens nts to the hours that are left.

    python3 scripts/longrun/resume_config.py runs/<name>
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path


def main(run: Path) -> None:
    m = json.loads((run / "manifest.json").read_text())
    lite = sorted((run / "restart" / "lite").glob("channel_restart_*"))
    if not lite:
        raise SystemExit("no lite restart files yet; start the run from the beginning")
    latest = lite[-1]
    t = datetime.strptime(latest.name.rsplit("_", 1)[1], "%Y%m%d%H%M")
    end = datetime.fromisoformat(m["end"]).replace(tzinfo=None)
    hours = int((end - t).total_seconds() // 3600)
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
