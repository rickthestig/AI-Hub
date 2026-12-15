FROM node:22-bookworm-slim
ARG OPENCODE_VERSION=2.2.6
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git ripgrep python3 python3-pip python3-venv && rm -rf /var/lib/apt/lists/* \
    && npm install -g @opencode/cli@${OPENCODE_VERSION} && opencode --version
COPY start.mjs /opt/worker/start.mjs
WORKDIR /task
USER node
ENTRYPOINT ["node","/opt/worker/start.mjs"]
