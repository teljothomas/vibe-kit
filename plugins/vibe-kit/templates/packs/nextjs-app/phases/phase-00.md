# Phase 00 — App Router scaffold
Read: package.json, next.config.js
Build: `app/layout.js`, `app/page.js`, `next.config.js`, `package.json` — the minimal
  App Router skeleton. No npm install in the gate path — the gate syntax-checks source,
  it never fetches dependencies.
Gate: scripts/gate --phase 00   (must exit 0)
Mock: nothing — real files, syntax-checked with `node --check`
Out of scope: routing beyond `/`, data fetching, styling
