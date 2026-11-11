#!/usr/bin/env bash
set -eu
exec python3 "${AIHUB_CLIENT_DIR:-$HOME/.config/ai-hub}/aihub.py" update "$@"
