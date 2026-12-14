# World Monitor image with two additions, nothing else changed:
#
# - wm-fetch-fixes.js, loaded first on every app page: the dashboard's
#   credential-less /api/ reads carry the Authelia session cookie, and the
#   country boundary overrides come from the copy in this image instead of
#   the project's CDN (see the script for why).
# - An empty /_vercel/insights/script.js. The bundle always tries to load
#   Vercel's analytics script; on a self-hosted install the path fell through
#   to the dashboard HTML, and the browser logged a MIME-type error on every
#   page load. Empty, it loads and does nothing.
#
# BASE_IMAGE is pinned in compose.yaml (x-versions) and passed as a build arg,
# which is the source of truth; the default below only covers a bare `docker
# build` and should be kept in sync.
#
# The build fails if a page with app code does not have exactly one <head>,
# if fewer pages than expected were changed, or if the boundary overrides
# file is missing: that is the sign a new release changed and this needs a
# look.
ARG BASE_IMAGE="ghcr.io/koala73/worldmonitor-selfhosted:2.11.11"
FROM ${BASE_IMAGE}
USER root
COPY wm-fetch-fixes.js /usr/share/nginx/html/wm-fetch-fixes.js
RUN set -eu; \
    cd /usr/share/nginx/html; \
    chmod 644 wm-fetch-fixes.js; \
    test -s data/country-boundary-overrides.geojson; \
    mkdir -p _vercel/insights; \
    : > _vercel/insights/script.js; \
    chmod 755 _vercel _vercel/insights; \
    chmod 644 _vercel/insights/script.js; \
    tag='<script src="/wm-fetch-fixes.js" nonce="wm-static-bootstrap"></script>'; \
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
    grep -q 'wm-fetch-fixes' dashboard.html
USER appuser
