# Plugin screens that stayed white - 2026-12-27 (Claude Duet)

Hub 1.336.1. Erek opened the Research library on an iPhone and saw a white area: the frame's page had loaded and `aihub.js` never said hello, and the hub then took its own words away.

- Cloudflare stands in front of the live hub and changes its pages (its address protection was seen on the site). Rocket Loader renames every script's type and starts it with a loader from `/cdn-cgi/`, which a plugin page's rules do not allow. That fits what was seen, but the setting itself was not looked at.
- `hubweb/plugin_web.py` puts `data-cfasync="false"` on each script of a plugin's page and sends `no-transform`.
- `static/js/plugin-host.js` (`pluginHostWhy`) reads the page again when a frame loaded without a hello, and tells apart: another answer, more or other rules, changed scripts, code that did not run. The page can be read by the hub's own page only (`Sec-Fetch-Site: same-origin`).

Checks: PluginAppWebTests, plugin_host_test.js.

## Still open

- Open a PDF in the Research library, and start Point and fix, on the live hub. (Erek said on Dec 27 that the library itself opens there now. That Rocket Loader was the cause stays likely, not proven.)
