# Browser dashboard

- `index.html`: semantic shell, forms/dialogs and tab panels. No secrets are embedded at build time.
- `app.css`: bundled theme/layout; no CDN/font dependency.
- `app.js`: session lifecycle, existing camera/media/settings/maintenance actions.
- `agents.js`: Devices administration and one-time credential dialog/download.

The files are served by `api/web.py` using an explicit filename allowlist. They were formerly embedded as comment-delimited sections in `server/index.html`; that obsolete file is removed. Do not restore/edit a second copy.

Scripts load in order with `defer`: app.js exposes existing helper functions; agents.js supplies device actions. Keep fetched/device names in `textContent`, not HTML interpolation. Credential text is cleared on dialog close and logout; do not persist tokens in localStorage, analytics, logs or a URL. User sessions use the backend's protected cookie; when cookies are blocked, the existing client keeps a bearer fallback in tab-scoped sessionStorage and clears it on sign-out. This is distinct from one-time device tokens, which must never be stored there. Device-response guards use a separate session generation, not the camera-render counter.

The security policy allows only same-origin scripts/styles, authenticated blob images/media and no framing. Do not add inline script handlers or external assets without a deliberate policy review.

Validate with `node --check server/web/app.js`, `node --check server/web/agents.js`, `node tests/web_approval_check.cjs`, API asset tests and real-browser smoke tests. Check admin/viewer tab permissions, logout while requests are in flight, mobile layout, and one-time token clearing.
