#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
docker compose up -d --build --wait
docker compose run --rm init python deploy/init.py --show-login
