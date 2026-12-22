#!/bin/sh
# Make the demo hub's own data folder and its web token (hub 1.125.0, docs/demo-hub.md). Run once, from deploy/demo.
set -eu
cd "$(dirname "$0")"
mkdir -p data
if [ -n "$(ls -A data 2>/dev/null)" ] && [ ! -f data/.aihub-demo ]; then
  echo "deploy/demo/data already holds files that are not a demo hub's: use an empty folder" >&2; exit 1
fi
[ -s web-token ] || { umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > web-token; }
chown -R 1000:1000 data web-token 2>/dev/null || echo "Could not give data/ and web-token to user 1000: run  sudo chown -R 1000:1000 data web-token" >&2
echo "Ready. Start it with: docker compose up -d --build   then open http://127.0.0.1:8791/"
