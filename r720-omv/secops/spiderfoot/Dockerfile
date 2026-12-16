# SpiderFoot built from upstream source on a current base image.
#
# Why a local build: upstream's last release is v4.0 (2022-04), and the
# saidsef/spiderfoot:v4.0 image used until 2026-12 ran Alpine 3.13 and
# Python 3.8, both end of life. Upstream master carries 50 more commits
# (module fixes, jQuery 3.7.1; last one 2023-11) and no release will follow.
#
# Python 3.12, not 3.13+: requirements.txt caps lxml below 5, and lxml 4.x
# does not build on 3.13 (smicallef/spiderfoot#1950).
#
# To bump: change SF_COMMIT below or the base image in compose.yaml
# (x-versions, passed as a build arg and the source of truth; the default here
# only covers a bare `docker build`), then bump the -pN image tag in
# compose.yaml so Komodo rebuilds.
ARG BASE_IMAGE="python:3.12.16-slim-trixie"

FROM ${BASE_IMAGE} AS build
# Upstream master HEAD, 2023-11-05.
ARG SF_COMMIT="0f815a203afebf05c98b605dba5cf0475a0ee5fd"
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates git \
    && rm -rf /var/lib/apt/lists/*
RUN git clone --quiet https://github.com/smicallef/spiderfoot.git /src \
    && git -C /src checkout --quiet --detach "${SF_COMMIT}" \
    && rm -rf /src/.git /src/.github /src/test /src/docs
# ssl.wrap_socket() was removed in Python 3.12; sflib.safeSSLSocket() (used by
# sfp_sslcert) still calls it. Same unverified handshake as before, plus SNI,
# without which Cloudflare-proxied names return no certificate. Fails the
# build if upstream's line ever changes.
RUN grep -q '        sock = ssl.wrap_socket(s)$' /src/sflib.py \
    && sed -i 's/^        sock = ssl.wrap_socket(s)$/        sock = ssl._create_unverified_context().wrap_socket(s, server_hostname=host)/' /src/sflib.py \
    && grep -q 'wrap_socket(s, server_hostname=host)' /src/sflib.py
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir --upgrade pip \
    && /opt/venv/bin/pip install --no-cache-dir -r /src/requirements.txt \
    && /opt/venv/bin/python -m compileall -q /src

FROM ${BASE_IMAGE}
COPY --from=build /opt/venv /opt/venv
COPY --from=build /src /opt/spiderfoot
# Data, logs and cache go to the bind-mounted /var/lib/spiderfoot.
ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    SPIDERFOOT_DATA=/var/lib/spiderfoot \
    SPIDERFOOT_LOGS=/var/lib/spiderfoot/log \
    SPIDERFOOT_CACHE=/var/lib/spiderfoot/cache
WORKDIR /opt/spiderfoot
USER 65534:65534
EXPOSE 5001
CMD ["python", "sf.py", "-l", "0.0.0.0:5001"]
