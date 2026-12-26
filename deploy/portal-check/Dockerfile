# The browser that opens the hub's pages before a deploy (portal_tests/layout_check.py), kept off the computer itself (hub 1.282.0).
# Build it once from the project's root, and again when requirements.txt or the Playwright version below changes:
#   docker build -f deploy/portal-check/Dockerfile -t ai-hub-portal-check .
# The deploy runs it with no network, the candidate mounted read only and one writable folder for the screenshots. See deploy/HOME_DEVICE.md.
FROM python:3.12-slim
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt playwright==1.66.1 \
 && playwright install --with-deps chromium && rm -rf /var/lib/apt/lists/* && chmod -R a+rX /ms-playwright
WORKDIR /app
USER 1000:1000
CMD ["python","portal_tests/layout_check.py","--out","/out"]
