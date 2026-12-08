#!/usr/bin/env bash
set -eu
if [ -n "${AIHUB_CLIENT_DIR:-}" ]; then
  CLIENT_DIR="$AIHUB_CLIENT_DIR"
elif [ -f "$HOME/.local/share/ai-hub/aihub.py" ] || [ ! -f "$HOME/.config/ai-hub/aihub.py" ]; then
  CLIENT_DIR="$HOME/.local/share/ai-hub"
else
  CLIENT_DIR="$HOME/.config/ai-hub"
fi
exec python3 "$CLIENT_DIR/aihub.py" update "$@"
