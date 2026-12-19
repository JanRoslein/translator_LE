#!/usr/bin/env bash
#
# Load saved image tarballs from dist/ and start the full stack with
# docker compose (no rebuild).
#
# Usage:
#   ./docker-load.sh                 # load dist/*.tar then `docker compose up -d`
#   ./docker-load.sh dist            # explicit dist dir
#   ./docker-load.sh dist myapp-1.2.3.tar
#   DIST_DIR=dist ./docker-load.sh
#
#   SECRET_KEY=change-me ./docker-load.sh
#
# Requires: images saved by ./save-image.sh in dist/.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DIST_DIR="${1:-${DIST_DIR:-dist}}"
DIST_PATH="${SCRIPT_DIR}/${DIST_DIR}"

if [ ! -d "${DIST_PATH}" ]; then
    echo "ERROR: ${DIST_PATH} not found. Run ./save-image.sh first." >&2
    exit 1
fi

cd "${SCRIPT_DIR}"

echo "==> Loading image tarballs from ${DIST_PATH}"
shopt -s nullglob
TARS=( "${DIST_PATH}"/*.tar )
if [ "${#TARS[@]}" -eq 0 ]; then
    echo "ERROR: no .tar images in ${DIST_PATH}. Run ./save-image.sh first." >&2
    exit 1
fi
for tar in "${TARS[@]}"; do
    echo "    docker load -i ${tar}"
    docker load -i "${tar}"
done

echo
echo "==> Starting docker compose (no rebuild)"
docker compose up -d --no-build

echo
echo "==> Running. Check health:"
echo "    docker compose ps"
echo "    curl http://127.0.0.1:5000/health"
echo
echo "Web UI: http://127.0.0.1:5000"
echo "Stop:   docker compose down        (also removes volumes: docker compose down -v)"
