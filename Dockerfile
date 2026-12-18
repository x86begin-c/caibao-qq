FROM node:24-bookworm-slim AS frontend
# Keep npm's temporary files out of intermediate layers on VFS and rootless Docker.
RUN --mount=type=secret,id=build_ca \
    --mount=type=bind,source=web,target=/source \
    --mount=type=tmpfs,target=/work \
    if [ -f /run/secrets/build_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/build_ca; fi; \
    cd /work && cp -R /source/. . \
    && npm ci --cache /work/npm-cache --no-fund --no-audit \
    && npm run build && cp -R dist /export

FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
ARG WITH_POSTGRES=0
COPY requirements.txt requirements-postgres.txt ./
RUN --mount=type=secret,id=build_ca \
    if [ -f /run/secrets/build_ca ]; then export PIP_CERT=/run/secrets/build_ca; fi; \
    if [ "$WITH_POSTGRES" = "1" ]; then requirements=requirements-postgres.txt; else requirements=requirements.txt; fi; \
    pip install --no-cache-dir --requirement "$requirements" \
    && groupadd --system --gid 10001 yunqiao \
    && useradd --system --uid 10001 --gid 10001 --no-create-home yunqiao \
    && install -d -m 0700 -o yunqiao -g yunqiao /app/data
RUN install -d -m 0700 -o 10001 -g 10001 /run/caibao/qq1 /run/caibao/qq2 /run/caibao/qq3
COPY --chown=10001:10001 app/ ./app/
COPY --from=frontend --chown=10001:10001 /export/ ./web/dist/
USER 10001:10001
EXPOSE 3000
HEALTHCHECK --interval=20s --start-period=12s --timeout=5s --retries=3 \
    CMD ["python","-c","import json,urllib.request; assert json.load(urllib.request.urlopen('http://127.0.0.1:3000/health',timeout=3))['ok']"]
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","3000","--workers","1","--no-access-log","--ws-max-size","12582912"]
