#!/usr/bin/env bash
# =============================================================================
# install_troute.sh: get a working t-route on a Linux machine.
#
#   bash scripts/longrun/install_troute.sh docker   # build an image called "troute"
#   bash scripts/longrun/install_troute.sh native   # build into ./t-route/.venv (Ubuntu/Debian)
#
# Uses the same t-route fork and branch that produced the 2026-04-30 run
# (alk05/t-route, branch ngiab). NOAA-OWP/t-route main also works for this
# open-loop NHD run: set TROUTE_REPO / TROUTE_BRANCH to switch.
# The native steps follow t-route's own Dockerfile.
# =============================================================================
set -euo pipefail
MODE="${1:-docker}"
TROUTE_REPO="${TROUTE_REPO:-https://github.com/alk05/t-route.git}"
TROUTE_BRANCH="${TROUTE_BRANCH:-ngiab}"

[[ -d t-route ]] || git clone --depth 1 --branch "$TROUTE_BRANCH" "$TROUTE_REPO" t-route

if [[ "$MODE" == docker ]]; then
    docker build -t troute t-route
    echo "built image 'troute'; run with: bash scripts/longrun/run_longrun.sh runs/<name> --docker troute"
    exit 0
fi

# native build (Ubuntu/Debian)
sudo apt-get update
sudo apt-get install -y build-essential gfortran libnetcdf-dev libnetcdff-dev python3-venv python3-dev git
NETCDF_MOD_FILE="$(find /usr -name netcdf.mod 2>/dev/null | head -1)"
[[ -n "$NETCDF_MOD_FILE" ]] || { echo "netcdf.mod not found; install libnetcdff-dev"; exit 1; }
NETCDF_MOD="$(dirname "$NETCDF_MOD_FILE")"

cd t-route
command -v uv >/dev/null 2>&1 || curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv venv --python 3.10 .venv
export PATH="$PWD/.venv/bin:$PATH"
uv pip install -r requirements.txt
export FC=gfortran NETCDF="$NETCDF_MOD"
sed -i 's/build_[a-z]*=/#&/' compiler.sh   # build only the Fortran kernels here
./compiler.sh no-e
uv pip install --config-setting='--build-option=--use-cython' src/troute-network/
uv pip install --no-build-isolation --config-setting='--build-option=--use-cython' src/troute-routing/
uv pip install --no-build-isolation src/troute-config/
uv pip install --no-build-isolation src/troute-nwm/
python -c "import nwm_routing; print('t-route ready:', nwm_routing.__file__)"
echo "activate with: source $PWD/.venv/bin/activate"
