# Phase 01 — A second route
Read: app/layout.js, app/page.js
Build: `app/about/page.js` — one additional statically-rendered route, proving the
  App Router convention (`app/<segment>/page.js`) scales past `/`.
Gate: scripts/gate --phase 01   (must exit 0)
Mock: nothing — real file, syntax-checked with `node --check`
Out of scope: navigation UI, dynamic segments, data fetching
