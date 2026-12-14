// Loaded first on every World Monitor page by the local image (see Dockerfile).
//
// The dashboard calls its own /api/ for the public data reads (bootstrap,
// oref-alerts, news digest prefetch, weather...) with credentials: "omit",
// because upstream serves them to anonymous visitors through a CDN. Here the
// whole site sits behind Authelia, which sees no session cookie on those
// calls and answers 401 or a redirect to the sign-in page: empty panels and
// map layers, while the same URL opened in a tab works.
//
// This upgrades only same-origin /api/ requests from "omit" to
// "same-origin" as they leave the browser. The app's own fetch wrappers sit
// on top of this one and still see "omit", so their logic is unchanged.
// Cross-origin requests are never touched.
(function () {
  'use strict';
  var nativeFetch = window.fetch;
  if (typeof nativeFetch !== 'function') return;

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
      var credentials = init && init.credentials !== undefined
        ? init.credentials
        : (isRequest ? input.credentials : undefined);
      if (credentials === 'omit') {
        var url = typeof input === 'string' ? input
          : (input instanceof URL ? input.href : (isRequest ? input.url : ''));
        if (isOwnApi(url)) {
          init = Object.assign({}, init || {}, { credentials: 'same-origin' });
        }
      }
    } catch (e) {
      // Never break a request over this; send it as the app built it.
    }
    return nativeFetch.call(window, input, init);
  };
})();
