# World Monitor image with one addition: wm-same-origin-credentials.js, loaded
# first on every app page, so the dashboard's credential-less /api/ reads
# carry the Authelia session cookie (see the script for why). Nothing else in
# the image changes.
#
# BASE_IMAGE is pinned in compose.yaml (x-versions) and passed as a build arg,
# which is the source of truth; the default below only covers a bare `docker
# build` and should be kept in sync.
#
# The build fails if a page with app code does not have exactly one <head>,
# or if fewer pages than expected were changed: that is the sign a new
# release changed its HTML and this needs a look.
ARG BASE_IMAGE="ghcr.io/koala73/worldmonitor-selfhosted:2.11.11"
FROM ${BASE_IMAGE}
USER root
COPY wm-same-origin-credentials.js /usr/share/nginx/html/wm-same-origin-credentials.js
RUN set -eu; \
    cd /usr/share/nginx/html; \
    chmod 644 wm-same-origin-credentials.js; \
    tag='<script src="/wm-same-origin-credentials.js" nonce="wm-static-bootstrap"></script>'; \
    n=0; \
    for f in *.html; do \
      grep -q '<script type="module"' "$f" || continue; \
      c=$(grep -o '<head>' "$f" | wc -l); \
      [ "$c" -eq 1 ] || { echo "$f has $c <head> tags" >&2; exit 1; }; \
      sed -i "s#<head>#<head>${tag}#" "$f"; \
      rm -f "$f.gz" "$f.br"; \
      n=$((n + 1)); \
    done; \
    echo "patched $n pages"; \
    [ "$n" -ge 6 ]; \
    grep -q 'wm-same-origin-credentials' dashboard.html
USER appuser
