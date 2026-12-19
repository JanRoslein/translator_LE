#!/usr/bin/env bash
#
# Build the app image and Redis, then save all images as tarballs in dist/
# for offline distribution / `docker load`.
#
# Usage:
#   ./save-image.sh                 # tag: latest, app image name: translator
#   ./save-image.sh 1.2.3           # tag
#   ./save-image.sh 1.2.3 myapp     # tag + app image name
#   IMAGE_NAME=myapp TAG=1.2.3 DIST_DIR=dist ./save-image.sh
#
# Output:
#   dist/<IMAGE_NAME>-<TAG>.tar      (app image)
#   dist/redis-7-alpine.tar          (redis image used by docker-compose)
set -euo pipefail

TAG="${1:-${TAG:-latest}}"
IMAGE_NAME="${2:-${IMAGE_NAME:-translator}}"
DIST_DIR="${DIST_DIR:-dist}"
REDIS_IMAGE="${REDIS_IMAGE:-redis:7-alpine}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

APP_IMAGE="${IMAGE_NAME}:${TAG}"
mkdir -p "${SCRIPT_DIR}/${DIST_DIR}"
cd "${SCRIPT_DIR}"

echo "==> Building ${APP_IMAGE} from Dockerfile"
docker build -t "${APP_IMAGE}" .

echo "==> Ensuring ${REDIS_IMAGE} is available"
docker pull "${REDIS_IMAGE}" >/dev/null 2>&1 || true

APP_TAR="${SCRIPT_DIR}/${DIST_DIR}/${IMAGE_NAME}-${TAG}.tar"
REDIS_TAR="${SCRIPT_DIR}/${DIST_DIR}/redis-7-alpine.tar"

echo "==> Saving ${APP_IMAGE} -> ${APP_TAR}"
docker save -o "${APP_TAR}" "${APP_IMAGE}"

echo "==> Saving ${REDIS_IMAGE} -> ${REDIS_TAR}"
docker save -o "${REDIS_TAR}" "${REDIS_IMAGE}"

echo
echo "Saved images to ${SCRIPT_DIR}/${DIST_DIR}:"
ls -lh "${SCRIPT_DIR}/${DIST_DIR}"
echo
echo "Load + run with:  ./docker-load.sh   (or docker-load.bat)"
