#!/usr/bin/env bash
# Builds the birdcam image locally and deploys it to a server over SSH.
#   tools/deploy.sh user@server [time-zone]
# The time zone defaults to this machine's (e.g. Europe/Warsaw). The server needs Docker with
# docker compose (or docker-compose v1). Requires the models in backend/models (tools/fetch_models.sh).
# Data stays on the server in ~/birdcam/data.
set -euo pipefail
target=${1:?usage: tools/deploy.sh user@server [time-zone]}
tz=${2:-$(timedatectl show -p Timezone --value 2>/dev/null || echo UTC)}
root="$(cd "$(dirname "$0")/.." && pwd)"
dir=birdcam

[ -s "$root/backend/models/detector.tflite" ] || { echo "no models: run tools/fetch_models.sh" >&2; exit 1; }

echo "==> building the image"
docker build -t birdcam:latest "$root"

echo "==> sending the image to $target"
docker save birdcam:latest | gzip -1 | ssh "$target" 'gunzip | docker load'

echo "==> starting (TZ=$tz)"
ssh "$target" "mkdir -p ~/$dir/data"
scp -q "$root/deploy/docker-compose.yml" "$target:~/$dir/docker-compose.yml"
# docker-compose v1 cannot recreate a container from an image built by newer Docker
# (KeyError: ContainerConfig), so remove the old container first
ssh "$target" "cd ~/$dir && printf 'BIRDCAM_UID=%s\nBIRDCAM_GID=%s\nBIRDCAM_TZ=%s\n' \$(id -u) \$(id -g) '$tz' > .env && { docker compose version >/dev/null 2>&1 && dc='docker compose' || dc=docker-compose; } && { [ \"\$dc\" = docker-compose ] && \$dc rm -sf birdcam; true; } && \$dc up -d && docker image prune -f >/dev/null"

echo "==> health check"
for i in $(seq 1 20); do
  if curl -sf -m 3 "http://${target#*@}:8077/api/system"; then echo; exit 0; fi
  sleep 2
done
echo "the server does not respond; logs: ssh $target 'docker logs --tail 50 birdcam'" >&2
exit 1
