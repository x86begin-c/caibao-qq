FROM node:24-bookworm-slim@sha256:115c0283a4266dd3efe6c0cd3841738842d8fd66fb8b4fd2eebbaee2ff7d27b8 AS frontend
# Keep npm's temporary files out of intermediate layers on VFS and rootless Docker.
RUN --mount=type=secret,id=build_ca \
    --mount=type=bind,source=web,target=/source \
    --mount=type=bind,source=bridge,target=/connector \
    --mount=type=tmpfs,target=/work \
    if [ -f /run/secrets/build_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/build_ca; fi; \
    cd /work && cp -R /source/. . \
    && npm ci --cache /work/npm-cache --no-fund --no-audit \
    && npm run build && cp -R dist /export \
    && cp -R /connector /bridge && cd /bridge \
    && npm ci --ignore-scripts --no-bin-links --cache /work/npm-cache --no-fund --no-audit \
    && node worker.cjs --check

FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
ARG WITH_POSTGRES=0
COPY requirements.txt requirements-postgres.txt ./
# Keep the runtime in one layer on VFS and rootless builders. Application files
# are readable by the service user even if the ZIP was extracted with umask 077.
RUN --mount=type=secret,id=build_ca \
    --mount=type=bind,source=app,target=/mnt/src \
    --mount=type=bind,source=examples,target=/mnt/examples \
    --mount=type=bind,from=frontend,source=/export,target=/mnt/dist \
    --mount=type=bind,from=frontend,source=/bridge,target=/mnt/bridge \
    --mount=type=bind,from=frontend,source=/usr/local/bin/node,target=/mnt/node \
    if [ -f /run/secrets/build_ca ]; then export PIP_CERT=/run/secrets/build_ca; fi; \
    if [ "$WITH_POSTGRES" = "1" ]; then requirements=requirements-postgres.txt; else requirements=requirements.txt; fi; \
    pip install --no-cache-dir --requirement "$requirements" \
    && groupadd --system --gid 10001 caibao \
    && useradd --system --uid 10001 --gid 10001 --no-create-home caibao \
    && install -d -m 0700 -o caibao -g caibao /app/data /run/caibao/qq1 /run/caibao/qq2 /run/caibao/qq3 \
    && install -m 0755 /mnt/node /usr/local/bin/node \
    && mkdir -p app examples web/dist bridge \
    && cp /mnt/examples/*.json examples/ \
    && cp /mnt/src/*.py app/ && cp -R /mnt/dist/. web/dist/ && cp -R /mnt/bridge/. bridge/ \
    && chmod -R a+rX,go-w app web bridge examples \
    && python -c "import subprocess; subprocess.run(['node', 'bridge/worker.cjs', '--check'], user=10001, group=10001, check=True)"
USER 10001:10001
EXPOSE 3000
HEALTHCHECK --interval=20s --start-period=12s --timeout=5s --retries=3 \
    CMD ["python","-c","import json,urllib.request; assert json.load(urllib.request.urlopen('http://127.0.0.1:3000/health',timeout=3))['ok']"]
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","3000","--workers","1","--no-access-log","--ws-max-size","12582912"]
