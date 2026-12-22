#!/bin/sh
# Make the hosted control plane's data folder (hub 1.135.0, docs/hosted-hub.md). Run once, from deploy/hosted.
set -eu
cd "$(dirname "$0")"
mkdir -p data/teams
chmod 700 data data/teams
chown -R 1000:1000 data 2>/dev/null || echo "Could not give data/ to user 1000: run  sudo chown -R 1000:1000 data" >&2
echo "Ready. Start it with: docker compose up -d --build   then read the operator token:  docker compose exec hosted python -m hosted operator-token"
