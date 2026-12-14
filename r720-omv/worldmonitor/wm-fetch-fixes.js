// Loaded first on every World Monitor page by the local image (see Dockerfile).
// It wraps window.fetch before the app does, so the app's own fetch wrappers
// sit on top of it and still see their requests exactly as they built them.
//
// 1. Authelia cookie. The dashboard calls its own /api/ for the public data
//    reads (bootstrap, oref-alerts, news digest prefetch, weather...) with
//    credentials: "omit", because upstream serves them to anonymous visitors
//    through a CDN. Here the whole site sits behind Authelia, which sees no
//    session cookie on those calls and answers 401 or a redirect to the
//    sign-in page: empty panels and map layers, while the same URL opened in
//    a tab works. Same-origin /api/ requests go out as "same-origin" instead.
//    The app's logic still sees "omit" (wm-session.ts lets those public reads
//    skip its session layer only when they say "omit").
//
// 2. Country boundary overrides. The bundle fetches them from the project's
//    CDN (maps.worldmonitor.app), which sends no CORS header for this host,
//    so every page load logged a CORS error and asked the project's cloud
//    for the file. The image ships the same file under /data/; use that.
//
// Cross-origin requests are otherwise never touched.
(function () {
  'use strict';
  var nativeFetch = window.fetch;
  if (typeof nativeFetch !== 'function') return;

  var OVERRIDES_REMOTE = 'https://maps.worldmonitor.app/country-boundary-overrides.geojson';
  var OVERRIDES_LOCAL = '/data/country-boundary-overrides.geojson';

  function isOwnApi(url) {
    try {
      var u = new URL(url, location.href);
      return u.origin === location.origin && u.pathname.indexOf('/api/') === 0;
    } catch (e) {
      return false;
    }
  }

  window.fetch = function (input, init) {
    try {
      var isRequest = typeof Request !== 'undefined' && input instanceof Request;
      var url = typeof input === 'string' ? input
        : (input instanceof URL ? input.href : (isRequest ? input.url : ''));

      if (url.split('?')[0] === OVERRIDES_REMOTE) {
        if (isRequest) init = Object.assign({ signal: input.signal }, init || {});
        input = OVERRIDES_LOCAL;
        isRequest = false;
        url = OVERRIDES_LOCAL;
      }

      var credentials = init && init.credentials !== undefined
        ? init.credentials
        : (isRequest ? input.credentials : undefined);
      if (credentials === 'omit' && isOwnApi(url)) {
        init = Object.assign({}, init || {}, { credentials: 'same-origin' });
      }
    } catch (e) {
      // Never break a request over this; send it as the app built it.
    }
    return nativeFetch.call(window, input, init);
  };
})();
