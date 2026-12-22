FROM node:22-bookworm-slim
ARG OPENCODE_VERSION=2.2.6
ARG UV_VERSION=0.13.15
# Hub 1.137.0: Codex and Claude Code, unchanged from npm, for board work on the account's own ChatGPT or Claude plan
# (docs/plan-signins.md). Each runs as itself (codex exec, claude -p): the plan sign-in is never handed to OpenCode or anything else.
ARG CODEX_VERSION=0.178.0
ARG CLAUDE_CODE_VERSION=2.1.348
# Hub 1.130.0: the fuller worker image. Bump aihub.worker.tools when the tools below change, so `provision.py --images` and the
# receiver's readiness can tell an old image from a new one (client/aihubclient/worker_images.py reads this label).
LABEL aihub.worker.tools="4" \
      aihub.worker.tools.list="python3 python3.12 python3.13 pip venv uv gcc make pkg-config node npm corepack git ripgrep curl jq sqlite3 zip chromium codex claude" \
      aihub.worker.plans="codex,claude"
# Hub 1.121.0: chromium and fonts, so a worker can take the before and after screenshots the board's UI review asks for (aihub-shot).
# Hub 1.130.0: build tools and headers (most Python packages with C parts build with these), uv, curl, jq, sqlite3 and the archive
# tools, so a worker can run a project's own checks (uv run pytest, npm run build). Installs still reach only the project's allow list.
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git ripgrep python3 python3-pip python3-venv \
        python3-dev python-is-python3 build-essential pkg-config libffi-dev libssl-dev curl jq sqlite3 unzip zip xz-utils procps \
        chromium fonts-dejavu-core fonts-liberation && rm -rf /var/lib/apt/lists/* \
    && python3 -m pip install --no-cache-dir --break-system-packages "uv==${UV_VERSION}" \
    && npm install -g @opencode/cli@${OPENCODE_VERSION} && opencode --version \
    && npm install -g @openai/codex@${CODEX_VERSION} @anthropic-ai/claude-code@${CLAUDE_CODE_VERSION} \
    && codex --version && claude --version \
    && corepack enable && uv --version && gcc --version >/dev/null
# Hub 1.153.1: Debian's python3 is 3.11, and a project that asks for 3.12 or newer could not `uv sync` (uv never downloads at work time,
# and the allow list refuses its download sites). So the image carries Python 3.12 and 3.13 from uv, readable by every user, and uv uses
# them when the system Python is too old (UV_PYTHON_PREFERENCE=system below). python3 itself stays Debian's 3.11.
RUN UV_PYTHON_INSTALL_DIR=/opt/uv-python UV_PYTHON_BIN_DIR=/usr/local/bin uv python install 3.12 3.13 \
    && chmod -R a+rX /opt/uv-python && python3.12 --version && python3.13 --version
COPY start.mjs /opt/worker/start.mjs
COPY aihub-shot /usr/local/bin/aihub-shot
# The worker runs as the computer's own user (compose.yaml), not root. COPY keeps the build folder's file mode, and a hub sync
# can leave start.mjs as 0600, so make it readable by anyone (Dec 15: EACCES on /opt/worker/start.mjs after a rebuild).
RUN chmod 0755 /opt/worker /usr/local/bin/aihub-shot && chmod 0644 /opt/worker/start.mjs
# The root is read-only: uv uses the system Python, or the 3.12 and 3.13 above when a project needs them, and never downloads one; it
# copies instead of linking across disks, and nothing asks before corepack fetches pnpm or yarn. start.mjs points the download caches at /task/cache (or /tmp when the receiver gives none).
ENV UV_PYTHON_DOWNLOADS=never UV_PYTHON_PREFERENCE=system UV_PYTHON_INSTALL_DIR=/opt/uv-python UV_LINK_MODE=copy UV_NO_PROGRESS=1 \
    COREPACK_ENABLE_DOWNLOAD_PROMPT=0 PIP_DISABLE_PIP_VERSION_CHECK=1 npm_config_update_notifier=false npm_config_fund=false \
    DISABLE_AUTOUPDATER=1 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
WORKDIR /task
USER node
ENTRYPOINT ["node","/opt/worker/start.mjs"]
