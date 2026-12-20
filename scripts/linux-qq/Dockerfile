# Linux x86_64 only. Resolve the upstream tag once, never during a user's login.
ARG BASE=ghcr.io/xueyuanpang-google/napcat@sha256:062a222b39540fbe2d825502cf47938905b0f7813eda382b432c954bc36fda4d
FROM ${BASE}
WORKDIR /app
RUN echo '02e5ff0f79916c1e04c81c1b4590056406fb4293f1f1300c955e71fd08b2829d  NapCat.Shell.zip' | sha256sum -c - \
    && groupmod -g 10001 napcat && usermod -u 10001 -g 10001 napcat \
    && mkdir -p /app/napcat /app/.config/QQ \
    && unzip -qo NapCat.Shell.zip -d /app/napcat \
    && test -f /app/napcat/napcat.mjs && test -x /opt/QQ/qq \
    && chown 10001:10001 /app && chown -R 10001:10001 /app/napcat /app/.config
COPY --chmod=0555 start.sh /usr/local/bin/caibao-qq
ENV HOME=/app
USER 10001:10001
ENTRYPOINT ["/bin/bash", "/usr/local/bin/caibao-qq"]
