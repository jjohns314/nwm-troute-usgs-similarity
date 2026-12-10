#!/usr/bin/env bash
# =============================================================================
# run_longrun.sh: run t-route over a run folder made by prepare_longrun.py,
# then gather its output at the gages.
#
# Usage (Linux, from the repo root):
#   bash scripts/longrun/run_longrun.sh runs/<name>                 # native t-route
#   bash scripts/longrun/run_longrun.sh runs/<name> --docker troute # t-route image
#   bash scripts/longrun/run_longrun.sh runs/<name> --resume        # after a stop
#
# Native mode needs `python3 -m nwm_routing` to work in the active environment
# (see scripts/longrun/install_troute.sh). Docker mode needs an image whose
# entrypoint is `python -m nwm_routing`, like t-route's own Dockerfile builds.
# =============================================================================
set -euo pipefail

RUN_DIR=""
DOCKER_IMAGE=""
RESUME=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        --docker) DOCKER_IMAGE="$2"; shift 2 ;;
        --resume) RESUME=1; shift ;;
        -h|--help) sed -n 2,14p "$0"; exit 0 ;;
        *) RUN_DIR="$1"; shift ;;
    esac
done
[[ -n "$RUN_DIR" && -f "$RUN_DIR/manifest.json" ]] || { echo "need a run folder with manifest.json"; exit 1; }

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
RUN_DIR="$(cd "$RUN_DIR" && pwd)"
CONFIG=troute.yaml
if [[ $RESUME -eq 1 ]]; then
    if command -v uv >/dev/null 2>&1; then
        (cd "$REPO" && uv run python scripts/longrun/resume_config.py "$RUN_DIR")
    else
        python3 "$REPO/scripts/longrun/resume_config.py" "$RUN_DIR"
    fi
    CONFIG=troute_resume.yaml
fi

mkdir -p "$RUN_DIR/logs"
LOG="$RUN_DIR/logs/troute_$(date +%Y%m%d_%H%M%S).log"
echo "t-route: $RUN_DIR/$CONFIG  (log: $LOG)"
ulimit -n 10000 2>/dev/null || true

START=$(date +%s)
if [[ -n "$DOCKER_IMAGE" ]]; then
    docker run --rm --ulimit nofile=10000:10000 -u "$(id -u):$(id -g)" -v "$RUN_DIR":/work -w /work "$DOCKER_IMAGE" \
        -f -V4 "$CONFIG" 2>&1 | tee "$LOG"
else
    (cd "$RUN_DIR" && python3 -m nwm_routing -f -V4 "$CONFIG") 2>&1 | tee "$LOG"
fi
echo "t-route finished in $(( ($(date +%s) - START) / 60 )) min"

N_OUT=$(find "$RUN_DIR/outputs/troute" -name 'troute_output_*.nc' 2>/dev/null | wc -l)
echo "$N_OUT output files in outputs/troute/"
[[ $N_OUT -gt 0 ]] || { echo "no output files: check the log"; exit 1; }

# Gather flows at the gages and outlets into one table (needs the repo's Python env)
if command -v uv >/dev/null 2>&1; then
    (cd "$REPO" && uv run python scripts/longrun/collect_outputs.py "$RUN_DIR")
else
    python3 "$REPO/scripts/longrun/collect_outputs.py" "$RUN_DIR"
fi
