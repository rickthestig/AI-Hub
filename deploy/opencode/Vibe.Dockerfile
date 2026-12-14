FROM python:3.12-slim-bookworm
WORKDIR /opt/bridge
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY config.default.json ./
COPY core/*.py ./core/
COPY features/*.py ./features/
# Receiver builds may inherit umask 077. Only bundled code and defaults are public.
RUN chmod 0755 /opt/bridge core features && chmod 0644 requirements.txt config.default.json core/*.py features/*.py
USER 1000
RUN python -I -B -c "import sys; sys.path.insert(0, '/opt/bridge'); from core.config import load_config; from features.proxy import create_app; load_config()"
