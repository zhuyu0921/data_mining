#!/usr/bin/env sh
set -eu

cd "$(dirname "$0")/.."

OUT_DIR="${OUT_DIR:-dist}"
BUNDLE_PATH="${OUT_DIR}/data-mining-platform-offline.tar"
mkdir -p "${OUT_DIR}"
STAGE_DIR="$(mktemp -d "${OUT_DIR}/bundle-stage.XXXXXX")"
trap 'rm -rf "${STAGE_DIR}"' EXIT HUP INT TERM
mkdir -p "${STAGE_DIR}/images" "${STAGE_DIR}/config"

# Retain only public image references from expanded config; never archive secrets.
docker compose config --format json | python3 -c '
import hashlib, json, pathlib, sys
config = json.load(sys.stdin)
root = pathlib.Path(sys.argv[1])
services = config["services"]
notebook = services["hub"]["environment"]["DOCKER_NOTEBOOK_IMAGE"]
sources = sorted({value["image"] for value in services.values()} | {notebook})
# docker save of a digest-only reference has no RepoTags. Preserve an explicit
# local tag so a clean offline daemon can resolve the Compose override after load.
aliases = {image: ("dm-offline/runtime:" + hashlib.sha256(image.encode()).hexdigest()
                   if "@" in image else image) for image in sources}
images = sorted(set(aliases.values()))
(root / "images/images.txt").write_text("\n".join(images) + "\n")
(root / "images/source-images.txt").write_text("\n".join(sources) + "\n")
(root / "image-aliases.txt").write_text("".join(
    source + " " + alias + "\n" for source,alias in aliases.items() if source != alias))
override = {"services": {key: {"image": aliases[value["image"]]} for key,value in services.items()}}
override["services"]["hub"]["environment"] = {"DOCKER_NOTEBOOK_IMAGE": aliases[notebook]}
(root / "config/compose.override.yaml").write_text(json.dumps(override, indent=2))
(root / "notebook-image.txt").write_text(notebook)
' "${STAGE_DIR}"
NOTEBOOK_IMAGE="$(cat "${STAGE_DIR}/notebook-image.txt")"

echo "==> Building platform images"
docker compose build api hub airflow-webserver airflow-scheduler
docker build -f docker/user.Dockerfile -t "${NOTEBOOK_IMAGE}" .
# Pull non-built runtime images only on the connected builder, never installer.
while IFS= read -r image; do
  docker image inspect "${image}" >/dev/null 2>&1 || docker pull "${image}"
done < "${STAGE_DIR}/images/source-images.txt"
while read -r source alias; do
  docker tag "${source}" "${alias}"
done < "${STAGE_DIR}/image-aliases.txt"

echo "==> Exporting Docker images to ${STAGE_DIR}/images/images.tar"
set --
while IFS= read -r image; do set -- "$@" "${image}"; done < "${STAGE_DIR}/images/images.txt"
docker save -o "${STAGE_DIR}/images/images.tar" "$@"

cp compose.yaml .env.example "${STAGE_DIR}/config/"
cp -R enterprise-gateway examples scripts docs "${STAGE_DIR}/config/"
mkdir -p "${STAGE_DIR}/config/docker"
cp docker/postgres-init.sql "${STAGE_DIR}/config/docker/"

tar -cf "${BUNDLE_PATH}" -C "${STAGE_DIR}" images config
echo "Offline bundle created at ${BUNDLE_PATH}"
