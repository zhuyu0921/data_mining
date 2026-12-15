#!/usr/bin/env sh
set -eu

BUNDLE=""
TARGET_DIR="./dm-platform-install"
START_STACK=0

while [ "$#" -gt 0 ]; do
  case "$1" in
    --bundle)
      BUNDLE="$2"
      shift 2
      ;;
    --target-dir)
      TARGET_DIR="$2"
      shift 2
      ;;
    --start)
      START_STACK=1
      shift 1
      ;;
    *)
      echo "Usage: $0 --bundle <path-to-offline-bundle.tar> [--target-dir <dir>] [--start]" >&2
      exit 1
      ;;
  esac
done

if [ -z "${BUNDLE}" ] || [ ! -f "${BUNDLE}" ]; then
  echo "Error: bundle file not found: ${BUNDLE}" >&2
  exit 1
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT

echo "==> Extracting ${BUNDLE}"
python3 - "${BUNDLE}" "${TMP_DIR}" <<'PY'
import pathlib, sys, tarfile
root = pathlib.Path(sys.argv[2]).resolve()
with tarfile.open(sys.argv[1]) as archive:
    for member in archive.getmembers():
        target = (root / member.name).resolve()
        if not target.is_relative_to(root) or not (member.isfile() or member.isdir()):
            raise SystemExit("Error: unsafe archive member")
    archive.extractall(root)
required = ["images/images.tar", "images/images.txt", "config/compose.yaml",
            "config/compose.override.yaml", "config/.env.example",
            "config/docker/postgres-init.sql",
            "config/enterprise-gateway/kernel-py-spark-yarn.json"]
for name in required:
    if not (root / name).is_file():
        raise SystemExit("Error: incomplete bundle: " + name)
if (root / "config/.env").exists():
    raise SystemExit("Error: bundle must not contain .env")
PY

echo "==> Loading container images offline"
docker load -i "${TMP_DIR}/images/images.tar"

echo "==> Installing persistent Compose and platform configuration into ${TARGET_DIR}"
mkdir -p "${TARGET_DIR}"
cp -R "${TMP_DIR}/config/." "${TARGET_DIR}/"

if [ -f "${TARGET_DIR}/.env" ]; then
  echo "==> Validating Compose configuration in ${TARGET_DIR}"
  (cd "${TARGET_DIR}" && docker compose config --quiet)
  if [ "${START_STACK}" -eq 1 ]; then
    echo "==> Starting offline Compose stack (--no-build --pull never)"
    (cd "${TARGET_DIR}" && docker compose up -d --no-build --pull never)
  fi
else
  echo "==> Offline images and config installed to ${TARGET_DIR}."
  echo "Next steps:"
  echo "  cd ${TARGET_DIR}"
  echo "  cp .env.example .env   # populate required secrets"
  echo "  docker compose config --quiet"
  echo "  docker compose up -d --no-build --pull never"
fi
