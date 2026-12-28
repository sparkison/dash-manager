# --- frontend: static build, made once on the build machine's native platform ---
FROM --platform=$BUILDPLATFORM node:24-slim AS frontend
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# shown in the footer
ARG APP_VERSION=dev
RUN APP_VERSION="$APP_VERSION" npm run build

# --- runtime, for dash-manager and the apps it installs ---
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/data \
    STATIC_DIR=/srv/dash-manager/static \
    PORT=7400 \
    ADMIN_PORT=7401
WORKDIR /srv/dash-manager
# System programs that apps need go here: curl is for mooncat-dashboard's store check
RUN apt-get update && apt-get install -y --no-install-recommends curl tini && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY --from=frontend /src/dist ./static

VOLUME /data
EXPOSE 7400 7401
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/api/health', timeout=4)"
ENTRYPOINT ["tini", "--"]
CMD ["python", "-m", "app.main"]
